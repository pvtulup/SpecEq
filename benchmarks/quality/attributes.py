"""Score only the separate blind attribute review. No access to pairs.csv."""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

from speceq import compare

SOURCE = Path(__file__).with_suffix(".csv")


def score(row):
    result = compare(row["query"], row["title"])
    check = next((c for c in result.checks if c.attribute == row["field"]), None)
    return {
        **row,
        "decision": result.status,
        "field_status": check.status if check else "unknown",
        "field_checked": check is not None,
        "checks": " ".join(f"{c.attribute}={c.status}" for c in result.checks),
    }


def report(name, rows, key):
    matrix = Counter((r["expected"], r[key]) for r in rows)
    hit = matrix["conflict", "conflict"]
    false = matrix["match", "conflict"] + matrix["unknown", "conflict"]
    missed = matrix["conflict", "match"] + matrix["conflict", "unknown"]
    accepted = matrix["unknown", "match"] + matrix["conflict", "match"]
    abstained = matrix["match", "unknown"] + matrix["conflict", "unknown"]
    correct = sum(n for (a, b), n in matrix.items() if a == b)
    print(
        f"| {name} | {len(rows)} | {correct / len(rows):.1%} | {hit}/{hit + false} | "
        f"{hit}/{hit + missed} | {false} | {accepted} | {abstained} |"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--errors", action="store_true", help="Print all errors as CSV to stdout")
    parser.add_argument(
        "--fresh", action="store_true", help="Score the separate 150-pair follow-up"
    )
    args = parser.parse_args()
    source = SOURCE.with_name("attributes_fresh.csv") if args.fresh else SOURCE
    with source.open(encoding="utf-8", newline="") as stream:
        rows = [score(row) for row in csv.DictReader(stream)]
    if args.errors:
        sys.stdout.reconfigure(encoding="utf-8")

        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            r for r in rows if r["expected"] != r["decision"] or r["expected"] != r["field_status"]
        )
        return

    for key in ("decision", "field_status"):
        print(f"## {key}\n")
        print(
            "| Slice | N | Accuracy | Conflict precision | Conflict recall | False conflicts | False matches | Missed evidence |"
        )
        print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        report("All", rows, key)
        for group in ("field", "language"):
            for name in sorted({r[group] for r in rows}):
                report(name, [r for r in rows if r[group] == name], key)
        print()


if __name__ == "__main__":
    main()
