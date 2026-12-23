"""Sample process memory while consuming a stream of unique title batches."""

import gc

import psutil
from performance import QUERY, catalog

from speceq import filter_results
from speceq.cache import clear_parse_cache, parse_cache_stats


def main():
    process = psutil.Process()
    base = catalog(1000)
    print("rows cache_entries rss_mib")
    for step in range(101):
        if step:
            titles = [f"{t}-{step}" for t in base]
            filter_results(QUERY, titles)
            del titles
        if step in (0, 1, 5, 10, 25, 50, 75, 100):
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
