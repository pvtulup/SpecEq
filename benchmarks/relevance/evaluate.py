"""Evaluate the fixed search pools. Only queries and titles go into SpecEq."""

import csv
from collections import Counter, defaultdict
from pathlib import Path

from speceq import filter_results, rerank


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


def evaluate(groups):
    counts = Counter()
    for query, titles, positives in groups:
        counts["queries"] += 1
        counts["relevant"] += len(positives)
        counts["irrelevant"] += len(titles) - len(positives)
        for mode in ("safe", "strict"):
            kept = filter_results(query, titles, mode=mode, return_indices=True)
            removed = set(range(len(titles))).difference(kept)
            counts[mode + "_lost"] += len(removed & positives)
            counts[mode + "_removed"] += len(removed - positives)
        order = rerank(query, titles, return_indices=True)
        counts["before"] += len(positives.intersection(range(3))) / len(positives)
        counts["after"] += len(positives.intersection(order[:3])) / len(positives)
    return counts


def report(language, counts):
    fields = [language, str(counts["queries"])]
    for mode in ("safe", "strict"):
        fields.append(f"{counts[mode + '_lost']}/{counts['relevant']}")
        fields.append(f"{counts[mode + '_removed']}/{counts['irrelevant']}")
    fields.extend(f"{counts[k] / counts['queries']:.1%}" for k in ("before", "after"))
    print("| " + " | ".join(fields) + " |")


if __name__ == "__main__":
    total = Counter()
    print(
        "| Language | Queries | Safe lost | Safe removed | Strict lost | Strict removed | Before @3 | After @3 |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for path in sorted(Path(__file__).parent.glob("*.csv")):
        scores = evaluate(pools(path))
        report(path.stem, scores)
        total.update(scores)
    report("All", total)
