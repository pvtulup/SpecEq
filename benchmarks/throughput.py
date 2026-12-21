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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="UTF-8 CSV with query and title columns")
    parser.add_argument("--runs", type=int, default=5)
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
