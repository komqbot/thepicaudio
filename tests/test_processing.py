import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from scripts.audio_io import ffmpeg, read_audio, write_wav
from scripts.audio_processing import OPERATIONS, process
from scripts.audio_recipe import run

SR = 48000
t = np.arange(SR) / SR
tone = (.25 * np.sin(2 * np.pi * 440 * t)).astype("f")[:, None]


def apply(op, x=tone, **params):
    return process(x, SR, [dict(op=op, params=params)], [])[0]


def test_levels():
    assert apply("gain", db=6).max() == pytest.approx(.25 * 10 ** .3)
    assert apply("peak_normalize").max() == pytest.approx(10 ** -.05)
    assert np.sqrt(np.mean(apply("rms_normalize") ** 2)) == pytest.approx(10 ** -.9)
    ones = np.ones_like(tone)
    assert apply("fade_in", ones)[[0, 2399], 0].tolist() == [0, 1]
    assert apply("fade_out", ones)[[-2400, -1], 0].tolist() == [1, 0]


def test_time():
    shifted = apply("pitch_shift", semitones=12)
    assert np.argmax(abs(np.fft.rfft(shifted[:, 0]))) * SR / len(shifted) == pytest.approx(880, abs=3)
    assert len(apply("time_stretch", factor=2)) == SR // 2
    y, sr = process(tone, SR, [{"op":"resample", "params":{"sample_rate_hz":22050}}], [])
    assert sr == len(y) == 22050


def test_filters_and_channels():
    high = np.sin(2 * np.pi * 10000 * t)[:, None].astype("f")
    assert np.std(apply("low_pass", high)) < .02
    assert np.std(apply("low_pass")) > .15
    assert np.std(apply("high_pass")) < .05
    stereo = apply("stereo")
    np.testing.assert_array_equal(apply("mono", stereo), tone)
    assert not apply("pan", position=-1)[:, 1].any()
    np.testing.assert_array_equal(apply("channel_map", stereo, indices=[1]), tone)


@pytest.mark.parametrize("name", sorted(set(OPERATIONS) - {"channel_map", "convolution"}))
def test_defaults(name):
    y = apply(name, np.hstack([tone, -tone]))
    assert len(y) and np.isfinite(y).all()


@pytest.fixture
def recipe(tmp_path):
    path = tmp_path / "recipe.json"
    write_wav(tmp_path / "input.wav", tone, SR)
    path.write_bytes(Path("examples/normalize.json").read_bytes())
    return path


def test_run(recipe):
    src = recipe.parent / "input.wav"
    original = src.read_bytes()
    cmd = [sys.executable, "scripts/process.py", "--recipe", str(recipe)]
    dry = subprocess.run(cmd + ["--dry-run"], capture_output=True, check=True)
    assert json.loads(dry.stdout)["dry_run"]
    assert not (recipe.parent / "review-01").exists()
    run(recipe)
    folder = recipe.parent / "review-01"
    log = json.loads((folder / "provenance.json").read_bytes())
    assert log["input_sha256"] == hashlib.sha256(original).hexdigest()
    assert log["output_sha256"] == hashlib.sha256((folder / "processed.wav").read_bytes()).hexdigest()
    assert log["before"]["metrics"]["sample_peak"] == .25
    assert log["after"]["metrics"]["sample_peak_dbfs"] == pytest.approx(-3)
    assert log["history"][1]["op"] == "fade_in"
    with pytest.raises(ValueError):
        run(recipe)
    assert src.read_bytes() == original


def test_order_and_ir(recipe):
    data = json.loads(recipe.read_bytes())
    write_wav(recipe.parent / "ir.wav", np.array([1., 0., 0.]), SR)
    data["operations"] = [{"op":"gain", "params":{"db":20}}, {"op":"peak_normalize"},
                          {"op":"convolution", "params":{"ir":"ir.wav"}}]
    data["validation"] = {"frames":SR + 2}
    recipe.write_text(json.dumps(data))
    log = run(recipe)
    assert log["history"][0]["peak"] > 1
    assert log["validation"]["over_fs_samples"] == 0
    result, _, _ = read_audio(log["output"])
    np.testing.assert_allclose(result[:-2], tone * 4 * 10 ** -.05, atol=1e-6)


@pytest.mark.parametrize("change", [
    {"output":"input.wav"}, {"input":"../secret.wav"}, {"seed":1},
    {"operations":[{"op":"exec"}]}, {"operations":[{"op":"gain","params":{"db":True}}]},
    {"operations":[{"op":"low_pass","params":{"cutoff_hz":24000}}]},
    {"operations":[{"op":"gain","params":{"script":"test"}}]},
    {"validation":{"channels":2}}, {"format":{"container":"MP3"}}])
def test_invalid(recipe, change):
    recipe.write_text(json.dumps(json.loads(recipe.read_bytes()) | change))
    with pytest.raises(ValueError):
        run(recipe)
    assert not (recipe.parent / "review-01").exists()


def test_cli_plots_and_float_overs(recipe):
    data = json.loads(recipe.read_bytes())
    data["operations"] = [{"op":"gain", "params":{"db":20}}]
    data["validation"] = {"channels":1, "frames":SR, "sample_rate_hz":SR}
    recipe.write_text(json.dumps(data))
    cmd = [sys.executable, "scripts/process.py", "--recipe", str(recipe), "--plots"]
    result = subprocess.run(cmd, capture_output=True, check=True)
    log = json.loads(result.stdout)
    assert log["validation"]["over_fs_samples"] > 0
    assert log["after"]["metrics"]["sample_peak"] == pytest.approx(2.5)
    assert len(list(recipe.parent.glob("review-01/*/*.png"))) == 12
    assert log["delta"]["rms_dbfs"] == pytest.approx(20)


def test_queries():
    cmd = [sys.executable, "scripts/process.py"]
    assert json.loads(subprocess.check_output(cmd + ["--list-operations"])) == sorted(OPERATIONS)
    result = json.loads(subprocess.check_output(cmd + ["--describe-operation", "pitch_shift"]))
    assert result["params"]["semitones"]["minimum"] == -24


def test_memory_decode(recipe):
    path = recipe.parent / "test.m4a"
    ffmpeg("-i", str(recipe.parent / "input.wav"), str(path))
    x, rate, meta = read_audio(path, memory_only=True)
    assert rate == SR and len(x) >= SR * .95
    assert meta["decoder"] == "ffmpeg"


def test_failed_publish(recipe, monkeypatch):
    def fail(*args):
        raise ValueError("Analysis failed")
    monkeypatch.setattr("scripts.audio_recipe.analyze", fail)
    with pytest.raises(ValueError, match="Analysis failed"):
        run(recipe)
    assert sorted(p.name for p in recipe.parent.iterdir()) == ["input.wav", "recipe.json"]


def test_resampled_stereo_convolution(recipe):
    ir = recipe.parent / "response.wav"
    write_wav(ir, np.array([1., 0., 0., 0.]), SR // 2)
    data = json.loads(recipe.read_bytes())
    data["operations"] = [{"op": "stereo"}, {"op": "convolution", "params": {"ir": ir.name}}]
    data["validation"] = {"frames": SR + 7, "channels": 2}
    recipe.write_text(json.dumps(data))
    log = run(recipe, dry=True)
    assert log["history"][-1]["ir_sha256"] == hashlib.sha256(ir.read_bytes()).hexdigest()


def test_transform_then_edit(recipe):
    data = json.loads(recipe.read_bytes())
    data["operations"] = [
        {"op": "resample", "params": {"sample_rate_hz": 24000}},
        {"op": "trim", "params": {"end_s": .5}},
        {"op": "pad", "params": {"before_s": .1}},
        {"op": "stereo"},
    ]
    data["validation"] = {"frames": 14400, "sample_rate_hz": 24000, "channels": 2}
    recipe.write_text(json.dumps(data))
    log = run(recipe)
    assert log["validation"]["wav_round_trip"]
    assert log["after"]["source"]["frames"] == 14400


def test_repeat(recipe):
    first = run(recipe)
    data = json.loads(recipe.read_bytes())
    data["output"] = "repeat/processed.wav"
    recipe.write_text(json.dumps(data))
    second = run(recipe)
    assert first["output_sha256"] == second["output_sha256"]


def test_duplicate_key(recipe):
    recipe.write_text('{"input":"file.wav","input":"another.wav"}')
    with pytest.raises(ValueError, match="Duplicate"):
        run(recipe, dry=True)


def test_tail_and_trim():
    assert len(apply("delay", tail_s=.2)) == SR + 9600
    assert len(apply("trim", start_s=.2, end_s=.3)) == 4800
    np.testing.assert_array_equal(apply("reverse"), tone[::-1])
    assert np.allclose(apply("remove_dc_offset", tone + .5).mean(), 0, atol=1e-7)
    with pytest.raises(ValueError):
        apply("gain", np.full_like(tone, np.nan))
