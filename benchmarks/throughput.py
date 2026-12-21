"""Run against any installed SpecEq >= 0.5. Pass --csv for local query,title pairs."""

import argparse
import csv
import os
import platform
from collections import deque
from importlib.metadata import version
from statistics import median
from time import perf_counter

from speceq import compare, compare_many, compare_products, normalize, parse, parse_many
from speceq.cache import clear_parse_cache


def examples():
    for i in range(250):
        yield "iPhone 15 128GB", f"Apple iPhone 15 128GB Black SKU A{i}"
        yield "кофе 1 кг", f"Кофе {950 + i} г"
        yield f"Monitor {20 + i / 10} inch", f"Monitor {21 + i / 10} inch"
        yield f"SSD {i + 1} GB", f"Samsung SSD {i + 1} GB"
        yield "Galaxy S24", f"Case for Galaxy S24 SKU C{i}"


def batch_benchmark(titles, runs):
    """Measure the public API and the native batch stage separately."""
    from speceq import _native
    from speceq._rules.engine import engine
    from speceq.core import _candidates, _scanner

    queries = [
        "iPhone 15 128GB",
        "Monitor 23.8 inch black",
        "DDR4",
        "Galaxy S23",
        "Ryzen 5 5600",
        "AirPods Pro 2",
    ]
    n = len(queries) * len(titles)

    def report(name, run):
        run()
        times = []
        for _ in range(runs):
            start = perf_counter()
            run()
            times.append(perf_counter() - start)
        print(f"{name:20} {n / median(times):9.0f}", flush=True)

    def public():
        for q in queries:
            deque(compare_many(q, titles), maxlen=0)

    print("Warm rows/s across six queries, median of", runs, "runs")
    clear_parse_cache()
    report("compare_many", public)
    if not hasattr(_native._backend, "Facts"):
        return
    from speceq._rules.facts import facts
    from speceq._rules.parsing import _parse_query_cached, _parse_title_cached

    # Exclude Python feature extraction and public result assembly. Include
    # binding overhead, quantities, attribute candidates and rule decisions.
    prepared = [facts(_parse_query_cached(q)) for q in queries]
    blocks = []
    for i in range(0, len(titles), _native.BLOCK_SIZE):
        block = titles[i : i + _native.BLOCK_SIZE]
        blocks.append((block, [facts(_parse_title_cached(t.strip())) for t in block]))

    def native():
        for query in prepared:
            for block, data in blocks:
                engine.batch(query, block, data, _scanner, _candidates.index)

    report("native batch", native)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="UTF-8 CSV with query and title columns")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--batch", action="store_true", help="time six warm queries and native 0.5 batch processing"
    )
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    if args.csv:
        with open(args.csv, encoding="utf-8-sig", newline="") as stream:
            pairs = [(row["query"], row["title"]) for row in csv.DictReader(stream)]
    else:
        pairs = list(examples())
    if not pairs:
        parser.error("no pairs")
    titles = list(dict.fromkeys(t for pair in pairs for t in pair))
    print(
        "SpecEq",
        version("speceq"),
        "Python",
        platform.python_version(),
        len(titles),
        "titles",
        len(pairs),
        "pairs",
    )
    print("SPECEQ_THREADS", os.getenv("SPECEQ_THREADS", "default"))
    if args.batch:
        batch_benchmark(titles, args.runs)
        return
    print("Items/s: first pass after clearing parse caches, then median of", args.runs, "repeats")
    for name, n, generate in [
        ("normalize", len(titles), lambda: map(normalize, titles)),
        ("parse", len(titles), lambda: map(parse, titles)),
        ("parse_many", len(titles), lambda: parse_many(titles)),
        ("compare", len(pairs), lambda: (compare(a, b) for a, b in pairs)),
        ("compare_many", len(titles), lambda: compare_many("iPhone 15 128GB", titles)),
        ("compare_products", len(pairs), lambda: (compare_products(a, b) for a, b in pairs)),
    ]:
        clear_parse_cache()
        durations = []
        for _ in range(args.runs + 1):
            start = perf_counter()
            deque(generate(), maxlen=0)
            durations.append(perf_counter() - start)
        print(f"{name:18} {n / durations[0]:9.0f} {n / median(durations[1:]):9.0f}", flush=True)


if __name__ == "__main__":
    main()
