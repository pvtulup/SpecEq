"""Measure installed SpecEq in fresh processes. Requires psutil for RSS."""

import argparse
import csv
import gc
import json
import os
import platform
import subprocess
import sys
from collections import deque
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns

METHODS = ("parse", "parse_many", "compare", "compare_many", "filter_results", "rerank")
QUERY = "Laptop 32 GB RAM 1 TB SSD"
MIB = 1024**2


def catalog(size):
    pools = []
    for path in sorted(Path(__file__).with_name("relevance").glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as stream:
            pools.append([r["title"] for r in csv.DictReader(stream)])
    base = [title for row in zip(*pools, strict=True) for title in row]
    return [f"{base[i % len(base)]} SKU Q{i:06d}" for i in range(size)]


def peak_rss(info):
    if sys.platform == "win32":
        return info.peak_wset
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def worker(method, size, runs):
    import psutil

    import speceq
    from speceq import _native
    from speceq.cache import clear_parse_cache, parse_cache_stats

    titles = catalog(size)
    process = psutil.Process()
    fn = getattr(speceq, method)

    def scan():
        if method == "parse":
            deque(map(fn, titles), maxlen=0)
        elif method == "compare":
            deque((fn(QUERY, t) for t in titles), maxlen=0)
        elif method == "parse_many":
            deque(fn(titles), maxlen=0)
        elif method == "compare_many":
            deque(fn(QUERY, titles), maxlen=0)
        else:
            fn(QUERY, titles)

    def timed():
        start = perf_counter_ns()
        scan()
        return (perf_counter_ns() - start) / 1e6

    gc.collect()
    baseline = process.memory_info().rss
    first = timed()
    cold, repeat = [], []
    for _ in range(runs):
        clear_parse_cache()
        cold.append(timed())
        repeat.append(timed())
    info = process.memory_info()
    peak = peak_rss(info)
    stats = parse_cache_stats()["native_title"]
    clear_parse_cache()
    gc.collect()
    after_clear = process.memory_info().rss
    result = {
        "method": method,
        "rows": size,
        "runs": runs,
        "speceq": version("speceq"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "native": _native._backend is not None,
        "threads_setting": os.getenv("SPECEQ_THREADS", "default"),
        "cache_limit": stats["maxsize"],
        "cache_entries": stats["currsize"],
        "native_hits_on_repeat": stats["hits"],
        "first_ms": first,
        "base_mib": baseline / MIB,
        "peak_mib": peak / MIB,
        "end_mib": info.rss / MIB,
        "cleared_mib": after_clear / MIB,
    }
    for name, times in (("cold", cold), ("repeat", repeat)):
        result[name + "_ms"] = median(times)
        result[name + "_p95_ms"] = sorted(times)[ceil(0.95 * runs) - 1]
        result[name + "_rows_s"] = round(size * 1000 / median(times))
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in result.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[10, 1000])
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=METHODS)
    parser.add_argument("--runs", type=int, default=21)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if min(*args.sizes, args.runs) < 1:
        parser.error("sizes and runs must be positive")
    if args.worker:
        print(json.dumps(worker(args.methods[0], args.sizes[0], args.runs)))
        return
    for size in args.sizes:
        for method in args.methods:
            subprocess.run(
                [
                    sys.executable,
                    "-I",
                    __file__,
                    "--worker",
                    "--sizes",
                    str(size),
                    "--methods",
                    method,
                    "--runs",
                    str(args.runs),
                ],
                check=True,
            )


if __name__ == "__main__":
    main()
