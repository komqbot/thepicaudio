"""Local JSON interface to libraries, indexing, search and production references."""
import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import asset_store as store
from scripts.asset_index import index
from scripts.asset_search import FILTERS, inspect, search, stats


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--db", type=Path, help="Local SQLite catalog (or THEPICAUDIO_ASSET_DB)")
    commands = parser.add_subparsers(dest="cmd",required=True)
    actions = commands.add_parser("library").add_subparsers(dest="action",required=True)
    for key in ("add","edit","relink","remove","list"):
        mode = actions.add_parser(key)
        if key != "list":
            mode.add_argument("--id",required=True)
        if key in ("add","relink"):
            mode.add_argument("--root", type=Path, required=True)
        if key in ("add","edit"):
            mode.add_argument("--name", required=key=="add")
            mode.add_argument("--vendor")
            mode.add_argument("--product")
            mode.add_argument("--license-status",choices=store.LICENSES)
            mode.add_argument("--license-info")
            mode.add_argument("--document",help="License file relative to the library root")
            mode.add_argument("--metadata",type=json.loads)
    mode = commands.add_parser("index")
    selection = mode.add_mutually_exclusive_group(required=True)
    selection.add_argument("--library")
    selection.add_argument("--all", action="store_true")
    mode.add_argument("--workers",type=int,choices=range(1,5),default=1)
    mode.add_argument("--profile",choices=("light","standard"),default="standard")
    mode.add_argument("--verify",action="store_true",help="Rehash even if size and time match")
    mode.add_argument("--limit",type=int,help="Stop after N entries per library without missing-file reconciliation")
    mode.add_argument("--progress",action="store_true")
    for name in ("search","similar"):
        mode = commands.add_parser(name)
        mode.add_argument("--query",default="")
        if name == "similar":
            mode.add_argument("--asset",required=True)
            mode.add_argument("--duration-weight",type=float,default=.5)
            mode.add_argument("--level-weight",type=float,default=.25)
        mode.add_argument("--library")
        mode.add_argument("--format", type=str.upper)
        mode.add_argument("--license-status",choices=store.LICENSES)
        mode.add_argument("--rate",type=int)
        mode.add_argument("--channels",type=int)
        mode.add_argument("--category")
        mode.add_argument("--tag")
        for field in FILTERS:
            for bound in ("min","max"):
                flag = dict(duration_s="duration",rms_dbfs="rms",integrated_lufs="lufs",
                            centroid_hz="centroid").get(field,field.replace("_","-"))
                mode.add_argument(f"--{bound}-{flag}",dest=bound+"_"+field,type=float)
        mode.add_argument("--limit",type=int,default=20)
        mode.add_argument("--offset",type=int,default=0)
    for name in ("tag","inspect"):
        mode = commands.add_parser(name)
        mode.add_argument("--asset",required=True)
        if name == "tag":
            mode.add_argument("--tags",nargs="*",required=True,help="Replace local tags; omit values to clear")
    commands.add_parser("stats")
    mode = commands.add_parser("issues")
    mode.add_argument("--library")
    mode.add_argument("--limit",type=int,default=50)
    mode.add_argument("--offset",type=int,default=0)
    return parser.parse_args()


def manage(db, a):
    if a.action == "list":
        return list(store.libraries(db))
    if a.action == "remove":
        store.remove(db,a.id)
        return dict(removed=a.id)
    if a.action == "relink":
        old = store.library(db,a.id)
        return store.register(db,a.id,old["name"],a.root,reconnect=True)
    old = store.library(db,a.id) if a.action == "edit" else {}
    data = {key:getattr(a,key) if getattr(a,key) is not None else old.get(key,"")
            for key in ("name","vendor","product","license_info","document")}
    meta = a.metadata if a.metadata is not None else json.loads(old.get("metadata","{}"))
    return store.register(db,a.id,data["name"],old["root"] if old else a.root,
                          data["vendor"],data["product"],a.license_status or old.get("license_status","unknown"),
                          data["license_info"],data["document"] or None,meta,edit=bool(old))


def dispatch(db, a):
    if a.cmd == "library":
        return manage(db,a)
    if a.cmd == "index":
        ids = [row["library_id"] for row in store.libraries(db)] if a.all else [a.library]
        reports = []
        for lid in ids:
            def notify(counts):
                print(store.pack(dict(library_id=lid, **counts)),file=sys.stderr,flush=True)
            try:
                reports.append(index(db,lid,workers=a.workers,profile=a.profile,verify=a.verify,
                                     limit=a.limit,progress=notify if a.progress else None))
            except (ValueError,OSError) as exc:
                reports.append(dict(library_id=lid,status="failed",error=str(exc)))
        return reports
    if a.cmd in ("search","similar"):
        ranges = {k:v for k,v in vars(a).items() if k.startswith(("min_","max_")) and v is not None}
        return search(db,a.query,similar=getattr(a,"asset",None),library=a.library,fmt=a.format,
                      channels=a.channels,sample_rate=a.rate,license_status=a.license_status,
                      tag=a.tag,category=a.category,ranges=ranges,limit=a.limit,offset=a.offset,
                      duration_weight=getattr(a,"duration_weight",.5),level_weight=getattr(a,"level_weight",.25))
    if a.cmd == "issues":
        if not 1 <= a.limit <= 200 or a.offset < 0:
            raise ValueError("Invalid page size or offset")
        return [dict(row) for row in db.execute("""SELECT asset_id,library_id,relative_path,status,error
               FROM assets WHERE status!='ready' AND (? IS NULL OR library_id=?)
               ORDER BY library_id,relative_path LIMIT ? OFFSET ?""",(a.library,a.library,a.limit,a.offset))]
    if a.cmd == "tag":
        store.set_tags(db,a.asset,a.tags)
    if a.cmd in ("inspect","tag"):
        return inspect(db,a.asset)
    return stats(db)


def main():
    args = arguments()
    try:
        if (args.cmd == "library" and args.action in ("add","relink")
                and store.db_file(args.db).is_relative_to(args.root.resolve())):
            raise ValueError("Keep the catalog outside source folders")
        db = store.open_db(args.db)
        try:
            value = dispatch(db,args)
            print(json.dumps(value,allow_nan=False))
            if args.cmd == "index" and any(row["status"] in ("failed","partial") for row in value):
                return 1
        finally:
            db.close()
        return 0
    except KeyboardInterrupt:
        print(json.dumps({"error":"Interrupted; rerun index to resume"}), file=sys.stderr)
        return 130
    except Exception as exc:
        print(json.dumps({"error":str(exc)}),file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
