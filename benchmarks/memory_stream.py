"""Sample process memory while consuming a stream of unique title batches."""

import argparse
import gc

import psutil
from performance import QUERY, catalog

from speceq import filter_results
from speceq.cache import clear_parse_cache, parse_cache_stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batches", type=int, default=100, help="Number of 1,000-row batches")
    args = parser.parse_args()
    if args.batches < 1:
        parser.error("batches must be positive")
    process = psutil.Process()
    base = catalog(1000)
    print("rows cache_entries rss_mib")
    for step in range(args.batches + 1):
        if step:
            titles = [f"{t}-{step}" for t in base]
            filter_results(QUERY, titles)
            del titles
        if step in (0, 1, 5, 10, 25, 50, 75, args.batches) or step % 100 == 0:
            gc.collect()
            print(
                step * 1000,
                parse_cache_stats()["native_title"]["currsize"],
                round(process.memory_info().rss / 1024**2, 2),
            )
    clear_parse_cache()
    gc.collect()
    print(
        "cleared",
        parse_cache_stats()["native_title"]["currsize"],
        round(process.memory_info().rss / 1024**2, 2),
    )


if __name__ == "__main__":
    main()
