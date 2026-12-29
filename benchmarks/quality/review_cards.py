"""Evaluate the designated field of each independently annotated card."""

import csv
from collections import Counter
from pathlib import Path

from speceq import validate


def review(filename):
    path = Path(__file__).with_name(filename)
    print(filename)
    labels = path.with_suffix(".labels").read_text().split()
    counts = Counter()
    with path.open(encoding="utf-8") as file:
        for record, label in zip(csv.DictReader(file, delimiter="|"), labels, strict=True):
            if label == "U":
                print(record["id"], "excluded: annotation disagreement")
                continue
            key, value = record["field"], record["value"]
            card = {"title": record["title"], "description": record["description"]}
            if key in {"brand", "sku", "gtin", "mpn", "model"}:
                card[key] = value
            else:
                card["attributes"] = {key: value}
            report = validate(card, required=[key])
            actual = next(
                (
                    code
                    for code, issue in (
                        ("I", "invalid"),
                        ("C", "conflicts"),
                        ("M", "missing"),
                        ("A", "ambiguous"),
                    )
                    if key in report[issue]
                ),
                "N",
            )
            counts[label, actual] += 1
            if label != actual:
                print(record["id"], key, label, actual, report["conflicts"])
    print(sorted(counts.items()))


if __name__ == "__main__":
    review("cards.psv")
    review("holdout.psv")
