"""Check the published search pools and scoring with installed wheels too."""

import csv
import io
import runpy
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "relevance"
benchmark = runpy.run_path(str(ROOT / "evaluate.py"))


def test_search_pools():
    files = sorted(ROOT.glob("*.csv"))
    assert [f.stem for f in files] == ["de", "en", "es", "pl", "ru"]
    for path in files:
        groups = list(benchmark["pools"](path))
        assert len({q for q, _, _ in groups}) == len(groups) == 12
        assert all(len(titles) == 8 for _, titles, _ in groups)
        scores = benchmark["evaluate"](groups)
        assert scores["relevant"] == 37
        assert scores["irrelevant"] == 59
        assert scores["safe_lost"] <= scores["strict_lost"]
        assert scores["safe_removed"] <= scores["strict_removed"]


def test_relevance_metrics():
    groups = [
        ("SSD 256 GB", ["SSD 128 GB", "SSD", "SSD 512 GB", "SSD 256 GB"], {1, 3}),
        ("SSD 256 GB", ["SSD 256 GB", "SSD 128 GB"], {0}),
    ]
    scores = benchmark["evaluate"](groups)
    assert scores["safe_lost"] == 0
    assert scores["strict_lost"] == 1
    assert scores["safe_removed"] == scores["strict_removed"] == 3
    assert scores["before", "Recall@3"] / scores["queries"] == pytest.approx(0.75)
    assert scores["after", "Recall@3"] / scores["queries"] == 1


def test_binary_ranking_metrics():
    rank = benchmark["ranking"]
    scores = rank(range(7), {1, 3, 5})
    assert scores == pytest.approx(
        {
            "Precision@3": 1 / 3,
            "Recall@3": 1 / 3,
            "Recall@5": 2 / 3,
            "MRR": 0.5,
            "NDCG@5": (0.630929754 + 0.430676558) / (1 + 0.630929754 + 0.5),
        }
    )
    assert rank(range(6), {5})["MRR"] == pytest.approx(1 / 6)
    assert rank(range(6), {5})["NDCG@5"] == 0
    assert rank(range(2), {0})["Precision@3"] == pytest.approx(1 / 3)
    assert rank(range(6), set(range(6)))["NDCG@5"] == 1


def test_new_pools_are_disjoint():
    files = sorted((ROOT / "v2").glob("*.csv"))
    assert [f.stem for f in files] == ["de", "en", "es", "pl", "ru"]
    queries, titles = set(), set()
    for path in files:
        groups = list(benchmark["pools"](path))
        assert len(groups) == 100
        assert benchmark["evaluate"](groups)["safe_lost"] == 0
        assert sum(len(hits) for _, _, hits in groups) == 350
        for query, items, hits in groups:
            assert len(items) == 10 and 2 <= len(hits) <= 5
            queries.add(query.casefold())
            titles.update(item.casefold() for item in items)
    assert len(queries) == 500 and len(titles) == 5000
    for path in ROOT.glob("*.csv"):
        for query, items, _ in benchmark["pools"](path):
            assert query.casefold() not in queries
            assert titles.isdisjoint(item.casefold() for item in items)


def test_blind_review_packets(tmp_path):
    review = runpy.run_path(str(ROOT / "review.py"))
    output = tmp_path / "packets"
    review["export"](output)
    with (output / "PRIVATE-key.csv").open(encoding="utf-8-sig", newline="") as stream:
        key = list(csv.DictReader(stream))
    assert len(key) == len({row["id"] for row in key}) == 1730
    for language in review["LANGUAGES"]:
        entries = [row for row in key if row["language"] == language]
        groups = Counter(
            row["intent"].rsplit("_", 1)[0] for row in entries if row["version"] == "v2"
        )
        assert len(groups) == 25 and set(groups.values()) == {10}
        assert sum(row["version"] == "v1" for row in entries) == 96
        with ZipFile(output / f"{language}.zip") as packet:
            assert set(packet.namelist()) == {"instructions.txt", f"{language}.csv"}
            data = packet.read(f"{language}.csv").decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(data)))
        assert len(rows) == 346
        assert {r["id"] for r in rows} == {r["id"] for r in entries}
        assert set(rows[0]) == {"id", "query", "title", "catalog_fact", "decision", "note"}
        assert all(not r["decision"] and not r["note"] for r in rows)
