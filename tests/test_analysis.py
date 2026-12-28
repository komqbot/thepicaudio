import json
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from scripts.audio_analysis import analyze
from scripts.audio_io import read_audio, write_wav, ffmpeg

rate = 48000
time = np.arange(rate) / rate
tone = .5 * np.sin(2 * np.pi * 1500 * time)


def measure(tmp_path, data):
    path = tmp_path / "signal.wav"
    write_wav(path, data, rate)
    report, _ = analyze(path)
    json.dumps(report, allow_nan=False)
    return report["metrics"]


def test_tone(tmp_path):
    m = measure(tmp_path, tone)
    assert m["sample_peak"] == pytest.approx(.5)
    assert m["rms"] == pytest.approx(.5 / np.sqrt(2))
    assert m["crest_db"] == pytest.approx(3.0103)
    assert m["dominant_hz"][0] == 1500
    assert m["true_peak_dbtp"] == pytest.approx(-6, abs=.2)
    assert -12 < m["integrated_lufs"] < -5


def test_mix(tmp_path):
    m = measure(tmp_path, tone + .25 * np.sin(2 * np.pi * 375 * time))
    assert m["dominant_hz"][:2] == [1500, 375]
    assert sum(m["band_energy_fraction"].values()) == pytest.approx(1)


def test_transient(tmp_path):
    path = tmp_path / "attack.wav"
    write_wav(path, np.r_[np.zeros(rate // 2), tone], rate)
    report, _ = analyze(path)
    assert report["events"]["onsets_s"][0] == pytest.approx(.5, abs=.045)
    assert report["events"]["silence_s"] == [[0, .5]]
    with pytest.raises(FileExistsError):
        write_wav(path, tone, rate)


def test_single_frame(tmp_path):
    m = measure(tmp_path, np.zeros((1, 4)))
    assert m["stereo_correlation"] is None
    assert m["true_peak_dbtp"] is None


def test_clipped(tmp_path):
    signal = np.clip(3 * tone, -1, 1)
    assert measure(tmp_path, signal)["clipping_samples"] == [int((abs(signal) == 1).sum())]


@pytest.mark.parametrize("sign", [1, -1])
def test_phase(tmp_path, sign):
    assert measure(tmp_path, np.column_stack([tone, sign * tone]))["stereo_correlation"] == pytest.approx(sign)


def test_edge(tmp_path):
    m = measure(tmp_path, np.array([-1., 1., .75]))
    assert m["loop_jump"] == [-1.75]
    assert m["clipping_samples"] == [2]
    assert m["dc_offset"] == [.25]
    assert m["integrated_lufs"] is None


def test_cli(tmp_path):
    path = tmp_path / "silent.wav"
    write_wav(path, np.zeros(rate), rate)
    original = path.read_bytes()
    bad = tmp_path / "broken.wav"
    bad.write_bytes(b"broken")
    cmd = [sys.executable, "scripts/analyze.py", str(path)]
    run = subprocess.run(cmd + [str(bad), "--json-only"], capture_output=True)
    assert run.returncode == 1
    report = json.loads(run.stdout)
    assert report["events"]["silence_s"] == [[0, 1]]
    assert report["metrics"]["rms_dbfs"] is None
    assert report["metrics"]["integrated_lufs"] is None
    subprocess.run(cmd + ["--plots", "--output", str(tmp_path)], check=True)
    assert len(list(tmp_path.glob("*/*.png"))) == 6
    assert path.read_bytes() == original


@pytest.mark.parametrize("ext", ["wav", "flac", "ogg", "mp3", "m4a"])
def test_read(tmp_path, ext):
    path = tmp_path / ("test." + ext)
    ffmpeg("-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0",
           str(path), data=tone.astype("f").tobytes())
    x, sr, meta = read_audio(path)
    assert sr == rate and x.shape[1] == 1 and len(x) >= rate * .95
