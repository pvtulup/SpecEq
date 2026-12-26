"""Evaluate the fixed search pools. Only queries and titles go into SpecEq."""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from math import log2
from pathlib import Path

from speceq import compare, filter_results, rerank


def pools(path):
    groups = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            groups[row["intent"]].append(row)
    for intent, rows in groups.items():
        rows.sort(key=lambda r: int(r["rank"]))
        query = rows[0]["query"]
        titles = [r["title"] for r in rows]
        if (
            not query.strip()
            or any(r["query"] != query or not r["title"].strip() for r in rows)
            or [int(r["rank"]) for r in rows] != list(range(1, len(rows) + 1))
            or len(set(titles)) != len(rows)
            or {r["relevant"] for r in rows} != {"0", "1"}
            or any(
                not r["reason"] or (r["reason"] == "relevant") != (r["relevant"] == "1")
                for r in rows
            )
        ):
            raise ValueError(f"Invalid search pool {path.name}/{intent}")
        yield query, titles, {i for i, r in enumerate(rows) if r["relevant"] == "1"}


METRICS = ("Precision@3", "Recall@3", "Recall@5", "MRR", "NDCG@5")
DISCOUNTS = tuple(1 / log2(i + 2) for i in range(5))


def ranking(order, positives):
    """Binary relevance. Empty positions in a short top three count as misses."""
    hits = [i in positives for i in order[:5]]
    top3 = sum(hits[:3])
    first = next(rank for rank, i in enumerate(order, 1) if i in positives)
    dcg = sum(weight for weight, hit in zip(DISCOUNTS, hits, strict=False) if hit)
    return {
        "Precision@3": top3 / 3,
        "Recall@3": top3 / len(positives),
        "Recall@5": sum(hits) / len(positives),
        "MRR": 1 / first,
        "NDCG@5": dcg / sum(DISCOUNTS[: len(positives)]),
    }


def evaluate(groups, *, errors=None):
    counts = Counter()
    for query, titles, positives in groups:
        counts["queries"] += 1
        counts["relevant"] += len(positives)
        counts["irrelevant"] += len(titles) - len(positives)
        for mode in ("safe", "strict"):
            kept = filter_results(query, titles, mode=mode, return_indices=True)
            removed = set(range(len(titles))).difference(kept)
            if errors is not None and mode == "safe":
                for i in sorted(removed & positives):
                    rules = ", ".join(c.attribute for c in compare(query, titles[i]).conflicts)
                    errors.append(("safe loss", query, titles[i], rules))
            counts[mode + "_lost"] += len(removed & positives)
            counts[mode + "_removed"] += len(removed - positives)
        order = rerank(query, titles, return_indices=True)
        if errors is not None:
            for i in order[:3]:
                if i not in positives:
                    errors.append(
                        ("top-3 miss", query, titles[i], compare(query, titles[i]).status)
                    )
        for stage, indices in (("before", range(len(titles))), ("after", order)):
            for metric, score in ranking(indices, positives).items():
                counts[stage, metric] += score
    return counts


def timings(root, runs=12):
    """Time complete searches, excluding CSV loading, scoring and initialization."""
    from statistics import median
    from time import perf_counter

    from speceq.cache import clear_parse_cache

    groups = [group for path in sorted(root.glob("*.csv")) for group in pools(path)]
    print(f"\nMedian milliseconds for {len(groups)} queries over {runs} runs\n")
    print("| Method | Cold | Repeat |")
    print("| --- | ---: | ---: |")
    for method in (filter_results, rerank):
        cold, warm = [], []
        for i in range(runs + 1):
            clear_parse_cache()
            for samples in (cold, warm):
                start = perf_counter()
                for query, titles, _ in groups:
                    method(query, titles)
                if i:
                    samples.append(1000 * (perf_counter() - start))
        print(f"| {method.__name__} | {median(cold):.2f} | {median(warm):.2f} |")


def report(language, counts):
    fields = [language, str(counts["queries"])]
    for mode in ("safe", "strict"):
        fields.append(f"{counts[mode + '_lost']}/{counts['relevant']}")
        fields.append(f"{counts[mode + '_removed']}/{counts['irrelevant']}")
    for metric in METRICS:
        fields.append(
            " → ".join(f"{counts[k, metric] / counts['queries']:.1%}" for k in ("before", "after"))
        )
    print("| " + " | ".join(fields) + " |")


if __name__ == "__main__":
    if sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--errors", action="store_true", help="List safe losses and irrelevant top-3 results"
    )
    parser.add_argument("--dataset", choices=("v1", "v2"), default="v1")
    parser.add_argument("--timing", action="store_true", help="Time cold and repeated searches")
    args = parser.parse_args()
    root = Path(__file__).parent
    if args.dataset == "v2":
        root /= "v2"
    errors = [] if args.errors else None
    total = Counter()
    print(f"Dataset {args.dataset} · original → reranked\n")
    print(
        "| Language | Queries | Safe lost | Safe removed | Strict lost | Strict removed | "
        + " | ".join(METRICS)
        + " |"
    )
    print("| --- |" + " ---: |" * (5 + len(METRICS)))
    for path in sorted(root.glob("*.csv")):
        scores = evaluate(pools(path), errors=errors)
        report(path.stem, scores)
        total.update(scores)
    report("All", total)
    if errors is not None:
        print("\n| Error | Query | Title | Rule or decision |")
        print("| --- | --- | --- | --- |")
        for row in errors:
            print("| " + " | ".join(cell.replace("|", r"\|") for cell in row) + " |")
    if args.timing:
        timings(root)
