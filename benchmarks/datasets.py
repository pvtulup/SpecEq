"""Synthetic dataset workloads. Run against an installation with the 0.7 APIs."""

from collections import deque
from statistics import median
from time import perf_counter

from speceq import AuditSummary, audit, compare, generate_negatives, mine_negatives
from speceq.cache import clear_parse_cache


def time_rows(name, size, call):
    clear_parse_cache()
    times = []
    for _ in range(6):
        start = perf_counter()
        deque(call(), maxlen=0)
        times.append(perf_counter() - start)
    print(f"{name:28} {size / times[0]:10,.0f} {size / median(times[1:]):10,.0f}")


def individual(rows):
    for query, title, label in rows:
        result = compare(query, title)
        if not result.is_unknown and result.is_match != bool(label):
            yield result


def main():
    titles = [f"SSD {128 * (i % 8 + 1)} GB black SKU A{i}" for i in range(20_000)]
    repeated = [(f"SSD {256 * (i % 2 + 1)} GB black", t, i % 2) for i, t in enumerate(titles)]
    unique = [(f"SSD {i + 1} GB black", t, i % 2) for i, t in enumerate(titles[:2000])]
    print("Input rows/s, first pass after cache reset and median of five repeats")
    for name, rows in [("two queries", repeated[:2000]), ("unique queries", unique)]:
        time_rows(f"compare loop, {name}", len(rows), lambda rows=rows: individual(rows))
        time_rows(f"audit, {name}", len(rows), lambda rows=rows: audit(rows))
    time_rows("audit, 20k rows", len(titles), lambda: audit(repeated))
    time_rows("audit + summary", len(titles), lambda: audit(repeated, summary=AuditSummary()))
    time_rows(
        "audit + summary + duplicates",
        len(titles),
        lambda: audit(repeated, summary=AuditSummary(), check_duplicates=True),
    )
    time_rows(
        "generate up to 3 per title",
        len(titles),
        lambda: (generate_negatives(title) for title in titles),
    )
    time_rows(
        "mine top 10, 20k titles", len(titles), lambda: mine_negatives("SSD 256 GB black", titles)
    )


if __name__ == "__main__":
    main()
