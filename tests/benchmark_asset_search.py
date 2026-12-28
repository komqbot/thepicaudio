"""Optional local benchmark. Run directly; generated audio and database are temporary."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.asset_index import index
from scripts.asset_search import search, stats
from scripts.asset_store import open_db, register, uses_fts
from scripts.audio_io import write_wav


def timings(func, count=100):
    durations = []
    for _ in range(count):
        start = time.perf_counter()
        page = func()
        durations.append((time.perf_counter() - start) * 1000)
        if not page["results"]:
            raise ValueError("Benchmark query did not return candidates")
    return dict(calls=count,median_ms=statistics.median(durations),p95_ms=sorted(durations)[94])


def benchmark(home, count, workers, profile):
    root = home / "library"
    root.mkdir()
    t = np.arange(4000) / 16000
    rng = np.random.default_rng(94)
    for i in range(count):
        folder = root / str(i//100)
        folder.mkdir(exist_ok=True)
        x = rng.normal(0,.055,len(t)) + .25*np.sin(2*np.pi*(120+(i*3)%6000)*t)
        prefix = "industrial_motor_" if i % 4 == 0 else "tool_"
        write_wav(folder / f"{prefix}{i}.wav",x,16000)
    db = open_db(home/"bench.sqlite3")
    try:
        register(db,"local","Test",root)
        cold = index(db,"local",workers=workers,profile=profile)
        warm = index(db,"local",workers=workers,profile=profile)
        rehash = index(db,"local",workers=workers,profile=profile,verify=True)
        if stats(db)["unique_ready"] != count:
            raise RuntimeError("Benchmark did not index every file")
        def text_page():
            return search(db,"industrial motor",ranges={"min_duration_s":.15,"max_centroid_hz":3700})
        ref = text_page()["results"][0]["asset_id"]
        return dict(count=count,profile=profile,workers=workers,fts5=uses_fts(db),cold=cold,
                    incremental=warm,verified=rehash,text=timings(text_page),
                    similar=timings(lambda:search(db,similar=ref)))
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--workers", type=int, choices=range(1,5), default=2)
    parser.add_argument("--profile", choices=["light","standard"], default="light")
    args = parser.parse_args()
    if not 2 <= args.count <= 50000:
        parser.error("Choose 2..50000 files")
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(benchmark(Path(tmp),args.count,args.workers,args.profile)))
