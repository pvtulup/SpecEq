"""Check the published search pools and scoring with installed wheels too."""

import runpy
from pathlib import Path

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
    assert scores["before"] / scores["queries"] == pytest.approx(0.75)
    assert scores["after"] / scores["queries"] == 1
