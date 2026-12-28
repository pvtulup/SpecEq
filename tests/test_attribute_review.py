"""Keep the independent review separate from the reserved quality split."""

import csv
import runpy
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "quality"


@pytest.mark.parametrize(
    ("file", "per_cell"), [("attributes.csv", 20), ("attributes_fresh.csv", 10)]
)
def test_blind_panel_and_majority(file, per_cell):
    with (ROOT / file).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len({r["id"] for r in rows}) == len(rows) == 15 * per_cell
    assert len({(r["query"], r["title"]) for r in rows}) == len(rows)
    assert Counter((r["language"], r["field"]) for r in rows) == {
        (lang, field): per_cell
        for lang in ("en", "ru", "de", "es", "pl")
        for field in ("diagonal", "color", "condition")
    }
    for row in rows:
        a, b, c = (row["review_" + k] for k in "abc")
        assert bool(c) == (a != b)
        votes = [a, b] + ([c] if c else [])
        assert set(votes) <= {"match", "conflict", "unknown"}
        assert votes.count(row["expected"]) >= 2


def test_attribute_scoring_uses_only_query_and_title():
    score = runpy.run_path(str(ROOT / "attributes.py"))["score"]
    row = {"query": "black bag", "title": "white bag", "field": "condition"}
    for label in ("match", "conflict", "unknown"):
        result = score({**row, "expected": label})
        assert result["decision"] == "conflict"
        assert not result["field_checked"]
        assert result["field_status"] == "unknown"


def test_follow_up_is_disjoint():
    def pairs(file):
        with (ROOT / file).open(encoding="utf-8", newline="") as stream:
            return {(r["query"].casefold(), r["title"].casefold()) for r in csv.DictReader(stream)}

    assert pairs("attributes.csv").isdisjoint(pairs("attributes_fresh.csv"))
