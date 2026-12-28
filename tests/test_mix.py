import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from scripts.audio_io import write_wav
from scripts.mix import run
from scripts.multitrack import frames, render

RATE = 16000
CLI = [sys.executable, "scripts/mix.py"]


def project(folder, samples=None, rate=RATE, channels=1):
    if samples is None:
        samples = np.full(64, .25)
    path = folder / "input.wav"
    if not path.exists():
        write_wav(path, samples, rate)
    return dict(schema_version="mix-1.0", metadata={"title":"probe"}, seed=8, duration=4096,
                channels=channels, sample_rate_hz=RATE,
                sources={"a":dict(type="audio",path="input.wav",license="test")},
                tracks=[dict(id="one", name="One", clips=[dict(source="a",start=0)])],
                buses=[], master={}, export=dict(output="out/master.wav",
                format={"container":"WAV","subtype":"FLOAT"}), validation={})


def mix(data, folder):
    return render(data, folder, {"warnings":[]})[0]


def save(data, folder):
    path = folder / "test.json"
    path.write_text(json.dumps(data), encoding="utf8")
    return path


def test_position_and_trim(tmp_path):
    p = project(tmp_path, np.arange(10)/16)
    p["tracks"][0]["clips"] = [dict(source="a",start=3,offset=2,duration=6,trim_in=1,
                                    trim_out=2,repeat=2),dict(source="a",start=5,offset=8,duration=5)]
    x = mix(p, tmp_path)["master"][:,0]
    np.testing.assert_array_equal(x[:11]*16, [0,0,0,3,4,13,12,4,5,0,0])
    assert frames({"seconds":.00003125}, RATE) == 1


def test_crop_and_sum(tmp_path):
    p = project(tmp_path)
    p["tracks"][0]["clips"] = [dict(source="a",start=4094)] * 2
    x = mix(p, tmp_path)["master"]
    assert x.sum() == 1 and x[-1,0] == .5


def test_fades(tmp_path):
    p = project(tmp_path)
    p["tracks"][0]["clips"][0].update(duration=7,fade_in=3,fade_out=3)
    np.testing.assert_array_equal(mix(p,tmp_path)["master"][:7,0]*8,[0,1,2,2,2,1,0])


def test_crossfade(tmp_path):
    p = project(tmp_path)
    p["tracks"][0]["clips"] = [dict(source="a",start=0,duration=5),
        dict(source="a",start=2,duration=5,crossfade=3,gain_db=float(20*np.log10(2)))]
    np.testing.assert_allclose(mix(p,tmp_path)["master"][:7,0]*8,[2,2,2,3,4,4,4])
    p["tracks"][0]["clips"][1]["start"] = 1
    with pytest.raises(ValueError):
        mix(p,tmp_path)


def test_gain_pan(tmp_path):
    p = project(tmp_path,channels=2)
    t = p["tracks"][0]
    t["gain_db"] = {"points":[[0,0],[.001,-20]]}
    t["pan"] = {"points":[[0,-1],[.002,1]]}
    y = mix(p,tmp_path)["one"]
    np.testing.assert_allclose(y[[0,16,32]],[[.25,0],[.025/np.sqrt(2)]*2,[0,.025]],atol=1e-7)


def test_solo(tmp_path):
    p = project(tmp_path)
    p["tracks"].append(dict(id="two",name="second",clips=[dict(source="a",start=1)],solo=True))
    y = mix(p,tmp_path)
    assert not y["one"].any() and y["master"][1] == .25
    p["tracks"][1]["mute"] = True
    y = mix(p,tmp_path)
    assert not y["two"].any() and y["master"][0] == .25


def test_source_conversion(tmp_path):
    p = project(tmp_path,np.full((1024,2),[.5,.25]),8000)
    y = mix(p,tmp_path)["master"]
    assert y[500:1500].mean() == pytest.approx(.375,abs=.001)
    assert y.shape == (4096,1) and not y[2048:].any()


def test_routes(tmp_path):
    p = project(tmp_path)
    p["tracks"][0].update(output_bus="A", operations=[dict(op="gain",params={"db":-20})])
    p["buses"] = [dict(id="B",name="return", gain_db={"points":[[0,-20],[.001,0]]}),
                  dict(id="A",name="group", output_bus="B",gain_db=-20)]
    y = mix(p,tmp_path)
    assert y["master"][0] == pytest.approx(.00025)
    assert y["master"][16] == pytest.approx(.0025)


@pytest.mark.parametrize("mode,value", [("pre",.275),("post",.05)])
def test_sends(tmp_path,mode,value):
    p = project(tmp_path)
    p["tracks"][0].update(gain_db=-20,sends=[dict(bus="room",mode=mode,db=0)])
    p["buses"] = [dict(id="room",name="Room")]
    y = mix(p,tmp_path)
    assert y["master"][0,0] == pytest.approx(value)
    p["tracks"][0]["mute"] = True
    assert not mix(p,tmp_path)["room"].any()


def test_ir_tail(tmp_path):
    p = project(tmp_path,np.array([.5]))
    write_wav(tmp_path/"ir.wav",np.array([1.,0.,.5]),RATE)
    p["master"]["operations"] = [{"op":"convolution","params":{"ir":"ir.wav"}}]
    m = mix(p,tmp_path)["master"]
    np.testing.assert_allclose(m[:4,0],[.5,0,.25,0],atol=1e-6)
    assert len(m) == 4096


def test_delay(tmp_path):
    p = project(tmp_path,np.r_[.5,np.zeros(20)])
    p["tracks"][0]["operations"] = [dict(op="delay",params={"delay_seconds":.01,"mix":1})]
    m = mix(p,tmp_path)["master"]
    # Pedalboard delay can land one sample early depending on its rounding.
    assert abs(int(np.argmax(abs(m[:,0]))) - 160) <= 1
    assert np.max(abs(m)) == pytest.approx(.5, abs=.001)


def test_order_and_cache(tmp_path):
    p = project(tmp_path)
    p["sources"]["alias"] = dict(p["sources"]["a"])
    p["tracks"][0].update(clips=[dict(source="alias",start=0),dict(source="a",start=0)],
                            operations=[{"op":"peak_normalize","params":{"target_dbfs":0}},
                                        {"op":"gain","params":{"db":-20}}])
    log = {"warnings":[]}
    y, _, _ = render(p, tmp_path, log)
    assert len(log["dependencies"]) == 1
    assert np.max(y["master"]) == pytest.approx(.1)


def test_cli_and_stems(tmp_path):
    p = project(tmp_path)
    p["tracks"].append(dict(id="two", name="Two",clips=[dict(source="a",start=32)]))
    p["buses"] = [dict(id="group",name="Group")]
    p["tracks"][1]["output_bus"] = "group"
    p["validation"] = {"analyze_stems":True}
    path = save(p,tmp_path)
    original = (tmp_path / "input.wav").read_bytes()
    cmd = CLI + ["--project",str(path),"--stems","--plots"]
    dry = json.loads(subprocess.check_output(cmd + ["--dry-run"]))
    assert dry["dry_run"] and len(list(tmp_path.iterdir())) == 2
    completed = json.loads(subprocess.check_output(cmd))
    folder = tmp_path / "out"
    saved = json.loads((folder/"provenance.json").read_bytes())
    assert saved["project"] == p and saved["validation"]["wav_round_trip"]
    assert saved["analysis"]["metrics"]["sample_peak"] == .5
    assert len(saved["stem_analysis"]) == 3
    assert len(list(folder.glob("plots/*.png"))) == 6
    assert len(saved["hashes"]) == 4
    for name, hashvalue in saved["hashes"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest() == hashvalue
        assert sf.info(folder/name).frames == 4096
    master = sf.read(folder/"master.wav")[0]
    np.testing.assert_array_equal(master,sum(sf.read(f)[0] for f in folder.glob("track-*.wav")))
    assert saved["output_sha256"] == completed["output_sha256"]
    assert saved["dependencies"][0]["sha256"] == hashlib.sha256(original).hexdigest()
    with pytest.raises(ValueError):
        run(path)
    assert (tmp_path/"input.wav").read_bytes() == original
    assert json.loads(subprocess.check_output(CLI + ["--describe-schema"]))["schema_version"] == "mix-1.0"


@pytest.mark.parametrize("case",["cycle","send_cycle","missing","duplicate","bad_length","invalid",
                                "escape","overwrite","too_many","oversize","negative","command","trim",
                                "tail","budget","mute","unknown","max_peak"])
def test_reject(tmp_path,case):
    p = project(tmp_path)
    t = p["tracks"][0]
    p["buses"] = [dict(id="aux",name="Aux")]
    bus = p["buses"][0]
    bad = {
        "cycle":(bus,dict(output_bus="aux")),
        "send_cycle":(bus,dict(sends=[dict(bus="aux",db=0)])),
        "missing":(t,dict(output_bus="bad")),
        "duplicate":(t,dict(id="aux")),
        "bad_length":(p,dict(validation={"frames":5})),
        "invalid":(p,dict(channels=4)),
        "escape":(p["sources"]["a"],dict(path="../file.wav")),
        "overwrite":(p["export"],dict(output="input.wav")),
        "too_many":(t,dict(clips=t["clips"]*129)),
        "oversize":(p,dict(duration=RATE*61)),
        "negative":(t["clips"][0],dict(start=-1)),
        "command":(t,dict(operations=[{"op":"exec"}])),
        "trim":(t,dict(operations=[{"op":"trim"}])),
        "tail":(t,dict(operations=[{"op":"delay","params":{"tail_s":1}}])),
        "budget":(t["clips"][0],dict(duration=2000000,repeat=256)),
        "mute":(t,dict(mute="false")),
        "unknown":(t["clips"][0],dict(source="missing")),
        "max_peak":(p,dict(validation={"max_peak":.1}))}
    target, change = bad[case]
    target.update(change)
    path = save(p,tmp_path)
    with pytest.raises((ValueError,KeyError)):
        run(path,dry=True)
    assert not (tmp_path/"out").exists()


def test_cycle(tmp_path):
    p = project(tmp_path)
    recipe = json.loads(Path("examples/normalize.json").read_bytes())
    recipe["input"] = "loop.json"
    p["sources"]["a"] = dict(type="processing",path="loop.json")
    save(recipe,tmp_path).rename(tmp_path/"loop.json")
    with pytest.raises(ValueError,match="cycle"):
        run(save(p,tmp_path),dry=True)


@pytest.mark.parametrize("example",sorted(Path("examples").glob("*.mix.json")),ids=lambda p:p.stem)
def test_example(example,tmp_path):
    log = run(example,dry=True)
    assert log["validation"]["peak"] <= .57
    assert log["validation"]["over_fs_samples"] == 0


def test_recursive_source_repeat(tmp_path):
    import shutil
    for name in ("mechanical-impact.mix.json","metal.json","synthesis/impact.json"):
        src = Path("examples") / name
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copy(src,tmp_path/name)
    path = tmp_path / "mechanical-impact.mix.json"
    a = run(path)
    p = json.loads(path.read_bytes())
    p["export"]["output"] = "again/mix.wav"
    b = run(save(p,tmp_path))
    assert a["output_sha256"] == b["output_sha256"]
    assert len(a["dependencies"]) == 2
    assert not (tmp_path/"virtual").exists()


def test_project_seed_and_external_layer(tmp_path):
    import shutil
    src = Path("examples/synthesis/impact.json")
    shutil.copy(src,tmp_path/"noise.json")
    p = project(tmp_path)
    p["sources"]["noise"] = {"type":"synthesis","path":"noise.json"}
    p["tracks"][0]["clips"].append({"source":"noise","start":32})
    p["seed_policy"] = "project"
    one = run(save(p,tmp_path),dry=True)
    p["seed"] += 1
    two = run(save(p,tmp_path),dry=True)
    assert one["analysis"]["metrics"]["rms"] != two["analysis"]["metrics"]["rms"]
    assert len(one["dependencies"]) == 2
    assert one["dependencies"][1]["seed"] == p["seed"] - 1


def test_pitch_and_speed(tmp_path):
    t = np.arange(RATE) / RATE
    p = project(tmp_path,.2*np.sin(2*np.pi*400*t))
    p["duration"] = RATE
    clip = p["tracks"][0]["clips"][0]
    clip.update(pitch_semitones=12,stretch=2)
    log = run(save(p,tmp_path),dry=True)
    assert abs(log["routes"]["one"]["clips"][0]["frames"] - RATE // 2) < 10
    x = mix(p,tmp_path)["master"][:,0]
    assert np.argmax(abs(np.fft.rfft(x))) == pytest.approx(800,abs=3)


def test_source_stereo_downmix_and_solo_silence(tmp_path):
    p = project(tmp_path,np.array([[.5,-.5],[.25,.5],[.5,0.]]))
    np.testing.assert_array_equal(mix(p,tmp_path)["master"][:3,0],[0,.375,.25])
    p["tracks"][0]["mute"] = True
    report = run(save(p,tmp_path),dry=True)
    assert report["validation"]["peak"] == 0


def test_pan_bounds(tmp_path):
    p = project(tmp_path,channels=2)
    p["tracks"][0]["pan"] = 1
    assert not mix(p,tmp_path)["master"][:,0].any()
    p["tracks"][0]["pan"] = 1.01
    with pytest.raises(ValueError):
        mix(p,tmp_path)


def test_effect_limits(tmp_path):
    p = project(tmp_path)
    p["master"]["operations"] = [{"op":"gain"}] * 129
    with pytest.raises(ValueError,match="operations"):
        run(save(p,tmp_path), dry=True)
    p["master"]["operations"] = []
    p["tracks"][0]["clips"][0]["operations"] = [
        {"op":"resample","params":{"sample_rate_hz":48000}}]
    with pytest.raises(ValueError):
        run(save(p,tmp_path), dry=True)


def test_preserve_overs(tmp_path):
    p = project(tmp_path)
    p["tracks"][0]["gain_db"] = 20
    p["master"]["gain_db"] = -20
    log = run(save(p,tmp_path))
    assert log["levels"]["one"]["peak"] == pytest.approx(2.5)
    assert log["analysis"]["metrics"]["sample_peak"] == pytest.approx(.25)
    assert log["validation"]["over_fs_samples"] == 0
    assert log["warnings"]


def test_timestamp_independent_float_wav(tmp_path):
    import time
    audio = np.array([[.125,-.25],[.125,0]],dtype="float32")
    write_wav(tmp_path / "first.wav",audio,RATE)
    time.sleep(1.1)
    write_wav(tmp_path / "second.wav",audio,RATE)
    assert (tmp_path/"first.wav").read_bytes() == (tmp_path/"second.wav").read_bytes()
    np.testing.assert_array_equal(sf.read(tmp_path/"first.wav")[0],audio)
