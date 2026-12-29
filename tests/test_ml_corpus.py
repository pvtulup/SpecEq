import csv
from collections import Counter
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).parents[1] / "benchmarks" / "ml" / "multilingual"


def test_multilingual_corpus():
    with (ROOT / "pairs.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert Counter(r["split"] for r in rows) == {"train": 24000, "dev": 8000, "test": 8000}
    assert Counter(r["lang"] for r in rows) == dict.fromkeys(["en", "ru", "es", "pl", "de"], 8000)
    assert Counter(r["label"] for r in rows) == {"yes": 12055, "no": 19887, "unsure": 8058}
    assert len({r["query"].casefold() for r in rows}) == 4000
    assert len({(r["query"].casefold(), r["title"].casefold()) for r in rows}) == 40000
    seen = {}
    families = {}
    for r in rows:
        assert families.setdefault(r["family"], r["split"]) == r["split"]
        for key in ("query", "title"):
            text = " ".join(r[key].casefold().split())
            assert seen.setdefault(text, r["split"]) == r["split"]
    assert len(families) == 20
    assert len({r["pool"] for r in rows}) == 4000
    for _, group in groupby(rows, lambda r: r["pool"]):
        pool = list(group)
        assert [int(r["rank"]) for r in pool] == list(range(1, 11))
        assert len({r["query"] for r in pool}) == 1
        assert {r["label"] for r in pool} == {"yes", "no", "unsure"}
    labels = {r["id"]: r["label"] for r in rows}
    assert len(labels) == 40000
    with (ROOT / "review.csv").open(encoding="utf-8-sig", newline="") as stream:
        votes = list(csv.DictReader(stream))
    assert len(votes) == len({r["id"] for r in votes}) == 200
    assert all(labels[r["id"]] == r["label"] for r in votes)
