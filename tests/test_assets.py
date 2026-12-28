"""Self-contained fixtures. Only synthetic measurements and temporary catalog data."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from scripts import asset_features as af
from scripts import asset_store as store
from scripts.asset_index import index
from scripts.asset_search import inspect, search, stats
from scripts.audio_io import write_wav
from scripts.audio_recipe import run as process
from scripts.mix import run as mix

RATE = 16000
CLI = [sys.executable,"scripts/assets.py"]


def samples(hz=400, seconds=.5):
    t = np.arange(round(RATE*seconds))/RATE
    return .25 * np.sin(2*np.pi*hz*t)


@pytest.fixture
def catalog(tmp_path,monkeypatch):
    root = tmp_path / "FX 자료"
    root.mkdir()
    path = tmp_path / "local.sqlite3"
    monkeypatch.setenv("THEPICAUDIO_ASSET_DB",str(path))
    db = store.open_db(path)
    store.register(db,"pack","Industrial Library",root,"Local Studio","Test Pack")
    yield db, root
    db.close()


def one(db):
    return search(db)["results"][0]


def test_registration_and_removal(catalog):
    db,root = catalog
    path = root / "motor.wav"
    write_wav(path,samples(),RATE)
    original = path.read_bytes()
    stat = path.stat()
    index(db,"pack",profile="light")
    assert one(db)["license_status"] == "unknown"
    assert Path(one(db)["path"]) == path
    assert stats(db)["unique_ready"] == 1
    store.remove(db,"pack")
    assert search(db,"motor")["count"] == 0
    assert db.execute("SELECT count(*) FROM content").fetchone()[0] == 0
    assert path.read_bytes() == original and path.stat().st_mtime_ns == stat.st_mtime_ns


def test_relink(catalog):
    db,root = catalog
    write_wav(root/"a.wav",samples(),RATE)
    index(db,"pack",profile="light")
    ref = one(db)["source_ref"]
    other = root.rename(root.parent/"relocated")
    with pytest.raises(ValueError):
        index(db,"pack")
    store.register(db,"pack","Industrial Library",other,reconnect=True)
    assert not search(db)["results"]
    index(db,"pack")
    assert one(db)["source_ref"] == ref
    assert store.resolve(ref)[0] == other/"a.wav"


def test_license(catalog):
    db,root = catalog
    doc = root/"license.txt"
    doc.write_text("Fixture document")
    write_wav(root/"a.wav",samples(),RATE)
    index(db,"pack",profile="light")
    store.register(db,"pack","Changed",root,document=doc.name,edit=True)
    assert search(db,"Changed",license_status="document")["count"] == 1
    with pytest.raises(ValueError):
        store.register(db,"pack","Updated",root,status="confirmed",edit=True)
    store.register(db,"pack","Updated",root,status="confirmed",info="User reviewed test license",edit=True)
    assert search(db,license_status="confirmed")["count"] == 1
    store.register(db,"pack","Updated",root,status="restricted",edit=True)
    assert search(db,license_status="restricted")["count"] == 1


def chunk(name, payload):
    return name + struct.pack("<I", len(payload)) + payload + b"\x00"*(len(payload)%2)


def test_embedded(catalog):
    db,root = catalog
    p = root/"MOTORTest_metal.wav"
    write_wav(p,samples(),RATE)
    raw = p.read_bytes()
    info = b"INFO"+chunk(b"INAM",b"Machine title")+chunk(b"IKEY",b"factory;heavy")
    bext = b"Steel turbine".ljust(256,b"\0")+b"Fixture".ljust(32,b"\0")+bytes(602-288)
    xml = b"<BWFXML><CATEGORY>Mechanical</CATEGORY><NOTE>Cooling fan</NOTE><KEYWORDS>spin,rotor</KEYWORDS></BWFXML>"
    body = raw[8:]+chunk(b"LIST",info)+chunk(b"bext",bext)+chunk(b"iXML",xml)
    p.write_bytes(b"RIFF"+struct.pack("<I",len(body))+body)
    original = p.read_bytes()
    assert index(db,"pack")["analyzed"] == 1
    row = inspect(db,one(db)["asset_id"])
    embedded = row["details"]["embedded"]
    assert embedded["bext"]["originator"] == "Fixture"
    assert embedded["LIST"]["IKEY"] == "factory;heavy"
    assert embedded["iXML"]["CATEGORY"] == ["Mechanical"]
    assert row["category"] == "Mechanical"
    for q in ["turbine","fan","rotor","factory","mechanical","industrial","MOTORTest"]:
        assert search(db,q)["count"] == 1
    assert search(db,tag="heavy")["count"] == 1
    assert p.read_bytes() == original
    assert row["details"]["features"]["integrated_lufs"] is not None


def test_duplicate_and_incremental(catalog):
    db,root = catalog
    folder = root/"sub"
    folder.mkdir()
    src = root/"impact.wav"
    write_wav(src,samples(),RATE)
    shutil.copyfile(src,folder/"hit.wav")
    log = index(db,"pack",workers=2,profile="light")
    assert log["analyzed"] == 1 and log["reused"] == 1
    assert stats(db)["duplicate_copies"] == 1
    aid = search(db,"impact")["results"][0]["asset_id"]
    assert len(inspect(db,aid)["duplicates"]) == 1
    store.set_tags(db,aid,["gear","쇠문"])
    assert search(db,"쇠문")["count"] == search(db,tag="gear")["count"] == 1
    again = index(db,"pack",profile="light")
    assert again["unchanged"] == 2 and not again["analyzed"]
    src.rename(folder/"renamed.wav")
    moved = index(db,"pack",profile="light")
    assert moved["moved"] == 1 and not moved["analyzed"]
    assert search(db,"renamed gear")["results"][0]["asset_id"] == aid
    (folder/"hit.wav").unlink()
    assert index(db,"pack",profile="light")["missing"] == 1
    assert search(db)["count"] == 1
    write_wav(root/"C.wav",samples(700),RATE)
    assert index(db,"pack",profile="light")["analyzed"] == 1
    assert index(db,"pack")["analyzed"] == 2


def test_cache_reopen_and_schema(catalog,monkeypatch):
    db,root = catalog
    write_wav(root/"x.wav",samples(),RATE)
    index(db,"pack",profile="light")
    old = one(db)
    db.close()
    fresh = store.open_db()
    try:
        assert one(fresh)["asset_id"] == old["asset_id"]
        monkeypatch.setattr(af,"VERSION",af.VERSION+1)
        assert index(fresh,"pack",profile="light")["analyzed"] == 1
        assert one(fresh)["analysis_version"] == af.VERSION
    finally:
        fresh.close()


def test_modified_preserved_mtime(catalog):
    db,root = catalog
    wav = root/"a.wav"
    write_wav(wav,samples(),RATE)
    index(db,"pack",profile="light")
    before = one(db)
    stamp=wav.stat().st_mtime_ns
    sf.write(wav,samples(750),RATE,subtype="FLOAT")
    os.utime(wav,ns=(stamp,stamp))
    assert index(db,"pack",profile="light")["unchanged"] == 1
    with pytest.raises(ValueError):
        store.resolve(before["source_ref"])
    assert index(db,"pack",verify=True,profile="light")["analyzed"] == 1
    assert one(db)["asset_id"] == before["asset_id"] and one(db)["sha256"] != before["sha256"]


def test_bad_files_and_retry(catalog):
    db,root = catalog
    bad = root/"bad.wav"
    bad.write_bytes(b"bad")
    (root/"untitled.xyz").write_bytes(b"junk")
    write_wav(root/"ok.wav",samples(),RATE)
    result = index(db,"pack",workers=2)
    assert result["error"] == result["unsupported"] == 1 and search(db)["count"] == 1
    bad.unlink()
    write_wav(bad,samples(),RATE)
    assert index(db,"pack")["reused"] == 1
    assert search(db)["count"] == 2


def test_profile_and_filters(catalog):
    db,root = catalog
    x=samples()
    write_wav(root/"Industrial motor.wav",np.column_stack((x,-x)),RATE)
    write_wav(root/"silent.wav",np.zeros_like(x),RATE)
    sf.write(root/"short.flac",samples(1800,.1),RATE)
    index(db,"pack",workers=2)
    hit=search(db,"motor",fmt="WAV",library="pack",channels=2,sample_rate=RATE,
               ranges=dict(min_duration_s=.45,max_duration_s=.6,min_centroid_hz=350,max_centroid_hz=450,
                           max_stereo_correlation=-.95,min_mid=.95,max_silence_ratio=.1,min_rms_dbfs=-20,
                           min_integrated_lufs=-30,min_onset_density=0))["results"][0]
    features = hit["features"]
    assert features["peak"] == pytest.approx(.25)
    assert features["rms_dbfs"] == pytest.approx(20*np.log10(.25/np.sqrt(2)),abs=.001)
    assert features["crest_db"] == pytest.approx(3.0103,abs=.001)
    assert features["centroid_hz"] == pytest.approx(400,abs=1)
    assert features["stereo_correlation"] == pytest.approx(-1)
    assert search(db,fmt="FLAC")["count"] == 1
    blank = search(db,"silent")["results"][0]["features"]
    assert blank["centroid_hz"] is None and blank["silence_ratio"] == 1
    assert blank["rms_dbfs"] is None
    assert search(db,ranges={"min_duration_s":4})["count"] == 0
    with pytest.raises(ValueError):
        search(db,ranges={"min_unknown":5})


def test_similarity_and_pagination(catalog):
    db,root = catalog
    for hz in [400,420,3800]:
        write_wav(root/f"motor_{hz}.wav",samples(hz),RATE)
    index(db,"pack",profile="light")
    found=search(db,"motor",limit=2)
    assert found["next_offset"] == 2 and search(db,"motor",offset=2)["count"] == 1
    a=search(db,"motor 400")["results"][0]
    ranked=search(db,"motor",similar=a["asset_id"],level_weight=0,duration_weight=0)
    assert ranked["results"][0]["filename"]=="motor_420.wav"
    assert ranked["results"][0]["score"]>ranked["results"][1]["score"]
    assert search(db,"') OR 1=1 --")["count"] == 0
    with pytest.raises(ValueError):
        search(db,limit=201)


def test_resume(catalog):
    db,root=catalog
    for i in range(70):
        write_wav(root/f"test{i}.wav",samples(seconds=.01),RATE)
    saved=index(db,"pack",limit=64,profile="light")
    assert saved["status"]=="interrupted" and saved["analyzed"]==1
    assert search(db,limit=100)["count"]==64
    again=index(db,"pack",profile="light")
    assert again["unchanged"]==64 and again["analyzed"]==0
    assert search(db,limit=100)["count"]==70


def test_library_filters_and_references(catalog,tmp_path):
    db,root=catalog
    src=root/"fx.wav"
    write_wav(src,samples(),RATE)
    other=tmp_path/"other"
    other.mkdir()
    shutil.copyfile(src,other/"fx.wav")
    store.register(db,"two","Other",other,status="restricted")
    index(db,"pack")
    assert index(db,"two")["reused"] == 1
    ref=search(db,library="two")["results"][0]["source_ref"]
    assert store.resolve(ref)[1]["license_status"]=="restricted"
    with pytest.raises(ValueError):
        store.resolve(ref|{"library_id":"pack"})
    assert search(db,license_status="unknown")["count"] == 1


def test_processing_and_mixing(catalog,tmp_path):
    db,root=catalog
    path=root/"loop.wav"
    write_wav(path,samples(),RATE)
    original=path.read_bytes()
    index(db,"pack",profile="light")
    hit=one(db)
    work=tmp_path/"production"
    work.mkdir()
    recipe=json.loads(Path("examples/normalize.json").read_bytes())
    recipe["input"]=hit["source_ref"]
    stage=work/"recipe.json"
    stage.write_text(json.dumps(recipe))
    first=process(stage)
    assert first["asset"]["sha256"]==hashlib.sha256(original).hexdigest()
    assert first["asset"]["license_status"]=="unknown" and first["warnings"]
    job=json.loads(Path("examples/ui-sequence.mix.json").read_bytes())
    job["sources"]={"fx":hit["mix_source"]}
    job["tracks"]=[dict(id="fx",name="Effect",clips=[dict(source="fx",start=0)])]
    job["buses"]=[]
    job["master"]={}
    job["validation"]={}
    job["export"]["output"]="mix/main.wav"
    project=work/"mix.json"
    project.write_text(json.dumps(job))
    result=mix(project)
    assert result["dependencies"][0]["asset"]["asset_id"]==hit["asset_id"]
    assert result["sources"]["fx"]["license"]["library_id"]=="pack"
    job["sources"]={"fx":dict(type="processing",path=stage.name)}
    job["export"]["output"]="again/master.wav"
    project.write_text(json.dumps(job))
    nested=mix(project,dry=True)
    assert nested["dependencies"][1]["asset"]["sha256"]==hit["sha256"]
    assert path.read_bytes()==original
    path.unlink()
    with pytest.raises((OSError,ValueError)):
        process(stage,dry=True)


def test_cli(tmp_path):
    root=tmp_path/"origin"
    root.mkdir()
    write_wav(root/"industrial.wav",samples(seconds=.2),RATE)
    cmd=CLI+["--db",str(tmp_path/"catalog.sqlite3")]
    def cli(*args):
        return json.loads(subprocess.check_output(cmd+list(args)))
    cli("library","add","--id","test","--root",str(root),"--name","Foley")
    assert cli("index","--all","--workers","2")[0]["scanned"]==1
    a=cli("search","--query","industrial","--min-duration",".1")["results"][0]
    assert cli("inspect","--asset",a["asset_id"])["sha256"]==a["sha256"]
    assert cli("stats")["statuses"][0]["files"]==1
    cli("library","edit","--id","test","--name","Expanded")
    assert cli("search","--query","Expanded")["count"]==1
    cli("library","remove","--id","test")
    assert cli("library","list")==[]


def test_fallback_and_unicode(catalog):
    db,root = catalog
    db.execute("UPDATE config SET fts5=0")
    db.commit()
    write_wav(root/"강철_Industrial.wav", samples(seconds=.03),RATE)
    index(db,"pack")
    assert search(db,"강철 industrial")["count"] == 1
    assert not stats(db)["fts5"]


def test_partial_and_missing_measurements(catalog,monkeypatch):
    db,root = catalog
    monkeypatch.setattr(af,"MAX_SAMPLES",2000)
    write_wav(root/"short.wav",samples(),RATE)
    index(db,"pack")
    item=one(db)
    assert item["partial"] and item["duration_s"] == .5
    assert item["analyzed_s"] == .125
    assert item["features"]["integrated_lufs"] is None
    assert item["features"]["onset_count"] is None
    assert search(db,ranges={"min_integrated_lufs":-60})["count"] == 0


def test_actual_interruption(catalog):
    db,root = catalog
    for i in range(70):
        write_wav(root/f"n{i}.wav",samples(seconds=.04),RATE)
    def stop(counts):
        raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        index(db,"pack",profile="light",progress=stop)
    assert store.library(db,"pack")["scan_status"] == "interrupted"
    assert 0 < search(db,limit=100)["count"] < 70
    assert index(db,"pack",profile="light")["unchanged"] >= 64


def test_directory_scan_failure(catalog,monkeypatch):
    from scripts import asset_index
    db,root = catalog
    write_wav(root/"sample.wav",samples(),RATE)
    index(db,"pack",profile="light")
    def inaccessible(directory,problems):
        problems.append(("folder","access denied"))
        return iter([])
    monkeypatch.setattr(asset_index,"walk",inaccessible)
    assert index(db,"pack")["status"] == "partial"
    assert stats(db)["issues"] and search(db)["count"] == 1


def test_wrong_catalog_rejected(tmp_path):
    filename=tmp_path/"nonasset.sqlite3"
    other=sqlite3.connect(filename)
    other.execute("CREATE TABLE unrelated(data text)")
    other.close()
    with pytest.raises(ValueError):
        store.open_db(filename)


def test_license_document_path(catalog):
    db,root=catalog
    with pytest.raises(ValueError):
        store.register(db,"pack","Bad",root,document="../local.sqlite3",edit=True)
    with pytest.raises(ValueError):
        store.register(db,"pack","Bad",root,document="missing.txt",edit=True)
    assert store.library(db,"pack")["license_status"]=="unknown"
