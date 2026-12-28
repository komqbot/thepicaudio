"""Render and verify a versioned synthesis recipe without an input asset."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .audio_analysis import analyze, analyze_samples
from .audio_io import write_wav
from .audio_processing import OPERATIONS, parameters, process
from .audio_recipe import digest, output_path, publish, reject_constant, unique, versions
from .sound_synthesis import bounded, curve, fields, integer, render_layer

MAX_FRAMES = 1_500_000
KEYS = ("schema_version", "duration_s", "sample_rate_hz", "channels", "seed", "layers",
        "combine", "operations", "format", "output", "validation")


def automated_gain(step):
    return (step["op"] == "gain" and isinstance(step.get("params"), dict)
            and isinstance(step["params"].get("db"), dict))


def preflight(recipe):
    fields(recipe, KEYS, KEYS)
    if recipe["schema_version"] != "synthesis-1.0" or recipe["combine"] != "sum":
        raise ValueError("Expected synthesis-1.0 and sum")
    if recipe["format"] != {"container": "WAV", "subtype": "FLOAT"}:
        raise ValueError("Expected WAV FLOAT")
    rate = integer(recipe["sample_rate_hz"], 8000, 192000)
    channels = integer(recipe["channels"], 1, 2)
    integer(recipe["seed"], 0, 2**63 - 1)
    duration = bounded(recipe["duration_s"], .001, 30)
    frames = round(duration * rate)
    if frames > MAX_FRAMES:
        raise ValueError("Render exceeds frame budget")
    layers = recipe["layers"]
    if not isinstance(layers, list) or not 1 <= len(layers) <= 32 or frames * len(layers) > 12000000:
        raise ValueError("Expected 1..32 layers within work budget")
    settings = recipe["validation"]
    fields(settings, ["max_peak", "frames", "channels", "sample_rate_hz"])
    for key, value in settings.items():
        if key == "max_peak":
            if not bounded(value, 0, 1):
                raise ValueError("Expected positive peak bound")
        else:
            integer(value, 1, 1920000)
    steps = recipe["operations"]
    if not isinstance(steps, list) or len(steps) > 32:
        raise ValueError("Expected at most 32 operations")
    for step in steps:
        fields(step, ["op", "params"], ["op"])
        name = step["op"]
        if name == "convolution":
            raise ValueError("Use a processing recipe for external IRs")
        if automated_gain(step):
            fields(step["params"], ["db"])
            continue
        p = parameters(name, step.get("params", {}))
        frames += sum(round(p.get(k, 0) * rate) for k in ("before_s", "after_s", "tail_s"))
        if name == "resample":
            frames = math.ceil(frames * p["sample_rate_hz"] / rate)
            rate = p["sample_rate_hz"]
        if name == "time_stretch":
            frames = math.ceil(frames / p["factor"]) + 2048
        if name == "channel_map" and len(p["indices"]) > 2:
            raise ValueError("Synthesis supports up to two channels")
        if frames > MAX_FRAMES or frames > 30 * rate:
            raise ValueError("Post-processing exceeds duration or frame budget")
    return round(duration * recipe["sample_rate_hz"]), recipe["sample_rate_hz"], channels


def synthesize(recipe, log, *, work_budget=None):
    frames, rate, channels = preflight(recipe)
    time = np.arange(frames) / rate
    mix = np.zeros(frames)
    budget = [48000000 if work_budget is None else min(48000000, work_budget[0])]
    initial_work = budget[0]
    log.update(layers=[], history=[], rng="PCG64", seed=recipe["seed"])
    for i, layer in enumerate(recipe["layers"]):
        try:
            rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([recipe["seed"], i])))
            record = dict(generator=layer["generator"], stream=i)
            log["layers"].append(record)
            y = render_layer(layer, time, recipe["duration_s"], rate, rng, record, budget)
            if not np.isfinite(y).all():
                raise ValueError("Non-finite generated audio")
            record["peak"] = float(np.max(np.abs(y)))
            mix += y
        except Exception as exc:
            raise ValueError(f"Layer {i}: {exc}") from exc
    if work_budget is not None:
        work_budget[0] -= initial_work - budget[0]
    log["mix_peak"] = float(np.max(abs(mix)))
    x = np.repeat(mix.astype("float32")[:, None], channels, axis=1)
    for i, step in enumerate(recipe["operations"]):
        if automated_gain(step):
            db = curve(step["params"]["db"], np.arange(len(x)) / rate, len(x) / rate, -120, 60)
            x = OPERATIONS["gain"][1](x, rate, db=db[:, None]).astype("float32")
            if not np.isfinite(x).all():
                raise ValueError(f"Nonfinite automated gain at step {i}")
            log["history"].append(dict(**step, frames=len(x), channels=x.shape[1],
                                       sample_rate_hz=rate, peak=float(np.max(abs(x)))))
        else:
            try:
                x, rate = process(x, rate, [step], log["history"])
            except ValueError as exc:
                raise ValueError(f"Operation {i}: {exc}") from exc
    return x, rate


def run(filename, dry=False, log=None):
    if log is None:
        log = {}
    log.update(warnings=[], errors=[], dry_run=dry)
    path = Path(filename).resolve(strict=True)
    if path.stat().st_size > 262144:
        raise ValueError("Recipe exceeds 256 KiB")
    recipe = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                        parse_constant=reject_constant)
    log["recipe"] = recipe
    fields(recipe, KEYS, KEYS)
    dest = output_path(path.parent, recipe["output"])
    y, rate = synthesize(recipe, log)
    log["versions"] = versions()
    for module in ("sound_synthesis", "synthesis_recipe", "synthesize"):
        log["versions"]["code_sha256"][module] = digest(Path(__file__).with_name(module + ".py"))
    if len(y) > min(30 * rate, MAX_FRAMES) or not np.isfinite(y).all():
        raise ValueError("Invalid final samples or length")
    actual = dict(frames=len(y), channels=y.shape[1], sample_rate_hz=rate)
    peak = float(np.max(abs(y)))
    log["validation"] = dict(**actual, peak=peak, nonfinite_samples=0,
                             over_fs_samples=int(np.count_nonzero(abs(y) > 1)))
    for key, value in recipe["validation"].items():
        if (peak > value if key == "max_peak" else actual[key] != value):
            raise ValueError(f"Output validation failed: {key}")
    if max([log["mix_peak"]] + [s["peak"] for s in log["history"][:-1]]) > 1:
        log["warnings"].append("Internal float exceeded full scale")
    if not peak:
        log["warnings"].append("Silent render")
    if peak >= 1:
        log["warnings"].append("Full scale or higher: check playback headroom")

    def measure(report):
        log["analysis"] = report
        tp = report["metrics"]["true_peak_dbtp"]
        if tp is not None and tp >= 0:
            log["warnings"].append("True peak at or above 0 dBTP")
        log["warnings"].extend(report["warnings"])

    if dry:
        measure(analyze_samples(y, rate, actual)[0])
        return log
    with TemporaryDirectory(dir=dest.parent.parent) as staging:
        folder = Path(staging)
        wav = folder / dest.name
        write_wav(wav, y, rate)
        report, view = analyze(wav)
        if (report["source"]["sample_rate_hz"] != rate or report["source"]["subtype"] != "FLOAT"
                or not np.array_equal(y, view[0])):
            raise ValueError("WAV round trip mismatch")
        report["source"]["path"] = str(dest)
        measure(report)
        log["validation"]["wav_round_trip"] = True
        log.update(output=str(dest), output_sha256=digest(wav))
        publish(folder, dest, log)
    return log
