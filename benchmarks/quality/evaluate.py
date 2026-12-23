"""Score public compare_many decisions. Read only the development split by default."""

import argparse
import csv
from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from time import perf_counter

from speceq import compare_many

ROOT = Path(__file__).parent
LABELS = ("match", "conflict", "unknown")


def predict(rows):
    for query, group in groupby(rows, key=itemgetter("query")):
        batch = list(group)
        results = compare_many(query, [r["title"] for r in batch])
        for row, result in zip(batch, results, strict=True):
            yield {
                **row,
                "predicted": result.status,
                "checks": " ".join(f"{c.attribute}={c.status}" for c in result.checks),
            }


def metrics(matrix):
    n = sum(matrix.values())
    if not n:
        raise ValueError("Empty split")
    metrics = {}
    for label in LABELS:
        tp = matrix[label, label]
        actual = sum(matrix[label, y] for y in LABELS)
        predicted = sum(matrix[x, label] for x in LABELS)
        metrics[label] = (
            tp / (predicted or 1),
            tp / (actual or 1),
            2 * tp / ((actual + predicted) or 1),
        )
    metrics["macro"] = tuple(
        sum(values) / len(LABELS) for values in zip(*metrics.values(), strict=True)
    )
    metrics["accuracy"] = sum(matrix[x, x] for x in LABELS) / n
    metrics["unknown_rate"] = sum(matrix[x, "unknown"] for x in LABELS) / n
    return metrics


def table(rows):
    groups = defaultdict(Counter)
    for r in rows:
        key = r["expected"], r["predicted"]
        if not set(key) <= set(LABELS):
            raise ValueError(key)
        for group in (
            "Overall",
            r["language"],
            r["category"],
            "same language" if r["language"] == r["title_language"] else "cross-language",
        ):
            groups[group][key] += 1
    total = groups["Overall"]
    scores = metrics(total)
    print("| Expected / predicted | Match | Conflict | Unknown | Precision | Recall | F1 |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for x in LABELS:
        counts = " | ".join(str(total[x, y]) for y in LABELS)
        values = " | ".join(f"{v:.2%}" for v in scores[x])
        print(f"| {x} | {counts} | {values} |")
    print(
        "\n| Slice | N | Accuracy | Macro P | Macro R | Macro F1 | Unknown rate | Conflict P | Conflict R | Conflict F1 |"
    )
    print("| --- |" + " ---: |" * 9)
    for name, matrix in sorted(groups.items()):
        s = metrics(matrix)
        values = (s["accuracy"], *s["macro"], s["unknown_rate"], *s["conflict"])
        print(
            f"| {name} | {sum(matrix.values())} | " + " | ".join(f"{v:.2%}" for v in values) + " |"
        )
    print(
        "\n| Changed field | Conflicts | Detected | Predicted match | Predicted unknown | Recall |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    fields = defaultdict(Counter)
    for row in rows:
        if row["expected"] == "conflict":
            fields[row["changed"]][row["predicted"]] += 1
    for name, c in sorted(fields.items()):
        n = sum(c.values())
        print(
            f"| {name} | {n} | {c['conflict']} | {c['match']} | {c['unknown']} | {c['conflict'] / n:.2%} |"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "holdout", "all"), default="dev")
    parser.add_argument("--errors", type=Path, help="Write incorrect decisions and evidence as CSV")
    parser.add_argument("--timing", action="store_true", help="Include single-pass throughput")
    args = parser.parse_args()
    source = ROOT / "pairs.csv"
    with source.open(encoding="utf-8", newline="") as stream:
        rows = [
            r for r in csv.DictReader(stream) if args.split == "all" or r["split"] == args.split
        ]
    start = perf_counter()
    scored = list(predict(rows))
    elapsed = perf_counter() - start
    print(f"## {args.split} ({len(scored):,} pairs)\n")
    table(scored)
    if args.timing:
        print(
            f"\n{len(scored) / elapsed:,.0f} pairs/s including evidence formatting ({elapsed:.3f} s)"
        )
    if args.errors:
        if args.errors.resolve() == source.resolve():
            parser.error("Choose a different file for errors")
        with args.errors.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(scored[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(r for r in scored if r["expected"] != r["predicted"])


if __name__ == "__main__":
    main()
