"""Stems to mix and master: uv run tools/run.py songs/<song> [--workers N]"""
import json
import multiprocessing
import os
import sys
import time
from pathlib import Path

import engineer

# About two cold runs of this song: the current run's files are the newest, so they survive.
CACHE_CAP_BYTES = 12 << 30

if __name__ == "__main__":
    song = Path(sys.argv[1])
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 3
    t0 = time.perf_counter()
    times = {}
    run_file = song / "renders" / "run.json"
    run_file.unlink(missing_ok=True)
    cache = Path(os.environ.get("S2M_CACHE") or song / "cache")
    cold = not cache.exists() or not any(cache.iterdir())
    eng = engineer.Engineer(song, workers)
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        for stage in eng.stages():
            start = time.perf_counter()
            getattr(eng, stage)(pool)
            times[stage] = round(time.perf_counter() - start, 1)
            print(f"{stage}: {times[stage]} s", flush=True)
        start = time.perf_counter()
        checks = eng.export(pool)
        times["export"] = round(time.perf_counter() - start, 1)
        print(json.dumps({k: v for k, v in checks.items() if k != "profile"}), flush=True)
    eng.cache.prune(CACHE_CAP_BYTES)
    (song / "recipe.json").write_text(json.dumps(eng.recipe, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    run = {"total_s": round(time.perf_counter() - t0, 3), "cold": cold, "stages": times, "cache_hits": eng.cache.hits}
    run_file.write_text(json.dumps(run, indent=1) + "\n")
    print(json.dumps(run))
