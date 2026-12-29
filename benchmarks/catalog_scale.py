"""Run one streaming workload per process to isolate peak resident memory."""

import argparse
import sys
from time import perf_counter

from speceq import enrich, profile, validate
from speceq._native import _backend


def peak_mib():
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        2**20 if sys.platform == "darwin" else 1024
    )


def cards(size):
    for i in range(size):
        variant = i % 4
        mass = f"{150 + i % 71} g"
        title, description, field, value = (
            ("Phone 128 GB", "Black", "mass", mass),
            ("Laptop 512 GB SSD", "16 GB RAM", "storage", "512 GB"),
            ("Monitor 27 inch IPS", "144 Hz", "diagonal", "27 inch"),
            ("SSD 1 TB", "USB-C", "storage", "1000 GB"),
        )[variant]
        yield {
            "title": f"{title} VX{i:07d} SKU T-{i}",
            "description": description,
            "sku": f"T-{i}",
            "attributes": {field: value},
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("method", choices=["profile", "validate", "enrich"])
    parser.add_argument("size", type=int)
    args = parser.parse_args()
    reference = profile(cards(4096))
    peak_mib()
    start = perf_counter()
    if args.method == "profile":
        result = profile(cards(args.size))
        count = sum(group["count"] for group in result.values())
    else:
        func = validate if args.method == "validate" else enrich
        count = sum(bool(func(card, reference=reference)) for card in cards(args.size))
    elapsed = perf_counter() - start
    assert count == args.size
    print(
        "Rust" if _backend else "Python",
        args.method,
        count,
        round(elapsed, 2),
        round(count / elapsed),
        round(peak_mib(), 1),
    )


if __name__ == "__main__":
    main()
