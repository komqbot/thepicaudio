"""Version 1 recipe runner. Only existing local input files and new output bundles."""
import hashlib
import json
import platform
import re
import subprocess
from tempfile import TemporaryDirectory
from importlib.metadata import version
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf

from .audio_analysis import analyze
from .audio_io import read_audio, write_wav
from .audio_processing import process


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def reject_constant(token):
    raise ValueError(f"Invalid JSON number: {token}")


def local(root, name):
    if (not isinstance(name, str) or not name or Path(name).anchor or
            any(c in name for c in ':*?"<>|') or
            any(part in ("", ".", "..") or part.endswith((" ", ".")) or
                Path(part).is_reserved() for part in re.split(r"[\\/]", name))):
        raise ValueError(f"Invalid local path: {name}")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path escapes recipe folder")
    return path


def validate(root, recipe, *, embedded=False, asset_log=None):
    keys = {"schema_version", "input", "output", "operations", "format", "validation", "seed"}
    if not isinstance(recipe, dict) or set(recipe) != keys or recipe["schema_version"] != "1.0":
        raise ValueError("Expected exact recipe 1.0 fields")
    if recipe["seed"] is not None:
        raise ValueError("No stochastic operations: seed must be null")
    if recipe["format"] != {"container": "WAV", "subtype": "FLOAT"}:
        raise ValueError("Expected WAV FLOAT")
    if not isinstance(recipe["operations"], list):
        raise ValueError("Expected operations array")
    settings = recipe["validation"]
    if not isinstance(settings, dict) or set(settings) - {"max_peak", "frames", "channels", "sample_rate_hz"}:
        raise ValueError("Invalid validation fields")
    for key, v in settings.items():
        if key == "max_peak":
            if type(v) not in (float, int) or not 0 < v <= 1:
                raise ValueError("Invalid max_peak")
        elif type(v) is not int or v < 1:
            raise ValueError(f"Invalid {key}")
    if isinstance(recipe["input"], dict):
        from .asset_store import resolve
        src, origin = resolve(recipe["input"])
        if asset_log is not None:
            asset_log["asset"] = origin
    else:
        src = local(root, recipe["input"])
    if embedded:
        target = local(root, recipe["output"])
        if target.suffix.lower() != ".wav" or target == src:
            raise ValueError("Invalid embedded output")
        return src, target
    return src, output_path(root, recipe["output"])


def output_path(root, name):
    dest = local(root, name)
    if (dest.suffix.lower() != ".wav" or dest.exists() or dest.parent.exists()
            or dest.name.lower() != Path(name).name.lower()):
        raise ValueError("Output must be a WAV inside a new directory")
    if not dest.parent.parent.is_dir():
        raise ValueError("Missing output parent directory")
    return dest


def check_result(settings, actual, peak):
    for key, value in settings.items():
        passed = peak <= value if key == "max_peak" else actual[key] == value
        if not passed:
            raise ValueError(f"Output validation failed: {key}")


def versions():
    packages = {k: version(k) for k in ("numpy", "scipy", "soundfile", "pedalboard",
                                        "imageio-ffmpeg", "matplotlib")}
    ffmpeg = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), "-version"])
    modules = ("audio_io", "audio_processing", "audio_recipe", "audio_analysis", "audio_plots")
    code = {name: digest(Path(__file__).with_name(name + ".py")) for name in modules}
    return dict(python=platform.python_version(), platform=platform.platform(), code_sha256=code,
                libsndfile=sf.__libsndfile_version__, ffmpeg=ffmpeg.splitlines()[0].decode(),
                **packages)


def run(filename, dry=False, plots=False, log=None):
    if log is None:
        log = {}
    log.update(history=[], warnings=[], errors=[], dry_run=dry, plots=plots and not dry)
    path = Path(filename).resolve(strict=True)
    recipe = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                        parse_constant=reject_constant)
    log["recipe"] = recipe
    src, dest = validate(path.parent, recipe, asset_log=log)
    if not src.is_file():
        raise ValueError("Expected input file")
    log.update(versions=versions(), input_sha256=digest(src))
    if "asset" in log:
        if log["input_sha256"] != log["asset"]["sha256"]:
            raise ValueError("Asset changed during processing")
        if log["asset"]["license_status"] != "confirmed":
            log["warnings"].append("Review asset license: " + log["asset"]["license_status"])

    def resolve_ir(name, record):
        impulse = local(path.parent, name)
        if not impulse.is_file():
            raise ValueError("Expected an IR file")
        record["ir_sha256"] = digest(impulse)
        return impulse

    x, sr, source = read_audio(src, memory_only=dry)
    log["source"] = source
    y, rate = process(x, sr, recipe["operations"], log["history"], resolve_ir)
    peak = float(np.max(np.abs(y)))
    actual = dict(frames=len(y), channels=y.shape[1], sample_rate_hz=rate)
    log["validation"] = dict(**actual, peak=peak, nonfinite_samples=0,
                             over_fs_samples=int(np.count_nonzero(abs(y) > 1)))
    check_result(recipe["validation"], actual, peak)
    if any(step["peak"] > 1 for step in log["history"][:-1]):
        log["warnings"].append("Intermediate float exceeded full scale")
    if peak > 1:
        log["warnings"].append("FLOAT preserves overs; playback or integer conversion may clip")
    if dry:
        return log

    with TemporaryDirectory(dir=dest.parent.parent) as staging:
        folder = Path(staging)
        wav = folder / dest.name
        write_wav(wav, y, rate)
        before, view = analyze(src)
        if plots:
            from .audio_plots import render
            (folder / "before").mkdir()
            render(folder / "before", before, view)
        del view
        after, view = analyze(wav)
        after["source"]["path"] = str(dest)
        if (rate != after["source"]["sample_rate_hz"] or not np.array_equal(y, view[0])
                or after["source"]["subtype"] != "FLOAT"):
            raise ValueError("WAV round trip mismatch")
        if plots:
            (folder / "after").mkdir()
            render(folder / "after", after, view)
        if digest(src) != log["input_sha256"]:
            raise ValueError("Source changed during processing")
        for step in log["history"]:
            if "ir_sha256" in step and digest(Path(step["ir_source"]["path"])) != step["ir_sha256"]:
                raise ValueError("Impulse response changed during processing")
        delta = {}
        for key in ("duration_s", "sample_peak_dbfs", "rms_dbfs", "integrated_lufs",
                    "true_peak_dbtp", "crest_db", "centroid_hz"):
            a, b = before["metrics"][key], after["metrics"][key]
            delta[key] = None if a is None or b is None else b - a
        log["validation"]["wav_round_trip"] = True
        log.update(before=before, after=after, delta=delta, output_sha256=digest(wav),
                   output=str(dest))
        publish(folder, dest, log)
    return log


def publish(folder, dest, log):
    with (folder / "provenance.json").open("x", encoding="utf8") as stream:
        json.dump(log, stream, allow_nan=False, indent=2)
    if dest.parent.exists():
        raise FileExistsError(dest.parent)
    folder.rename(dest.parent)
