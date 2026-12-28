"""Prepare a portable file:// listening room without remote resources."""
import json
from pathlib import Path
from .mix_sources import load_json


def report(pic, folder, log, args):
    a,b = log["range_s"]
    cues = []
    if args.cue_sheet:
        from .picture_cues import compile_sheet
        project = compile_sheet(args.cue_sheet,pic,args.states)
        log["cue_metadata"] = project["metadata"]
        for cue in project["metadata"]["cues"]:
            if a <= cue["resolved_sync_s"] < b:
                cues.append(dict(id=cue["id"],time=cue["resolved_sync_s"]-a,
                                 event=cue["event"],category=cue["category"],notes=cue["notes"]))
    elif args.states:
        raise ValueError("Supply a cue sheet when using telemetry")
    # Do not embed names, absolute paths or project instructions in the HTML.
    variants = [dict(id="original",file="original.mp4",name="원본 오디오" if pic.info["audio"] else "무음 기준",
                     files=[],method="Selected original track")]
    key = {}
    for record in log["variants"]:
        track = record["letter"]
        info = Path(record["source"]["path"])
        method = "외부 마스터 / 제작 방식 미기록"
        record["name"] = info.name
        if (info.parent/"provenance.json").exists():
            prior = load_json(info.parent/"provenance.json")
            if prior.get("output_sha256")==record["sha256"]:
                if "project" in prior:
                    p = prior["project"]
                    method = f'Mix: {len(p["tracks"])} tracks / {", ".join(sorted({s["type"] for s in p["sources"].values()}))}'
                    record["name"] = str(p["metadata"].get("title",info.name))
                elif "layers" in prior:
                    method = "Synthesis"
                elif "history" in prior:
                    method = "Processing"
        record["method"] = method
        key[track] = dict(name=record["name"],method=method,sha256=record["sha256"])
        variants.append(dict(id=track,file=record["file"],files=[] if args.blind else record["files"],
                             name=None if args.blind else record["name"],
                             method=None if args.blind else method))
    model = dict(id=log["report_id"],start=a,duration=b-a,variants=variants,cues=cues,
                 metric=log["match_metric"],mode=args.mode,blind=args.blind)
    template = Path(__file__).with_name("picture_report.html").read_text(encoding="utf8")
    safe = json.dumps(model, ensure_ascii=True, allow_nan=False).replace("<","\\u003c").replace(">","\\u003e")
    (folder/"index.html").write_text(template.replace("/*SCENE_DATA*/",safe),encoding="utf-8")
    (folder/"review-key.json").write_text(json.dumps(key,indent=2),encoding="utf-8")
