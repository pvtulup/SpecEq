"""Check both independent programs against the design and the blind sample."""

import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent


def read(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    result = {r["id"]: r for r in rows}
    assert len(result) == len(rows)
    return result


def main():
    design, blind, a, b, sample, review = map(
        read, ["design.csv", "blind.csv", "a.csv", "b.csv", "sample.csv", "review.csv"]
    )
    assert len(design) == 40000 and design.keys() == blind.keys() == a.keys() == b.keys()
    assert len(review) == 200 and review.keys() == sample.keys()
    rows = []
    for key, item in design.items():
        plan = item.pop("plan")
        label = a[key]["label"]
        assert label == b[key]["label"] == plan, key
        if key in review:
            assert sample[key] == blind[key] and review[key]["label"] == label, key
        rows.append(item | blind[key] | {"label": label})
    rows.sort(key=lambda r: (r["pool"], int(r["rank"])))
    print(
        Counter(r["label"] for r in rows),
        sum(r["lang"] != r["title_lang"] for r in rows),
        "cross-language",
    )
    with (ROOT / "pairs.csv").open("w", encoding="utf8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


if __name__ == "__main__":
    main()
