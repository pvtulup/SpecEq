"""Pin corpus structure independently of the current rule accuracy."""

import csv
import runpy
from collections import Counter
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "quality"
generate = runpy.run_path(str(ROOT / "generate.py"))
evaluate = runpy.run_path(str(ROOT / "evaluate.py"))


def test_frozen_corpus():
    with (ROOT / "pairs.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [tuple(r.values()) for r in rows] == list(generate["rows"]())
    assert len(rows) == len({r["id"] for r in rows}) == 5000
    assert len({(r["query"], r["title"]) for r in rows}) == 5000
    assert len({r["query"] for r in rows}) == 1000
    assert all(r["query"] != r["title"] for r in rows)
    families = {}
    for split, n in (("dev", 4000), ("holdout", 1000)):
        part = [r for r in rows if r["split"] == split]
        families[split] = {r["family"] for r in part}
        assert len(families[split]) == n // 100
        assert len(part) == n
        assert sum(r["language"] != r["title_language"] for r in part) == n // 5
        counts = Counter((r["language"], r["category"]) for r in part)
        assert len(counts) == 50 and set(counts.values()) == {n // 50}
    assert families["dev"].isdisjoint(families["holdout"])
    for _, group in groupby(rows, itemgetter("query")):
        batch = list(group)
        assert Counter(r["expected"] for r in batch) == {"match": 2, "conflict": 2, "unknown": 1}
        for r in batch:
            assert (r["changed"] == "") == (r["expected"] == "match")
            if r["changed"]:
                assert r["changed"] in r["fields"].split("+")


def test_reference_labels():
    label = generate["label"]
    query = {"color": "blue", "ram": 8}
    assert label(query, {**query, "ssd": 512}) == ("match", "")
    assert label(query, {"ram": 8}) == ("unknown", "color")
    assert label(query, {"ram": 16}) == ("conflict", "ram")


def test_metrics_include_abstentions():
    m = Counter(
        {
            ("match", "match"): 2,
            ("match", "conflict"): 1,
            ("conflict", "conflict"): 1,
            ("conflict", "unknown"): 2,
            ("unknown", "unknown"): 1,
        }
    )
    scores = evaluate["metrics"](m)
    assert scores["conflict"] == pytest.approx((1 / 2, 1 / 3, 2 / 5))
    assert scores["macro"] == pytest.approx(
        ((1 + 1 / 2 + 1 / 3) / 3, 2 / 3, (4 / 5 + 2 / 5 + 1 / 2) / 3)
    )
    assert scores["accuracy"] == pytest.approx(4 / 7)
    assert scores["unknown_rate"] == pytest.approx(3 / 7)
    assert evaluate["metrics"](Counter({("match", "match"): 1}))["conflict"] == (0, 0, 0)
    with pytest.raises(ValueError):
        evaluate["metrics"](Counter())


def test_predictions_ignore_labels():
    rows = [
        dict(query="SSD 1 TB", title=t, expected="unknown")
        for t in ("SSD 1000 GB", "SSD 512 GB", "SSD")
    ]
    assert [r["predicted"] for r in evaluate["predict"](rows)] == ["match", "conflict", "unknown"]


def test_development_decisions():
    # Keep held-out families out of CI until the independent evaluation.
    with (ROOT / "pairs.csv").open(encoding="utf-8", newline="") as stream:
        dev = (row for row in csv.DictReader(stream) if row["split"] == "dev")
        errors = [
            (r["id"], r["expected"], r["predicted"], r["checks"])
            for r in evaluate["predict"](dev)
            if r["expected"] != r["predicted"]
        ]
    assert not errors, f"{len(errors)} development regressions: {errors[:10]}"
