"""Only the coordinator writes SQLite. Workers read original files only."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
import os
import json
from pathlib import Path
import stat
import time
import uuid

from . import asset_features as af
from .asset_store import library, pack, prune, update_text, uses_fts
from .audio_recipe import digest

BATCH = 64
IGNORE = {".jpg",".jpeg",".png",".txt",".pdf",".rtf",".doc",".docx",".ini",".db",".md",
          ".sqlite",".sqlite3",".json",".csv",".xml",".zip",".nfo",".ds_store",".url"}


def walk(root, problems):
    def failed(exc):
        problems.append((str(exc.filename), str(exc)))
    for folder, dirs, names in os.walk(root, onerror=failed, followlinks=False):
        for name in dirs.copy():
            item = Path(folder)/name
            if item.is_symlink() or item.is_junction():
                dirs.remove(name)
        for name in names:
            path = Path(folder)/name
            if path.suffix.casefold() not in IGNORE and not name.startswith("._"):
                yield path


def snapshot(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or path.is_symlink() or path.is_junction():
        raise ValueError("File links and special files skipped")
    return s.st_size, s.st_mtime_ns


def worker(fn, *args):
    try:
        return fn(*args), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"[:500]


def measure(path, profile):
    start = time.perf_counter()
    value = af.inspect_file(path, profile)
    return value, time.perf_counter() - start


def cache(db, sha, data):
    row = dict(sha256=sha, details=pack(data))
    for k in ("duration_s","sample_rate_hz","channels","format","analysis_version","profile"):
        row[k] = data[k]
    for k in af.SCALARS:
        row[k] = data["features"][k]
    names = list(row)
    db.execute(f"""INSERT INTO content({','.join(names)}) VALUES({','.join('?' for _ in names)})
               ON CONFLICT(sha256) DO UPDATE SET """ +
               ",".join(f"{k}=excluded.{k}" for k in names[1:]), list(row.values()))


def save(db, lib, token, item, fts, counts):
    path, previous, size, stamp, sha, data, error, status = item
    relative = path.relative_to(lib["root"]).as_posix()
    if not previous and sha:
        # Only reassign an ID when an old name actually disappeared.
        for old in db.execute("""SELECT * FROM assets WHERE library_id=? AND sha256=?
                                 AND status!='missing' AND seen IS NOT ? ORDER BY relative_path""",
                              (lib["library_id"],sha,token)):
            try:
                (Path(lib["root"])/old["relative_path"]).lstat()
            except FileNotFoundError:
                previous = old
                counts["moved"] += 1
                break
            except OSError:
                continue
    if not previous:
        counts["new"] += 1
    elif previous["relative_path"] == relative:
        counts["updated"] += 1
    extra = af.labels(path, data["embedded"]) if data else {}
    row = dict(library_id=lib["library_id"], relative_path=relative, filename=path.name, size=size,
               mtime_ns=stamp, sha256=sha, status=status, error=error, seen=token,
               description=extra.get("description",""), category=extra.get("category"),
               keywords=pack(extra.get("keywords",[])), tags=previous["tags"] if previous else "[]",
               asset_id=previous["asset_id"] if previous else uuid.uuid4().hex)
    keys = list(row)
    cursor = db.execute(f"""INSERT INTO assets({','.join(keys)}) VALUES({','.join('?' for _ in keys)})
        ON CONFLICT(asset_id) DO UPDATE SET """ + ",".join(f"{k}=excluded.{k}" for k in keys),
                        list(row.values()))
    row_id = previous["row_id"] if previous else cursor.lastrowid
    update_text(db, row | lib | {"row_id":row_id}, fts)


def batch(db, lib, token, paths, counts, pool, fts, verify, profile):
    root = Path(lib["root"])
    todo = []
    skipped = []
    for path in paths:
        rel = path.relative_to(root).as_posix()
        old = db.execute("""SELECT a.*,c.analysis_version,c.profile FROM assets a
                          LEFT JOIN content c USING(sha256) WHERE library_id=? AND relative_path=?""",
                         (lib["library_id"],rel)).fetchone()
        size = stamp = None
        try:
            size, stamp = snapshot(path)
            if (not verify and old and old["status"] == "ready" and old["size"] == size
                    and old["mtime_ns"] == stamp and old["analysis_version"] == af.VERSION
                    and (old["profile"] == "standard" or old["profile"] == profile)):
                skipped.append((token, old["row_id"]))
                continue
            future = pool.submit(worker,digest,path)
            todo.append((path,old,size,stamp,future,None))
        except (OSError,ValueError) as exc:
            todo.append((path,old,size,stamp,None,str(exc)))

    jobs = {}
    records = []
    for path, old, size, stamp, future, error in todo:
        sha = None
        if future:
            sha, error = future.result()
        if sha and sha not in jobs:
            cached = db.execute("""SELECT details FROM content WHERE sha256=? AND analysis_version=?
                    AND (profile=? OR profile='standard')""", (sha,af.VERSION,profile)).fetchone()
            if cached:
                jobs[sha] = (json.loads(cached["details"]),None)
            else:
                jobs[sha] = pool.submit(worker,measure,path,profile)
        records.append((path,old,size,stamp,sha,error))

    analyses = {}
    for sha, job in jobs.items():
        if isinstance(job,tuple):
            analyses[sha] = job
            continue
        result, error = job.result()
        data = None
        if not error:
            data, elapsed = result
            counts["analysis_worker_s"] += elapsed
            counts["analyzed"] += 1
        analyses[sha] = data, error
    with db:
        db.execute("BEGIN IMMEDIATE")
        if library(db,lib["library_id"])["token"] != token:
            raise RuntimeError("Scan superseded; retry")
        db.executemany("UPDATE assets SET seen=? WHERE row_id=?",skipped)
        counts["unchanged"] += len(skipped)
        counts["scanned"] += len(paths)
        written = set()
        for path, old, size, stamp, sha, error in records:
            data, error = analyses.get(sha,(None,error))
            status = "ready"
            if sha:
                try:
                    if snapshot(path) != (size,stamp):
                        raise ValueError("File changed during scan")
                except (ValueError,OSError) as exc:
                    data,sha,error = None,None,str(exc)
            if error:
                status = "error" if path.suffix.lower() in af.AUDIO_TYPES else "unsupported"
                counts[status] += 1
                sha = None
            elif sha not in written:
                if not isinstance(jobs[sha],tuple):
                    cache(db,sha,data)
                else:
                    counts["reused"] += 1
                written.add(sha)
            else:
                counts["reused"] += 1
            save(db,lib,token,(path,old,size,stamp,sha,data,error,status),fts,counts)
        db.execute("UPDATE libraries SET progress=? WHERE library_id=?",(pack(counts),lib["library_id"]))


def index(db, lid, *, workers=1, profile="standard", verify=False, limit=None, progress=None):
    if type(workers) is not int or not 1 <= workers <= 4 or profile not in ("light","standard"):
        raise ValueError("Expected workers 1..4 and light or standard")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("Expected positive limit")
    lib = library(db,lid)
    root = Path(lib["root"])
    if not root.is_dir() or root.resolve(strict=True) != root:
        raise ValueError(f"Library offline or moved: {lid}")
    token = uuid.uuid4().hex
    fts = uses_fts(db)
    counts = Counter({k:0 for k in ("scanned","unchanged","new","moved","updated","analyzed",
                                    "reused","missing","error","unsupported","analysis_worker_s")})
    start = time.perf_counter()
    with db:
        db.execute("UPDATE libraries SET token=?,scan_status='running',progress=NULL WHERE library_id=?",
                   (token,lid))
        db.execute("DELETE FROM scan_issues WHERE library_id=?", (lid,))
    issues = []
    files = walk(root,issues)
    status = "interrupted"
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while True:
                remaining = BATCH if limit is None else min(BATCH,limit-counts["scanned"])
                if not remaining:
                    break
                paths = list(islice(files,remaining))
                if not paths:
                    status = "partial" if issues else "complete"
                    break
                batch(db,lib,token,paths,counts,pool,fts,verify,profile)
                if progress:
                    progress(dict(counts))
    finally:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if library(db,lid)["token"] == token:
                if status == "complete" and root.is_dir():
                    counts["missing"] = db.execute("""UPDATE assets SET status='missing' WHERE
                        library_id=? AND seen IS NOT ? AND status!='missing'""",(lid,token)).rowcount
                    prune(db)
                elif status == "complete":
                    status = "partial"
                db.executemany("INSERT INTO scan_issues VALUES(?,?,?)",[(lid,*item) for item in issues])
                counts["elapsed_s"] = time.perf_counter() - start
                db.execute("UPDATE libraries SET scan_status=?,progress=? WHERE library_id=?",
                           (status,pack(counts),lid))
    return dict(library_id=lid,status=status,profile=profile,workers=workers,
                issues=len(issues), **counts)
