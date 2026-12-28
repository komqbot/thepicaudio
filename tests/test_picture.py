import json
import shutil
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from PIL import Image

from scripts.video import generate, parser
from scripts.picture_media import execute
from scripts.mix import run


def cli(*args):
    return generate(parser().parse_args(list(map(str,args))))


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    root = tmp_path_factory.mktemp("scene")
    movie = root/"flash.mp4"
    execute("-f","lavfi","-i","color=black:s=192x108:r=24:d=2",
            "-f","lavfi","-i","sine=frequency=310:duration=2",
            "-vf","drawbox=color=white:t=fill:enable='gte(n,12)'",
            "-c:v","libx264","-c:a","aac",movie)
    x = np.zeros(96000)
    x[24000] = .6
    sf.write(root/"hit.wav",x,48000,subtype="FLOAT")
    return movie


@pytest.mark.parametrize("suffix,codec",[("mov","libx264"),("webm","libvpx-vp9")])
def test_container_and_variable_pts(scene,tmp_path,suffix,codec):
    movie = tmp_path/("vfr."+suffix)
    execute("-i",scene,"-an","-vf","select='not(eq(n,11))'",
            "-fps_mode","vfr","-c:v",codec,movie)
    data = cli("inspect","--input",movie,"--timeline")
    assert data["source"]["variable_intervals"]
    assert data["frame_times_s"][11]==pytest.approx(.5,abs=.001)
    result = cli("mux","--video",movie,"--audio",scene.parent/"hit.wav",
                 "--fit","--output",tmp_path/"render")
    assert result["variants"][0]["check"]["frames"]==47


def test_display_clock(scene,tmp_path):
    data = cli("inspect","--input",scene,"--timeline")
    assert data["source"]["frames"] == 48 and data["source"]["audio"]
    assert data["frame_times_s"][12] == .5
    assert any(c["frame"]==12 for c in cli("detect","--input",scene)["candidates"])
    target = tmp_path/"sheet"
    rows = cli("contact-sheet","--input",scene,"--times",.499,.5,"--output",target)["selection"]
    assert [r["index"] for r in rows] == [11,12]
    assert [Image.open(target/r["file"]).getpixel((0,0))[0] for r in rows] == [0,255]
    assert (target/"contact.png").is_file()
    assert len(cli("frames","--input",scene,"--start",.5,"--end",.625,
                   "--output",tmp_path/"frames")["selection"]) == 3


@pytest.mark.parametrize("ext",["png","jpg","webp"])
def test_image(tmp_path,ext):
    path = tmp_path/("frame."+ext)
    Image.new("RGB",(120,80)).save(path)
    assert cli("inspect","--input",path)["source"]["width"] == 120
    assert cli("inspect","--input",tmp_path,"--fps",10)["source"]["duration_s"] == .1


def test_sync_and_report(scene,tmp_path):
    before = scene.read_bytes()
    wav = scene.parent/"hit.wav"
    target = tmp_path/"ab"
    alternate = tmp_path/"soft.wav"
    sf.write(alternate,sf.read(wav)[0]*.5,48000)
    result = cli("compare","--video",scene,"--audio",wav,alternate,"--blind","--output",target)
    assert (target/"original.mp4").exists() and (target/"review-key.json").exists()
    html = (target/"index.html").read_text(encoding="utf8")
    assert "hit.wav" not in html and "/*SCENE_DATA*/" not in html
    for variant in result["variants"]:
        check = variant["check"]
        assert check["max_pts_error_s"] <= .001
        assert abs(check["alignment_lag_frames"]) <= 1
        audio = tmp_path/variant["letter"]
        cli("extract-audio","--input",target/variant["file"],"--output",audio)
        x,rate = sf.read(audio/"original.wav")
        assert len(x)==96000 and abs(np.argmax(abs(x[:,0]))-rate//2)<=1
        assert np.max(abs(x[:12000]))<.001
    assert scene.read_bytes()==before
    with pytest.raises(ValueError):
        cli("mux","--video",scene,"--audio",wav,"--output",target)


def test_segment(scene,tmp_path):
    wav = tmp_path/"short.wav"
    sf.write(wav,np.zeros(4800),48000)
    with pytest.raises(ValueError):
        cli("mux","--video",scene,"--audio",wav,"--output",tmp_path/"bad")
    dest = tmp_path/"mix"
    result = cli("mux","--video",scene,"--audio",wav,"--mode","mix","--fit",
                 "--start",.25,"--end",1.25,"--output",dest)
    assert result["warnings"] and result["frames_48k"]==48000
    cli("extract-audio","--input",dest/result["variants"][0]["file"],"--output",tmp_path/"monitor")
    assert np.std(sf.read(tmp_path/"monitor/original.wav")[0])>.01


def test_compile(scene,tmp_path):
    examples = Path(__file__).resolve().parents[1]/"examples"
    shutil.copytree(examples/"design/signals",tmp_path/"signals")
    sheet = tmp_path/"sheet.json"
    spec = json.loads((examples/"picture/dock.cues.json").read_text(encoding="utf8"))
    still = tmp_path/"frame.png"
    Image.new("RGB",(192,108)).save(still)
    args = ["cues","--input",still,"--still-duration",3,"--cue-sheet",sheet,
            "--states",examples/"picture/state.csv","--output",tmp_path/"new.json"]
    sheet.write_text(json.dumps(spec))
    project = cli(*args,"--dry-run")
    assert not (tmp_path/"new.json").exists()
    assert project["tracks"][1]["clips"][0]["start"]==47952
    assert project["metadata"]["cues"][1]["sync_sample"]==48000
    cli(*args)
    run(tmp_path/"new.json",dry=True)
    spec["cues"][1]["sync_s"]=5
    sheet.write_text(json.dumps(spec))
    with pytest.raises(ValueError):
        cli(*args,"--dry-run")
