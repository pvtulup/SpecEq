"""Run against any installed SpecEq >= 0.5. Pass --csv for local query,title pairs."""

import argparse
import csv
import os
import platform
import sys
from collections import deque
from concurrent.futures import ThreadPoolExecutor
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


def batch_benchmark(titles, runs, callers):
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

    def report(name, run, *, cold=False, count=n):
        run()
        times = []
        for _ in range(runs):
            if cold:
                clear_parse_cache()
            start = perf_counter()
            run()
            times.append(perf_counter() - start)
        print(f"{name:20} {count / median(times):9.0f}", flush=True)

    def simultaneous(label, queries, items):
        def scan(q):
            deque(compare_many(q, items), maxlen=0)

        # Keep the same twelve scans for every level of concurrency.
        with ThreadPoolExecutor(callers) as pool:

            def concurrent():
                deque(pool.map(scan, queries * 2), maxlen=0)

            report(f"{label} x{callers}", concurrent, count=2 * len(queries) * len(items))

    def public():
        for q in queries:
            deque(compare_many(q, titles), maxlen=0)

    def first_query():
        deque(compare_many(queries[0], titles), maxlen=0)

    print("Rows/s, median of", runs, "runs. One cold query, then six warm queries.")
    report("compare_many cold", first_query, cold=True, count=len(titles))
    clear_parse_cache()
    report("compare_many warm", public)
    if callers:
        simultaneous("catalog", queries, titles)
    # Exercise result construction with two checks per row. Every title is
    # unique, even when the visible evidence can be reused within a block.
    for repeated in (True, False):
        items = [
            f"SSD {128 * (1 + i % 8) if repeated else 128 + i} GB black SKU A{i}"
            for i in range(len(titles))
        ]

        def evidence(items=items):
            deque(compare_many("SSD 256 GB black", items), maxlen=0)

        report("repeated specs" if repeated else "distinct specs", evidence, count=len(items))
    if callers:
        simultaneous("distinct specs", [f"SSD {128 * i} GB black" for i in range(1, 7)], items)
    if not hasattr(_native._backend, "Facts"):
        return
    from speceq._rules.facts import facts
    from speceq._rules.parsing import _parse_query_cached, _parse_title_cached

    if hasattr(_native._backend, "Batch"):
        from speceq import _batch
        from speceq.core import Policy, _comparison_fields

        compiler = _batch.compiler()
        prepared = []
        for query in queries:
            fields = _comparison_fields(query, Policy(None, None, None))
            expected = [
                (k, [(v.attribute, v.value, v.unit, v.source, v.operator) for v in group])
                for k, group in fields.items()
            ]
            options = _batch.Options(query, set(), set(), set(fields), False)
            prepared.append((facts(_parse_query_cached(query)), expected, options))
        blocks = [
            [_batch.title(t) for t in titles[i : i + _native.BLOCK_SIZE]]
            for i in range(0, len(titles), _native.BLOCK_SIZE)
        ]

        def fused():
            for query, expected, options in prepared:
                for block in blocks:
                    compiler.compare(engine, query, expected, block, options)

        report("native batch", fused)
        return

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
        "--batch", action="store_true", help="time cold and warm queries and the native batch stage"
    )
    parser.add_argument("--callers", type=int, default=0, help="also time concurrent --batch scans")
    args = parser.parse_args()
    if args.callers < 0 or (args.callers and not args.batch):
        parser.error("--callers requires --batch and a nonnegative count")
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
        print("GIL enabled", getattr(sys, "_is_gil_enabled", lambda: True)())
        batch_benchmark(titles, args.runs, args.callers)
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
