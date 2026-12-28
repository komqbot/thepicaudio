"""Sample-indexed clips and deterministic acyclic offline routing."""
from decimal import Decimal, ROUND_HALF_UP
import re

import numpy as np

from .audio_recipe import local
from .mix_sources import LIMITS, Sources, shape
from .sound_synthesis import bounded, curve, fields, integer

PROJECT = ["schema_version", "metadata", "sample_rate_hz", "channels", "duration", "seed",
           "sources", "tracks", "buses", "master", "export", "validation"]
CLIP = ["source", "start", "offset", "duration", "trim_in", "trim_out", "gain_db",
        "fade_in", "fade_out", "crossfade", "repeat", "pitch_semitones", "stretch",
        "operations"]
NODE = ["id", "name", "gain_db", "operations", "output_bus", "sends"]
TRACK = NODE + ["clips", "pan", "mute", "solo"]
MASTER = ["gain_db", "operations"]
SEND = ["bus", "db", "mode"]
SCHEMA = dict(schema_version="mix-1.0", required=PROJECT, limits=LIMITS,
              seed_policy=["recipe","project"], sample_rate_hz=[8000,192000], channels=[1,2],
              asset=dict(type="asset",required=["type","library_id","asset_id","sha256"]),
              source=dict(required=["type","path"], types=["audio","processing","synthesis"],
                          optional=["license"]),
              track=dict(fields=TRACK, required=["id","name","clips"]),
              bus=dict(fields=NODE, required=["id","name"]), master=MASTER,
              clip=dict(fields=CLIP, required=["source","start"], repeat_total=[1,256],
                        pitch_semitones=[-24,24], stretch=[.25,4]),
              send=dict(fields=SEND, modes=["pre","post"], default_mode="post"),
              time=["integer_frames", {"seconds":"number"}], interval="[start,end)",
              automation=dict(gain_db=[-120,24], pan=[-1,1], point_time="seconds",
                              interpolation=["linear","smooth","exponential","step"]),
              export=dict(output="new-folder/file.wav", format=dict(container="WAV",subtype="FLOAT")),
              defaults=dict(output_bus="master", gain_db=0, pan=0, repeat=1, seed_policy="recipe",
                            fade_in=0, fade_out=0, trim_in=0, trim_out=0, offset=0,
                            mute=False, solo=False, sends=[], operations=[]),
              constraints=dict(id_pattern="^[A-Za-z][A-Za-z0-9_-]{0,47}$", sends_per_node=8,
                               automation_points=[1,128], send_db=[-120,24],
                               conversion_scope="source", clip_only_timing=["trim","pad","pitch_shift","time_stretch"],
                               topology="DAG", output_type="float32", stem_position="post"),
              validation=["max_peak","channels","frames","sample_rate_hz","analyze_stems"])


def frames(value, rate):
    if isinstance(value, dict):
        fields(value, ["seconds"], ["seconds"])
        seconds = bounded(value["seconds"], 0, 3600)
        return int((Decimal(str(seconds)) * rate).to_integral_value(rounding=ROUND_HALF_UP))
    return integer(value, 0, 3600 * rate)


def identifier(name):
    if not isinstance(name, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", name):
        raise ValueError("Expected ASCII identifier")
    return name


def flag(obj, key):
    v = obj.get(key, False)
    if type(v) is not bool:
        raise ValueError(f"Expected boolean {key}")
    return v


def routing(tracks, buses, master):
    fields(master, MASTER)
    names = {"master"}
    targets = {"master"}
    for group, schema in ((buses, NODE), (tracks, TRACK)):
        for node in group:
            fields(node, schema, ["id","name"] + (["clips"] if group is tracks else []))
            name = identifier(node["id"])
            if name.lower() in names or not isinstance(node["name"], str) or not node["name"].strip():
                raise ValueError("Invalid or duplicate route ID/name")
            names.add(name.lower())
            if group is buses:
                targets.add(name)
            else:
                flag(node, "mute")
                flag(node, "solo")
    edges = {}
    for node in tracks + buses:
        sends = node.get("sends", [])
        if not isinstance(sends, list) or len(sends) > 8:
            raise ValueError("Invalid sends")
        routes = {node.get("output_bus", "master")}
        for send in sends:
            fields(send, SEND, ["bus","db"])
            bounded(send["db"], -120, 24)
            if send.get("mode", "post") not in ("pre","post"):
                raise ValueError("Invalid send mode")
            routes.add(send["bus"])
        if routes - targets:
            raise ValueError("Unknown output or send bus")
        edges[node["id"]] = routes
    pending = {node["id"] for node in buses}
    order = []
    while pending:
        ready = sorted(pending - set().union(*(edges[name] for name in pending)))
        if not ready:
            raise ValueError("Bus routing cycle")
        order.extend(ready)
        pending.difference_update(ready)
    return order


def control(value, n, sr, low=-120, high=24):
    if isinstance(value, dict):
        return curve(value, np.arange(n) / sr, n / sr, low, high)[:, None]
    return bounded(value, low, high)


def scale(x, db, sr):
    return x * np.power(10., control(db, len(x), sr) / 20)


def peak(x):
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite mix samples")
    return float(np.max(np.abs(x)))


def assemble(clips, sources, buffers, settings, report):
    n, channels, sr = settings
    track = np.zeros((n, channels))
    previous = None
    for clip in clips:
        fields(clip, CLIP, ["source","start"])
        if not isinstance(clip["source"], str) or clip["source"] not in sources:
            raise ValueError(f"Unknown source: {clip['source']}")
        x = sources[clip["source"]]
        args = {k:frames(clip.get(k, 0), sr) for k in
                ("offset","start","trim_in","trim_out","fade_in","fade_out","crossfade")}
        start, offset = args["start"], args["offset"]
        span = frames(clip["duration"], sr) if "duration" in clip else len(x) - offset
        if offset >= len(x) or span < 1 or span > LIMITS["frames"]:
            raise ValueError("Invalid source interval")
        left = offset + args["trim_in"]
        right = offset + span - args["trim_out"]
        if left >= right:
            raise ValueError("Trim removes entire clip")
        size = right - left
        buffers.reserve(work=size * channels)
        region = np.zeros((size, channels), dtype=np.float32)
        if left < len(x):
            region[:min(size,len(x)-left)] = x[left:right]
        record = dict(source=clip["source"], **args, duration=span, history=[],
                      pitch_semitones=clip.get("pitch_semitones",0), stretch=clip.get("stretch",1))
        report.append(record)
        steps = []
        for key, op, param in [("pitch_semitones","pitch_shift","semitones"),
                               ("stretch","time_stretch","factor")]:
            if key in clip:
                steps.append(dict(op=op, params={param:clip[key]}))
        extra = clip.get("operations", [])
        if not isinstance(extra, list):
            raise ValueError("Expected clip operations array")
        y, _ = buffers.effects(region, sr, steps + extra, record, buffers.root, "clip")
        record["processed_peak"] = peak(y)
        repeats = integer(clip.get("repeat", 1), 1, 256)
        count = len(y) * repeats
        if count > LIMITS["frames"]:
            raise ValueError("Repeated clip exceeds limit")
        buffers.reserve(work=count * channels)
        if start >= n or start + count > n:
            buffers.log["warnings"].append(f"Clip at {start} cropped by project")
        z = scale(np.tile(y, (repeats, 1)), clip.get("gain_db", 0), sr)
        a, b = args["fade_in"], args["fade_out"]
        if max(a,b) > count:
            raise ValueError("Fade longer than clip")
        if a:
            z[:a] *= np.linspace(0,1,a)[:,None] if a > 1 else 0
        if b:
            z[-b:] *= np.linspace(1,0,b)[:,None] if b > 1 else 0
        overlap = args["crossfade"]
        if overlap:
            if previous is None:
                raise ValueError("Crossfade requires previous clip")
            pos, old, last_overlap = previous
            if (start < pos + last_overlap or pos + len(old) != start + overlap
                    or overlap > count or overlap < 2):
                raise ValueError("Expected exact non-overlapping crossfade windows")
            weights = np.linspace(0,1,overlap)[:,None]
            old[-overlap:] *= 1 - weights
            z[:overlap] *= weights
        if previous is not None:
            pos, old, _ = previous
            if pos < n:
                track[pos:pos+len(old)] += old[:n-pos]
        previous = start, z, overlap
        record.update(frames=count, repeat=repeats, gain_db=clip.get("gain_db", 0),
                      peak_before_crossfade=peak(z))
    if previous is not None:
        pos, old, _ = previous
        if pos < n:
            track[pos:pos+len(old)] += old[:n-pos]
    return track


def render(project, root, log):
    fields(project, PROJECT + ["seed_policy"], PROJECT)
    policy = project.get("seed_policy", "recipe")
    if policy not in ("recipe", "project"):
        raise ValueError("Unknown seed policy")
    log.update(seed_policy=policy, seed=project["seed"])
    if project["schema_version"] != "mix-1.0" or not isinstance(project["metadata"], dict):
        raise ValueError("Expected mix-1.0 with metadata")
    integer(project["seed"], 0, 2**63-1)
    rate = integer(project["sample_rate_hz"], 8000, 192000)
    channels = integer(project["channels"], 1, 2)
    n = integer(frames(project["duration"], rate), 1, min(rate * LIMITS["seconds"], LIMITS["frames"]))
    tracks, buses = project["tracks"], project["buses"]
    if (not isinstance(tracks, list) or not 1 <= len(tracks) <= LIMITS["tracks"]
            or not isinstance(buses, list) or len(buses) > LIMITS["buses"]):
        raise ValueError("Track or bus count exceeds limit")
    order = routing(tracks, buses, project["master"])
    if any(not isinstance(t["clips"], list) for t in tracks) or sum(
            len(t["clips"]) for t in tracks) > LIMITS["clips"]:
        raise ValueError("Invalid clips or clip count")
    definitions = project["sources"]
    if not isinstance(definitions, dict) or not 1 <= len(definitions) <= LIMITS["sources"]:
        raise ValueError("Invalid sources")
    refs = Sources(root, log, n, channels, len(tracks) + len(buses) + 1)
    sources = {}
    converted = {}
    log.update(sources={}, routes={}, order=[t["id"] for t in tracks] + order + ["master"])
    for key, spec in definitions.items():
        identifier(key)
        if isinstance(spec, dict) and spec.get("type") == "asset":
            path, origin = refs.pinned({k:v for k,v in spec.items() if k != "type"})
            x, sr, info = refs.load(path,"audio",origin=origin)
            if info["sha256"] != origin["sha256"]:
                raise ValueError("Cached asset hash mismatch")
        else:
            fields(spec, ["type","path","license"], ["type","path"])
            path = local(root, spec["path"])
            x, sr, info = refs.load(path, spec["type"])
            origin = None
        if path not in converted:
            converted[path] = refs.convert(x, sr, rate, channels)
        sources[key] = converted[path]
        log["sources"][key] = dict(path=info["path"], sha256=info["sha256"],
                                   license=origin or spec.get("license"), converted=shape(sources[key], rate))
    if channels == 1 and any("pan" in t for t in tracks):
        raise ValueError("Pan requires stereo project")
    solo = any(t.get("solo") and not t.get("mute") for t in tracks)
    output = {}
    sums = {key:np.zeros((n,channels)) for key in order + ["master"]}
    nodes = {t["id"]:t for t in tracks + buses}
    nodes["master"] = project["master"]
    for key in log["order"]:
        node = nodes[key]
        record = dict(id=key, history=[], gain_db=node.get("gain_db",0))
        if "clips" in node:
            record.update(mute=node.get("mute",False), solo=node.get("solo",False))
        log["routes"][key] = record
        if "clips" in node:
            record.update(clips=[], pan=node.get("pan",0),
                          active=not node.get("mute") and (not solo or node.get("solo",False)))
            x = assemble(node["clips"], sources, refs, (n,channels,rate), record["clips"])
        else:
            x = sums.pop(key)
        record["input_peak"] = peak(x)
        wet, _ = refs.effects(x.astype("float32"), rate, node.get("operations", []), record, root, "route")
        if wet.shape != (n,channels):
            raise ValueError("Unexpected route shape")
        if not record.get("active", True):
            wet = np.zeros_like(wet)
        pre = wet.astype(float)
        if "pan" in record and channels == 2:
            position = control(record["pan"], n, rate, -1, 1)
            theta = (position + 1) * np.pi / 4
            pre[:,0:1] *= np.where(position == 1, 0, np.cos(theta))
            pre[:,1:2] *= np.sin(theta)
        post = scale(pre, record["gain_db"], rate)
        record.update(pre_peak=peak(pre), peak=peak(post))
        output[key] = post.astype("float32")
        shape(output[key], rate)
        if key != "master":
            target = node.get("output_bus","master")
            record.update(output_bus=target, sends=[])
            sums[target] += post
            for send in node.get("sends", []):
                mode = send.get("mode","post")
                signal = (pre if mode == "pre" else post) * 10 ** (send["db"] / 20)
                sums[send["bus"]] += signal
                record["sends"].append(dict(**(send | {"mode":mode}), peak=peak(signal)))
    return output, rate, refs
