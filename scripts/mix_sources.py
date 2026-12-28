"""Local, content-tracked inputs and bounded calls to existing recipe engines."""
import json
import math

import numpy as np
import soundfile as sf

from .audio_io import read_audio
from .audio_processing import parameters, process, resampled
from .audio_recipe import check_result, digest, local, reject_constant, unique, validate
from .sound_synthesis import fields
from .synthesis_recipe import preflight, synthesize

LIMITS = dict(seconds=60, frames=2880000, tracks=24, clips=128, buses=12, sources=32,
              files=64, depth=8, operations=128, samples=48000000, work=240000000,
              estimated_bytes=768 * 1024**2)


def finite_number(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("Non-finite JSON number")
    return value


def load_json(path):
    if not path.is_file() or path.stat().st_size > 524288:
        raise ValueError("Expected a local JSON file up to 512 KiB")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=reject_constant, parse_float=finite_number)


def shape(x, sr):
    if (x.ndim != 2 or not len(x) or x.shape[1] not in (1, 2)
            or not np.isfinite(x).all() or not 8000 <= sr <= 192000):
        raise ValueError("Expected finite mono/stereo, 8000..192000 Hz")
    return dict(frames=len(x), channels=x.shape[1], sample_rate_hz=sr)


class Sources:
    def __init__(self, root, log, frames, channels, buffers):
        self.root = root
        self.log = log
        self.files = {}
        self.cache = {}
        self.active = set()
        self.harmonics = [96000000]
        self.usage = dict(samples=0, operations=0, work=0,
                          estimated_bytes=frames * (144 + 8 * channels * (buffers + 4)))
        log.update(resources=self.usage, dependencies=[])
        self.reserve(frames * channels * buffers)

    def reserve(self, samples=0, work=0, operations=0, extra=0):
        for key, value in dict(samples=samples, work=work, operations=operations).items():
            self.usage[key] += value
            if self.usage[key] > LIMITS[key]:
                raise ValueError(f"Exceeded {key} budget")
        self.usage["estimated_bytes"] += extra
        if self.usage["estimated_bytes"] > LIMITS["estimated_bytes"]:
            raise ValueError("Estimated memory exceeds budget")

    def audio(self, path):
        x, sr, meta = self.load(path, "audio")
        return x, sr, meta["source"]

    def pinned(self, ref):
        from .asset_store import resolve
        path, origin = resolve(ref)
        if origin["license_status"] != "confirmed":
            self.log["warnings"].append(f"Review license: {origin['asset_id']} / {origin['license_status']}")
        return path, origin

    def load(self, path, kind, *, origin=None):
        if path in self.active or len(self.active) >= LIMITS["depth"]:
            raise ValueError("Source cycle or depth exceeded")
        if path in self.cache:
            if self.files[path]["type"] != kind:
                raise ValueError("Conflicting source types")
            return self.cache[path]
        if (not path.is_file() or len(self.files) >= LIMITS["files"]
                or path.stat().st_size > 256 * 1024**2):
            raise ValueError("Invalid dependency or too many files")
        self.active.add(path)
        entry = dict(path=str(path.relative_to(self.root)) if origin is None else str(path),
                     type=kind, sha256=digest(path))
        if origin is not None:
            entry["asset"] = origin
            if entry["sha256"] != origin["sha256"]:
                raise ValueError("Asset hash mismatch")
        self.files[path] = entry
        self.log["dependencies"].append(entry)
        if kind == "audio":
            # Read the header before decoding: avoid unbounded fallback expansion.
            info = sf.info(path)
            if info.channels not in (1, 2) or not 8000 <= info.samplerate <= 192000:
                raise ValueError("Unsupported source layout or rate")
            if not 0 < info.frames <= LIMITS["frames"]:
                raise ValueError("Audio source exceeds frame limit")
            self.reserve(info.frames * info.channels, extra=info.frames * info.channels * 8)
            x, sr, entry["source"] = read_audio(path, memory_only=True)
        else:
            recipe = load_json(path)
            entry["recipe"] = recipe
            if kind == "synthesis":
                if local(path.parent, recipe["output"]).suffix.lower() != ".wav":
                    raise ValueError("Expected virtual WAV output")
                count, _, _ = preflight(recipe)
                resolved = recipe
                if self.log["seed_policy"] == "project":
                    resolved = recipe | {"seed":self.log["seed"]}
                self.reserve(count * 2, count * len(recipe["layers"]), len(recipe["operations"]),
                             count * 160)
                x, sr = synthesize(resolved, entry, work_budget=self.harmonics)
                self.usage["harmonic_work"] = 96000000 - self.harmonics[0]
            elif kind == "processing":
                source, _ = validate(path.parent, recipe, embedded=True, asset_log=entry)
                subkind = "audio"
                if "asset" in entry:
                    if entry["asset"]["license_status"] != "confirmed":
                        self.log["warnings"].append(f"Review license: {entry['asset']['asset_id']}")
                elif source.suffix.lower() == ".json":
                    subkind = {"1.0":"processing", "synthesis-1.0":"synthesis"}.get(
                        load_json(source)["schema_version"])
                x, sr, child = self.load(source, subkind, origin=entry.get("asset"))
                if "asset" in entry and entry["asset"]["sha256"] != child["sha256"]:
                    raise ValueError("Processing asset hash mismatch")
                entry.update(input_sha256=child["sha256"], history=[], seed=recipe["seed"])
                x, sr = self.effects(x.copy(), sr, recipe["operations"], entry, path.parent, "source")
            else:
                raise ValueError("Unknown source type")
            check_result(recipe["validation"], shape(x, sr), float(np.max(abs(x))))
        entry["decoded"] = shape(x, sr)
        if len(x) > LIMITS["frames"]:
            raise ValueError("Decoded source exceeds frame limit")
        self.reserve(extra=x.nbytes)
        self.active.remove(path)
        self.cache[path] = (x, sr, entry)
        return self.cache[path]

    def convert(self, x, sr, rate, channels):
        n = math.ceil(len(x) * rate / sr)
        self.reserve(n * channels, work=n * channels, extra=n * channels * 8)
        if n > LIMITS["frames"]:
            raise ValueError("Converted source exceeds frame limit")
        if sr != rate:
            x = resampled(x, sr, rate)
        if x.shape[1] != channels:
            op = "mono" if channels == 1 else "stereo"
            x, _ = process(x, rate, [{"op":op}], [])
        return x

    def effects(self, x, rate, steps, record, root, scope):
        if not isinstance(steps, list):
            raise ValueError("Expected operations array")
        record.setdefault("history", [])

        def impulse(name, step):
            path = local(root, name)
            ir, ir_rate, ref = self.load(path, "audio")
            step["ir_sha256"] = ref["sha256"]
            length = math.ceil(len(ir) * rate / ir_rate)
            self.reserve(work=length * x.shape[1] * 4)
            if length + len(x) > LIMITS["frames"]:
                raise ValueError("IR exceeds convolution budget")
            return path

        for step in steps:
            fields(step, ["op", "params"], ["op"])
            op = step["op"]
            p = parameters(op, step.get("params", {}))
            if scope != "source" and op in ("resample", "channel_map", "mono", "stereo", "pan"):
                raise ValueError(f"{op} requires source scope")
            if scope == "route" and (op in ("trim", "time_stretch", "pad", "pitch_shift")
                                     or p.get("tail_s", 0)):
                raise ValueError(f"Timeline-changing effect on route: {op}")
            size = len(x) + sum(round(rate * p.get(k, 0)) for k in ("before_s","after_s","tail_s"))
            size = math.ceil(size * p.get("sample_rate_hz", rate) / rate)
            if op == "time_stretch":
                size = math.ceil(size / p["factor"]) + 2048
            if size > LIMITS["frames"] or len(p.get("indices", [])) > 2:
                raise ValueError("Effect exceeds size limit")
            self.reserve(work=size * x.shape[1], operations=1)
            x, rate = process(x, rate, [step], record["history"], impulse, load_ir=self.audio)
            if scope == "route" and len(x) > size:
                if op != "convolution":
                    raise ValueError("Unexpected effect length change")
                record["history"][-1]["cropped_frames"] = len(x) - size
                x = x[:size]
                record["history"][-1]["frames"] = len(x)
                self.log["warnings"].append("Convolution cropped to project length")
            if len(x) > LIMITS["frames"]:
                raise ValueError("Result exceeds frame budget")
            shape(x, rate)
        return x, rate

    def verify(self):
        for path, record in self.files.items():
            if digest(path) != record["sha256"]:
                raise ValueError(f"Dependency changed: {path}")
