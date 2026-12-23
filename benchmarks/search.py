"""Compare public search helpers to the same operations on full results."""

import argparse
import csv
from statistics import median
from time import perf_counter

from speceq import compare_many, filter_results, rerank
from speceq.cache import clear_parse_cache


def full_filter(query, titles):
    rows = compare_many(query, titles)
    return [t for t, r in zip(titles, rows, strict=True) if not r.has_conflict]


def full_rerank(query, titles):
    groups = {"match": [], "unknown": [], "conflict": []}
    for t, r in zip(titles, compare_many(query, titles), strict=True):
        groups[r.status].append(t)
    return groups["match"] + groups["unknown"] + groups["conflict"]


def measure(name, queries, titles, runs):
    print(f"{name}, {len(titles)} titles, {len(queries)} queries")
    for reference, search in [(full_filter, filter_results), (full_rerank, rerank)]:
        for query in queries:
            assert reference(query, titles) == search(query, titles)
        for cold in (True, False):
            times = {reference: [], search: []}
            for i in range(runs):
                for fn in reversed(times) if i % 2 else times:
                    elapsed = 0.0
                    for query in queries:
                        if cold:
                            clear_parse_cache()
                        start = perf_counter()
                        fn(query, titles)
                        elapsed += perf_counter() - start
                    times[fn].append(elapsed * 1000 / len(queries))
            before, after = (median(values) for values in times.values())
            cache = "cold" if cold else "warm"
            print(
                f"{search.__name__:14} {cache}: {before:.3f} -> {after:.3f} ms/query ({before / after:.3f}x)"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="Optional UTF-8 CSV with query,title columns")
    parser.add_argument("--runs", type=int, default=9)
    args = parser.parse_args()
    size = 2190
    if args.csv:
        with open(args.csv, encoding="utf-8-sig", newline="") as stream:
            titles = list(
                dict.fromkeys(
                    t for row in csv.DictReader(stream) for t in (row["query"], row["title"])
                )
            )
        queries = [
            "iPhone 15 128GB",
            "Monitor 23.8 inch black",
            "DDR4",
            "Galaxy S23",
            "Ryzen 5 5600",
            "AirPods Pro 2",
        ]
        measure("Mixed", queries, titles, args.runs)
    measure("Top 10", ["SSD 256 GB"], [f"SSD {i + 252} GB" for i in range(10)], args.runs)
    for repeat in (True, False):
        titles = [
            f"SSD {128 * (1 + i % 8) if repeat else i + 128} GB black SKU A{i}" for i in range(size)
        ]
        measure(
            "Repeated capacities" if repeat else "Distinct capacities",
            ["SSD 256 GB black"],
            titles,
            args.runs,
        )


if __name__ == "__main__":
    main()
