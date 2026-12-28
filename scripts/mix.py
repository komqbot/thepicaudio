"""Offline JSON multitrack CLI and export."""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audio_analysis import analyze_samples
from scripts.audio_io import read_audio, write_wav
from scripts.audio_recipe import check_result, digest, output_path, publish, versions
from scripts.mix_sources import load_json, shape
from scripts.multitrack import SCHEMA, flag, peak, render
from scripts.sound_synthesis import bounded, fields, integer


def run(filename, dry=False, stems=False, plots=False):
    project_path = Path(filename).resolve(strict=True)
    project_hash = digest(project_path)
    project = load_json(project_path)
    fields(project, SCHEMA["required"] + ["seed_policy"], SCHEMA["required"])
    export = project["export"]
    fields(export, ["output","format"], ["output","format"])
    if export["format"] != {"container":"WAV","subtype":"FLOAT"}:
        raise ValueError("Expected WAV FLOAT")
    dest = output_path(project_path.parent, export["output"])
    settings = project["validation"]
    fields(settings, SCHEMA["validation"])
    analyze_stems = flag(settings, "analyze_stems")
    bounds = {k:v for k,v in settings.items() if k != "analyze_stems"}
    for key, value in bounds.items():
        if key == "max_peak":
            if not bounded(value, 0, 1):
                raise ValueError("Positive max_peak required")
        else:
            integer(value, 1, 2880000)
    log = dict(project=project, project_sha256=project_hash, seed=project["seed"],
               dry_run=dry, warnings=[], errors=[], versions=versions(), hashes={}, levels={},
               stems=stems, plots=plots and not dry, stem_analysis={})
    for name in ("mix","mix_sources","multitrack","sound_synthesis","synthesis_recipe"):
        log["versions"]["code_sha256"][name] = digest(Path(__file__).with_name(name + ".py"))
    signals, rate, refs = render(project, project_path.parent, log)
    master = signals["master"]
    actual = shape(master, rate)
    settings_peak = peak(master)
    check_result(bounds, actual, settings_peak)
    log["validation"] = dict(**actual, peak=settings_peak, nonfinite_samples=0,
                             over_fs_samples=int(np.count_nonzero(abs(master) > 1)))
    track_ids = {t["id"] for t in project["tracks"]}
    if project["channels"] == 2:
        log["warnings"].append("Equal-power stereo pan scales each side at center by 1/sqrt(2)")
    if any(r["history"] for r in log["routes"].values()) or any(
            c["history"] for t in track_ids for c in log["routes"][t]["clips"]):
        log["warnings"].append("No automatic plugin latency compensation. Tails stop at project end.")
    for route_id, route in log["routes"].items():
        internal = [route["input_peak"], route["pre_peak"]]
        internal.extend(step["peak"] for step in route["history"])
        for clip in route.get("clips", []):
            internal.extend([clip["processed_peak"], clip["peak_before_crossfade"]])
            internal.extend(step["peak"] for step in clip["history"])
        internal.extend(send["peak"] for send in route.get("sends", []))
        route["internal_peak"] = max(internal)
        if route["internal_peak"] > 1:
            log["warnings"].append(f"{route_id}: intermediate float exceeds full scale")
    for key, x in signals.items():
        level = peak(x)
        log["levels"][key] = dict(peak=level, rms=float(np.sqrt(np.mean(np.square(x,dtype=float)))),
                                  over_fs_samples=int(np.count_nonzero(abs(x)>1)))
        if level >= 1:
            log["warnings"].append(f"{key}: float at or above full scale; playback may clip")
        if key != "master" and analyze_stems:
            log["stem_analysis"][key] = analyze_samples(x, rate, actual)[0]
    report, view = analyze_samples(master, rate, actual | {"path":str(dest), "subtype":"FLOAT"})
    log["analysis"] = report
    log["warnings"].extend(report["warnings"])
    tp = report["metrics"]["true_peak_dbtp"]
    if tp is not None and tp >= 0:
        log["warnings"].append("Master true peak at or above 0 dBTP")
    if not settings_peak:
        log["warnings"].append("Silent master")
    refs.verify()
    if digest(project_path) != project_hash:
        raise ValueError("Project changed during render")
    if dry:
        return log

    with TemporaryDirectory(dir=dest.parent.parent) as temp:
        folder = Path(temp)
        for key, x in signals.items():
            if key == "master":
                wav = folder / dest.name
            elif stems:
                prefix = "track" if key in track_ids else "bus"
                wav = folder / f"{prefix}-{key}.wav"
            else:
                continue
            write_wav(wav, x, rate)
            decoded, sr, info = read_audio(wav)
            if (sr != rate or info["subtype"] != "FLOAT" or decoded.shape != master.shape
                    or not np.array_equal(decoded, x)):
                raise ValueError(f"WAV round trip failed: {key}")
            log["hashes"][wav.name] = digest(wav)
        if plots:
            from scripts.audio_plots import render as draw
            (folder / "plots").mkdir()
            draw(folder / "plots", report, view)
        log.update(output=str(dest), output_sha256=log["hashes"][dest.name])
        log["validation"]["wav_round_trip"] = True
        publish(folder, dest, log)
    return log


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--project", type=Path)
    mode.add_argument("--describe-schema", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--plots", action="store_true")
    parser.add_argument("--stems", action="store_true")
    args = parser.parse_args()
    try:
        result = SCHEMA if args.describe_schema else run(args.project, args.dry_run, args.stems, args.plots)
        print(json.dumps(result, allow_nan=False))
        return 0
    except Exception as exc:
        print(json.dumps(dict(error=str(exc))), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
