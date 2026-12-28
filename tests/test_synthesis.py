import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from scripts.sound_synthesis import GENERATORS, curve, envelope, phase
from scripts.synthesis_recipe import run, synthesize

RATE = 16000
EXAMPLES = sorted(Path("examples/synthesis").glob("*.json"))
CLI = [sys.executable, "scripts/synthesize.py"]


def recipe(name="sine", **params):
    return dict(schema_version="synthesis-1.0", duration_s=1, sample_rate_hz=RATE,
                channels=1, seed=190, combine="sum", layers=[dict(generator=name, params=params)],
                operations=[], format=dict(container="WAV", subtype="FLOAT"),
                output="new/result.wav", validation={})


def audio(data):
    return synthesize(data, {})[0][:, 0]


@pytest.mark.parametrize("name", GENERATORS)
def test_generators(name):
    x = audio(recipe(name))
    assert len(x) == RATE and np.all(np.isfinite(x)) and np.any(x)


def test_oscillator():
    x = audio(recipe(amplitude=.25, frequency_hz=500, phase_rad=np.pi / 2))
    assert x[0] == pytest.approx(.25)
    assert np.argmax(abs(np.fft.rfft(x))) == 500
    assert np.sqrt(np.mean(x ** 2)) == pytest.approx(.25 / np.sqrt(2))


def test_automation():
    t = np.arange(5) / 4
    for kind, expected in [("linear", 2), ("exponential", 2 ** .5),
                           ("smooth", 1.625), ("step", 1)]:
        y = curve({"points":[[0,1],[1,5 if kind != "exponential" else 4]],
                   "interpolation":kind}, t, 1, 0, 5)
        assert y[1] == pytest.approx(expected)
    e = envelope({"adsr":dict(attack_s=.25, decay_s=.25, sustain=.4, release_s=.25)}, t, 1)
    np.testing.assert_allclose(e, [0,1,.4,.4,0])
    y = envelope({"points":[[0,0],[.25,1,"step"],[.75,.2],[1,0]]}, t, 1)
    np.testing.assert_allclose(y, [0,1,1,.2,0])


def test_integrated_phase():
    t = np.arange(RATE) / RATE
    x = audio(recipe(frequency_hz={"points":[[0,100],[1,400]]}))
    expected = 2 * np.pi * (100 * t + 150 * t * (t - 1 / RATE))
    np.testing.assert_allclose(x, np.sin(expected), atol=1e-6)
    np.testing.assert_allclose(phase(np.array([10,10,50,50]), 100, 0, 4) / (2*np.pi), [0,.1,.2,.7])


@pytest.mark.parametrize("name,slope", [("white_noise",0),("pink_noise",-1),("brown_noise",-2)])
def test_noise(name, slope):
    data = recipe(name)
    x = audio(data)
    np.testing.assert_array_equal(x, audio(data))
    assert not np.array_equal(x, audio(data | {"seed":191}))
    assert abs(x.mean()) < .05 and np.std(x) == pytest.approx(1, abs=.001)
    bins = np.arange(20,4000)
    power = abs(np.fft.rfft(x)[bins]) ** 2
    assert np.polyfit(np.log(bins), np.log(power), 1)[0] == pytest.approx(slope, abs=.09)


@pytest.mark.parametrize("mode", ["am","fm","pm","ring"])
def test_sidebands(mode):
    data = recipe(frequency_hz=1000)
    data["layers"][0]["modulation"] = dict(mode=mode, depth=20 if mode=="fm" else .5, rate_hz=100)
    spectrum = abs(np.fft.rfft(audio(data))) * 2 / RATE
    expected = dict(am=.25, fm=.09950, pm=.24227, ring=.25)
    np.testing.assert_allclose(spectrum[[900,1100]], expected[mode], atol=.001)


def test_alias():
    limited = abs(np.fft.rfft(audio(recipe("square", frequency_hz=3000)))) / RATE
    naive = abs(np.fft.rfft(audio(recipe("square", frequency_hz=3000, quality="naive")))) / RATE
    assert limited[7000] < 1e-6 and naive[7000] > .1
    assert limited[3000] == pytest.approx(2 / np.pi)
    # AM can fold a sideband even if both input frequencies are legal.
    data = recipe(frequency_hz=7000)
    data["layers"][0]["modulation"] = dict(mode="am",rate_hz=2500,depth=1)
    assert abs(np.fft.rfft(audio(data))[6500]) / RATE == pytest.approx(.25)


@pytest.mark.parametrize("changes", [
    {"seed":True},{"channels":3},{"duration_s":3600},{"duration_s":30,"sample_rate_hz":192000},
    {"layers":[]},{"layers":[{"generator":"eval"}]},
    {"layers":[{"generator":"pulse","params":{"width":0}}]},
    {"layers":[{"generator":"sine","params":{"frequency_hz":8000}}]},
    {"layers":[{"generator":"sine","params":{"amplitude":float("nan")}}]},
    {"layers":[{"generator":"sine","params":{"amplitude":{"points":[[0,0],[0,1]]}}}]},
    {"layers":[{"generator":"sine","modulation":{"mode":"fm","depth":500}}]},
    {"operations":[{"op":"pad","params":{"before_s":60}}]},
    {"operations":[{"op":"convolution","params":{"ir":"fake.wav"}}]},
    {"operations":[{"op":"exec"}]}])
def test_invalid(changes):
    with pytest.raises(ValueError):
        audio(recipe() | changes)


def test_gain_curve_and_processing():
    data = recipe(phase_rad=np.pi / 2)
    data["operations"] = [dict(op="gain",params={"db":{"points":[[0,0],[.5,-6]]}}),
                          dict(op="stereo"),dict(op="resample",params={"sample_rate_hz":32000})]
    y, sr = synthesize(data, {})
    assert sr == 32000 and y.shape == (32000,2)
    assert y[16000,0] == pytest.approx(10 ** (-6/20), abs=.002)


def test_cli(tmp_path):
    path = tmp_path / "recipe.json"
    data = recipe("pink_noise", amplitude=.1)
    path.write_text(json.dumps(data))
    original = path.read_bytes()
    cmd = CLI + ["--recipe",str(path)]
    dry = json.loads(subprocess.check_output(cmd + ["--dry-run"]))
    assert dry["dry_run"] and list(tmp_path.iterdir()) == [path]
    log = json.loads(subprocess.check_output(cmd))
    dest = Path(log["output"])
    saved = json.loads((dest.parent / "provenance.json").read_bytes())
    assert saved["recipe"] == data and saved["seed"] == 190
    assert saved["analysis"]["metrics"]["rms"] == pytest.approx(.1)
    assert saved["output_sha256"] == hashlib.sha256(dest.read_bytes()).hexdigest()
    assert saved["layers"][0]["params"]["amplitude"] == .1
    assert saved["versions"]["numpy"] and saved["validation"]["wav_round_trip"]
    with pytest.raises(ValueError):
        run(path)
    assert path.read_bytes() == original
    assert json.loads(subprocess.check_output(CLI + ["--list-generators"])) == list(GENERATORS)
    assert "frequency_hz" in json.loads(subprocess.check_output(CLI + ["--describe-generator","sine"]))["params"]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p:p.stem)
def test_example(path, tmp_path):
    recipe_path = tmp_path / path.name
    recipe_path.write_bytes(path.read_bytes())
    result = run(recipe_path)
    assert result["validation"]["peak"] <= .64
    assert result["validation"]["over_fs_samples"] == 0
    assert result["analysis"]["metrics"]["rms"] > 0


def test_paths_and_peak(tmp_path):
    path = tmp_path / "recipe.json"
    for change in [{"output":"../else/test.wav"}, {"validation":{"max_peak":.5}},
                   {"validation":{"frames":99}}, {"output":"recipe.json"}]:
        path.write_text(json.dumps(recipe() | change))
        with pytest.raises(ValueError):
            run(path)
        assert list(tmp_path.iterdir()) == [path]


def test_unison_and_addition():
    unison = audio(recipe(voices=3, detune_cents=12))
    partials = recipe()
    partials["layers"] = [dict(generator="sine", params={"frequency_hz":440 * 2 ** (c / 1200)})
                          for c in (-12, 0, 12)]
    np.testing.assert_allclose(unison, audio(partials) / 3, atol=2e-7)


def test_modulation_curves():
    data = recipe(frequency_hz=500)
    data["layers"][0]["modulation"] = dict(mode="am", rate_hz={"points":[[0,10],[1,20]]},
                                           depth={"points":[[0,0],[1,1]]})
    t = np.arange(RATE) / RATE
    expected = np.sin(2*np.pi*500*t) * (1+t*np.sin(2*np.pi*(10*t+5*t*(t-1/RATE))))
    np.testing.assert_allclose(audio(data), expected, atol=1e-6)


def test_pulses_and_width():
    x = audio(recipe("pulse_train", frequency_hz=100))
    np.testing.assert_array_equal(np.flatnonzero(x), np.arange(0,RATE,160))
    x = audio(recipe("pulse", frequency_hz=500, width={"points":[[0,.25],[1,.75]]}))
    assert x[:1600].mean() == pytest.approx(-.45, abs=.01)
    assert x[-1600:].mean() == pytest.approx(.45, abs=.01)


def test_noise_bundle_repeat(tmp_path):
    path = tmp_path / "test.json"
    data = recipe("brown_noise", amplitude=.1)
    path.write_text(json.dumps(data))
    original = run(path)
    data["output"] = "repeat/result.wav"
    path.write_text(json.dumps(data))
    assert run(path)["output_sha256"] == original["output_sha256"]
