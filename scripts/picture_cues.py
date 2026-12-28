"""Visual events, optional capture telemetry and a mix-1.0 compiler."""
import csv
import math
from pathlib import Path

from .audio_processing import parameters
from .audio_recipe import digest
from .mix_sources import load_json
from .multitrack import identifier
from .picture_media import sample
from .sound_synthesis import fields, bounded, integer

STATE_FIELDS = ["time_s","velocity","acceleration","throttle","engine_state","landing_state",
                "distance_m","event"]
NUMERIC = ["velocity","acceleration","throttle","distance_m"]
CATEGORIES = ["continuous","impact","transition","ambient","ui","mechanism","accent"]
CUE = ["id","event","start_s","end_s","sync_s","category","layers","intensity",
       "perspective","criteria","confidence","notes"]
LAYER = ["role","source","anchor_s","gain_db","pan","fade_in_s","fade_out_s","operations",
         "automation"]
SCHEMA = dict(schema_version="picture-1.0",cue=CUE,optional=["marker","occurrence","offset_s"],
              categories=CATEGORIES,layer=LAYER,state=STATE_FIELDS,
              controls=["gain_db","pan"],state_fields=NUMERIC,states="JSON array or CSV with time_s",
              source_types=["audio","synthesis","processing","asset"])


def string(value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("Expected nonempty text")
    return value


def states(path, duration):
    if not path:
        return []
    path = Path(path)
    if path.suffix.lower()==".csv":
        if path.stat().st_size > 2**20:
            raise ValueError("CSV exceeds 1 MiB")
        with path.open(encoding="utf-8-sig",newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)):
                raise ValueError("Invalid CSV header")
            data = []
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError("CSV column count mismatch")
                data.append({k:float(v) if k in NUMERIC+["time_s"] else v for k,v in row.items() if v.strip()})
    else:
        data = load_json(path)
    if not isinstance(data,list) or not 1 <= len(data) <= 20000:
        raise ValueError("Expected 1..20000 state samples")
    last = -1
    for row in data:
        fields(row,STATE_FIELDS,["time_s"])
        t = bounded(row["time_s"],0,duration)
        if t <= last:
            raise ValueError("Expected strictly increasing capture times")
        last = t
        for key,value in row.items():
            if key=="time_s":
                continue
            if key in NUMERIC:
                bounded(value,0 if key in ("throttle","distance_m") else -1e9,1 if key=="throttle" else 1e9)
            else:
                string(value)
    return data


def automation(control, data, key):
    fields(control,["field","input","output","interpolation"],["field","input","output"])
    signal = control["field"]
    if signal not in NUMERIC:
        raise ValueError("Expected numeric telemetry field")
    limits = (-120,24) if key=="gain_db" else (-1,1)
    bounds = control["input"]
    targets = control["output"]
    if not all(isinstance(pair,list) and len(pair)==2 for pair in (bounds,targets)):
        raise ValueError("Expected two endpoints")
    a,b = [bounded(v,-1e9,1e9) for v in bounds]
    lo,hi = [bounded(v,*limits) for v in targets]
    mode = control.get("interpolation","linear")
    if b<=a or mode not in ("smooth","linear","step"):
        raise ValueError("Expected increasing input range and linear, smooth or step")
    points = []
    for row in data:
        if signal in row:
            u = min(1,max(0,(row[signal]-a)/(b-a)))
            points.append([row["time_s"],lo+(hi-lo)*u])
    if not 1 <= len(points) <= 128:
        raise ValueError(f"{signal}: provide 1..128 keyframes; reduce dense telemetry explicitly")
    return dict(points=points,interpolation=mode)


def compile_sheet(filename, pic, state_file=None):
    filename = Path(filename).resolve(strict=True)
    spec = load_json(filename)
    required = ["schema_version","sample_rate_hz","channels","duration_s","seed","sources","cues",
                "master","export","validation"]
    fields(spec, required+["brief","picture_sha256"], required)
    if spec["schema_version"] != "picture-1.0":
        raise ValueError("Expected picture-1.0")
    if spec.get("picture_sha256",pic.info["sha256"]) != pic.info["sha256"]:
        raise ValueError("Picture hash mismatch")
    rate = integer(spec["sample_rate_hz"],8000,192000)
    channels = integer(spec["channels"],1,2)
    total = bounded(spec["duration_s"],.001,60)
    length = sample(total,rate)
    if pic.info["duration_s"] is not None and sample(pic.info["duration_s"],rate) != length:
        raise ValueError("Cue sheet must match picture length")
    if not isinstance(spec["cues"],list) or not 1<=len(spec["cues"])<=128:
        raise ValueError("Expected 1..128 cues")
    data = states(state_file,total)
    meta = dict(picture_sha256=pic.info["sha256"],sheet_sha256=digest(filename),brief=spec.get("brief",{}),
                cues=[],state_sha256=digest(Path(state_file)) if state_file else None)
    tracks = []
    ids = set()
    for cue in spec["cues"]:
        fields(cue,CUE+["marker","occurrence","offset_s"],CUE)
        cid = identifier(cue["id"])
        if cid.lower() in ids:
            raise ValueError("Duplicate cue ID")
        ids.add(cid.lower())
        for key in ("event","perspective","criteria","notes"):
            string(cue[key])
        if cue["category"] not in CATEGORIES:
            raise ValueError("Invalid cue category")
        bounded(cue["intensity"],0,1)
        bounded(cue["confidence"],0,1)
        begin, sync, end = [sample(bounded(cue[k],0,total),rate) for k in ("start_s","sync_s","end_s")]
        if not 0 <= begin <= sync < end <= length:
            raise ValueError("Cue requires start <= sync < end in project")
        event = dict(cue)
        if "marker" in cue:
            matching = [row for row in data if row.get("event")==string(cue["marker"])]
            occurrence = integer(cue.get("occurrence",1),1,20000)
            if len(matching)<occurrence:
                raise ValueError(f"Missing marker for {cid}")
            captured = sample(matching[occurrence-1]["time_s"],rate)
            delta = captured-sync
            begin,sync,end = begin+delta,captured,end+delta
            event["timing_origin"] = "state"
        else:
            if "occurrence" in cue:
                raise ValueError("occurrence requires marker")
            event["timing_origin"] = "reviewed"
        shift = sample(bounded(cue.get("offset_s",0),-60,60),rate)
        begin,sync,end = begin+shift,sync+shift,end+shift
        if not 0<=begin<=sync<end<=length:
            raise ValueError(f"{cid} shifted outside picture")
        event.update(resolved_start_s=begin/rate,resolved_sync_s=sync/rate,resolved_end_s=end/rate,
                     sync_sample=sync,display_frame=pic.at(sync/rate))
        meta["cues"].append(event)
        if not isinstance(cue["layers"],list) or not cue["layers"]:
            raise ValueError("Expected layer responsibilities")
        for i,layer in enumerate(cue["layers"]):
            fields(layer,LAYER,["role","source"])
            string(layer["role"])
            if identifier(layer["source"]) not in spec["sources"]:
                raise ValueError("Unknown source")
            anchor = sample(bounded(layer.get("anchor_s",(sync-begin)/rate),0,total),rate)
            start = sync - anchor
            if not begin<=start<end:
                raise ValueError("Layer start outside cue; revise start or anchor")
            clip = dict(source=layer["source"],start=start,duration=end-start)
            for key in ("fade_in","fade_out"):
                clip[key] = sample(bounded(layer.get(key+"_s",0),0,(end-start)/rate),rate)
            track = dict(id=identifier(f"{cid}_{i}"),name=layer["role"],clips=[clip],
                         gain_db=layer.get("gain_db",0),operations=layer.get("operations",[]))
            if "pan" in layer:
                track["pan"] = layer["pan"]
            links = layer.get("automation",{})
            fields(links,["gain_db","pan"])
            for key,ctrl in links.items():
                if key in layer:
                    raise ValueError(f"Conflicting {key} control")
                track[key] = automation(ctrl,data,key)
            if channels==1 and "pan" in track:
                raise ValueError("Pan needs stereo")
            if not isinstance(track["operations"],list):
                raise ValueError("Expected operations array")
            for op in track["operations"]:
                fields(op,["op","params"],["op"])
                parameters(op["op"],op.get("params",{}))
            tracks.append(track)
    if len(tracks)>24:
        raise ValueError("Cue layers exceed 24 mixer tracks")
    return dict(schema_version="mix-1.0", metadata=meta, sample_rate_hz=rate,channels=channels,
                duration=length,seed=spec["seed"],sources=spec["sources"],tracks=tracks,buses=[],
                master=spec["master"],export=spec["export"],validation=spec["validation"])
