"""Run with the optional ML dependencies."""

import pytest

from benchmarks.ml.catalog_context import CatalogContext


def test_mutual_winner_and_rival():
    a = ["Acme AX12 red", "Acme AX12 blue"]
    b = ["Acme AX12 red", "Acme AX99 black", "Acme AX12 blue"]
    idx = CatalogContext(a, b)
    row = idx.features(0, 0)
    assert row["mutual.best"] == row["mutual.rr_min"] == 1
    assert row["competition.margin_min"] > 0
    assert row["local.jaccard"] == pytest.approx(1)
    assert row == CatalogContext(b, a).features(0, 0)
    rival = idx.features(1, 0)
    assert rival["competition.margin_max"] < 0
    assert rival["mutual.best"] == 0
    assert rival == CatalogContext(b, a).features(0, 1)


def test_ties_and_disjoint_titles():
    idx = CatalogContext(["SSD"], ["SSD", "SSD", "HDD"])
    assert idx.features(0, 0) == idx.features(0, 1)
    row = idx.features(0, 0)
    assert not row["mutual.best"]
    assert row["competition.margin_min"] == 0
    assert row["competition.near_max"] == 2
    assert idx.features(0, 2)["mutual.rr_max"] == 0
    assert not CatalogContext([""], [""]).features(0, 0)["mutual.best"]


def test_one_catalog_has_no_self_match():
    index = CatalogContext(["RAM DDR4 8GB", "DDR4 8GB RAM", "RAM DDR4 16GB"])
    assert index.features(0, 1) == index.features(1, 0)
    assert index.features(0, 1)["mutual.best"] == 1
    assert all(i not in neighbors for i, neighbors in enumerate(index.top))
    with pytest.raises(ValueError):
        index.features(0, 0)
    with pytest.raises(IndexError):
        index.features(-1, 0)


def test_local_frequency_downweights_common_terms():
    idx = CatalogContext(["SSD XL", "SSD XL", "SSD blue", "SSD black"])
    assert idx.local[0]["ssd"] == 1
    assert idx.local[0]["xl"] > 1


def test_boundary_ties_do_not_depend_on_row_order():
    idx = CatalogContext(["SSD XL"], ["SSD XL", "SSD", "SSD"], k=2)
    assert len(idx.top[0]) == 1
    assert idx.features(0, 1) == idx.features(0, 2)
