"""Picture inspection, frame review, cue compilation and local listening exports."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, mkdtemp
import uuid

if __name__=="__main__" and not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

import imageio_ffmpeg

from scripts.audio_io import read_audio,write_wav
from scripts.audio_recipe import digest, publish, versions
from scripts.picture_cues import SCHEMA, compile_sheet, states
from scripts.picture_media import Picture, contact, execute, sample
from scripts.picture_render import render, soundtrack


def parser():
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    modes=cli.add_subparsers(dest="command",required=True)
    modes.add_parser("schema")
    for name in ("inspect","frames","contact-sheet","detect","extract-audio","cues","mux","compare"):
        p=modes.add_parser(name,allow_abbrev=False)
        if name in ("mux","compare"):
            p.add_argument("--video",dest="input",type=Path,required=True)
            p.add_argument("--audio",nargs="+",required=True)
            p.add_argument("--mode",choices=("replace","mix"),default="replace")
            p.add_argument("--origin",choices=("project","segment"),default="project")
            p.add_argument("--fit",action="store_true")
            p.add_argument("--original-db",type=float,default=-6)
            p.add_argument("--effects-db",type=float,default=0)
            p.add_argument("--transcode",action="store_true")
            p.add_argument("--blind",action="store_true",help="Random labels, key in a separate file")
            p.add_argument("--match",action="store_true",help="Attenuate louder effects to the quietest one")
            p.add_argument("--stems",action="store_true")
        else:
            p.add_argument("--input",type=Path,required=True)
        p.add_argument("--fps", type=float,help="Image sequence frame rate")
        p.add_argument("--still-duration",type=float)
        if name not in ("inspect","cues"):
            p.add_argument("--start",type=float,default=0)
            p.add_argument("--end",type=float)
        if name not in ("inspect","detect"):
            p.add_argument("--output",type=Path)
        if name in ("frames","contact-sheet"):
            p.add_argument("--times",type=float,nargs="+")
            p.add_argument("--interval",type=float)
            p.add_argument("--limit",type=int,default=128)
        if name=="contact-sheet":
            p.add_argument("--columns",type=int,default=4)
            p.add_argument("--width",type=int,default=320)
        if name in ("inspect","detect"):
            p.add_argument("--timeline",action="store_true")
        if name=="detect":
            p.add_argument("--cut",type=float,default=.28)
            p.add_argument("--motion",type=float,default=.04)
        if name in ("extract-audio","compare","mux"):
            p.add_argument("--audio-track",type=int,default=0)
        if name in ("cues","compare"):
            p.add_argument("--cue-sheet",type=Path,required=name=="cues")
            p.add_argument("--states",type=Path)
        if name=="cues":
            p.add_argument("--dry-run",action="store_true")
    return cli


def generate(args):
    if args.command=="schema":
        return SCHEMA
    pic=Picture(args.input,args.fps,args.still_duration)
    log=dict(schema_version="picture-1.0",command=args.command,source=pic.info,warnings=[],errors=[])
    if args.command in ("inspect","detect"):
        if args.timeline:
            log["frame_times_s"]=pic.times
        if args.command=="detect":
            _,_,start,end=pic.span(args.start,args.end) if pic.info["duration_s"] is not None else (0,1,0,1)
            log["candidates"]=[e for e in pic.candidates(args.cut,args.motion) if start<=e["time_s"]<end]
            log.update(cut_threshold=args.cut,motion_threshold=args.motion,
                       limitations=["Luma change is not object motion, speed or contact"])
        return log
    if args.command=="cues":
        project=compile_sheet(args.cue_sheet,pic,args.states)
        if args.dry_run or not args.output:
            return project
        target=args.output.resolve()
        if target.parent!=args.cue_sheet.resolve().parent or target.suffix.lower()!=".json":
            raise ValueError("Write the new project JSON beside its cue sheet")
        with target.open("x",encoding="utf-8") as stream:
            json.dump(project,stream,ensure_ascii=False,allow_nan=False,indent=2)
        return log | dict(output=str(target),project_sha256=digest(target),metadata=project["metadata"])
    log.update(versions=versions(),report_id=uuid.uuid4().hex,parameters=vars(args).copy())
    log["parameters"] = json.loads(json.dumps(vars(args),default=str))
    for key in ("video","picture_media","picture_render","picture_cues","picture_report"):
        log["versions"]["code_sha256"][key]=digest(Path(__file__).with_name(key+".py"))
    log["versions"]["code_sha256"]["template"]=digest(Path(__file__).with_name("picture_report.html"))
    if args.output is None:
        base=Path("outputs/picture").resolve()
        dest=base/(args.command+"-"+log["report_id"][:12])
    else:
        dest=args.output.resolve()
    if dest.exists() or dest.is_relative_to(pic.path):
        raise ValueError("Use a new output directory outside the input")
    dest.parent.mkdir(parents=True,exist_ok=True)
    log["output"]=str(dest)
    with TemporaryDirectory(dir=dest.parent) as temp:
        folder=Path(temp)
        if args.command in ("frames","contact-sheet"):
            if not 1<=args.limit<=256:
                raise ValueError("Frame limit 1..256")
            interval=args.interval
            if args.command=="contact-sheet" and interval is None and not args.times:
                interval=max(.5,(pic.info["duration_s"] or 0)/24)
            ids=pic.select(args.start,args.end,args.times,interval,args.limit)
            if len(ids)*pic.info["width"]*pic.info["height"]>250_000_000:
                raise ValueError("Frame batch too large; narrow the interval")
            log["selection"]=pic.extract(ids,folder)
            if args.command=="contact-sheet":
                contact(pic,log["selection"],folder,args.columns,args.width)
        elif args.command=="extract-audio":
            _,_,a,b=pic.span(args.start,args.end)
            if b-a>60:
                raise ValueError("Extract up to 60s per pass")
            x=soundtrack(pic,args.audio_track,a,sample(b)-sample(a))
            write_wav(folder/"original.wav",x,48000)
            log.update(frames=len(x),range_s=[a,b],channels=2,sample_rate_hz=48000)
        else:
            if args.command=="mux" and (len(args.audio)!=1 or args.stems or args.blind or args.match):
                raise ValueError("Use compare for multiple masters, stems, matching or blind review")
            render(pic,folder,args,log)
        if pic.hash()!=pic.info["sha256"]:
            raise ValueError("Picture changed during processing")
        log["hashes"]={p.relative_to(folder).as_posix():digest(p) for p in folder.rglob("*") if p.is_file()}
        publish(folder,dest/"provenance.json",log)
    return log


def main():
    args=parser().parse_args()
    try:
        print(json.dumps(generate(args),allow_nan=False))
        return 0
    except Exception as exc:
        print(json.dumps(dict(error=str(exc))),file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
