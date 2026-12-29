"""Graph scoring, sparse linkage and entity holdout checks."""

from itertools import combinations

import pytest

from benchmarks.ml.catalog_context import CatalogContext
from benchmarks.ml.product_graph import ProductGraph, duplicate_groups
from benchmarks.ml.wdc_groups import split


def test_bridges_are_symmetric_and_exclude_endpoints():
    graph = ProductGraph(CatalogContext(["SSD 1TB", "SSD 1TB", "SSD 1TB", ""]))
    row = graph.features(0, 1)
    assert row == graph.features(1, 0)
    assert row["graph.common"] == row["group.common"] == 1
    assert row["graph.weighted_overlap"] == row["group.coverage"] == 1
    assert graph.features(0, 3)["graph.bridge"] == 0
    assert ProductGraph(CatalogContext(["SSD", "SSD"])).features(0, 1)["graph.common"] == 0
    with pytest.raises(ValueError):
        ProductGraph(CatalogContext(["SSD"], ["SSD"]))


def test_chain_does_not_imply_clique():
    scores = {(1, 0): 0.99, (1, 2): 0.93}
    assert duplicate_groups(4, scores, 0.8, linkage="single") == [(0, 1, 2), (3,)]
    for mode in ("average", "complete"):
        assert duplicate_groups(3, scores, 0.8, linkage=mode) == [(0, 1), (2,)]
    scores[0, 2] = 0.70
    assert duplicate_groups(3, scores, 0.8) == [(0, 1, 2)]
    assert duplicate_groups(3, scores, 0.8, linkage="complete") == [(0, 1), (2,)]
    for mode in ("average", "single", "complete"):
        assert duplicate_groups(3, scores, 0.8, linkage=mode, conflicts=[(2, 0)]) == [(0, 1), (2,)]


def test_mean_is_weighted_by_group_size():
    scores = {(0, 1): 1.0, (0, 2): 0.96, (1, 2): 0.96, (0, 3): 0.78, (1, 3): 0.78, (2, 3): 0.83}
    assert duplicate_groups(4, scores, 0.8, linkage="average") == [(0, 1, 2), (3,)]
    assert duplicate_groups(4, scores, 0.79, linkage="average") == [(0, 1, 2, 3)]


def test_linkage_rejects_bad_scores():
    for scores in ({(0, 0): 1}, {(0, 2): 0.5}, {(0, 1): float("nan")}, {(0, 1): 0.5, (1, 0): 0.6}):
        with pytest.raises(ValueError):
            duplicate_groups(2, scores, 0.5)


def test_disjoint_holdout():
    rows = []
    for a, b in combinations(range(10), 2):
        row = {}
        for i, s in ((a, "left"), (b, "right")):
            row.update(
                {
                    f"id_{s}": i,
                    f"cluster_id_{s}": i,
                    f"title_{s}": str(i),
                    f"description_{s}": "",
                    f"brand_{s}": "",
                }
            )
        rows.append(row)
    visited = []
    for fold in range(5):
        keep, _, held = split(rows, fold)
        visited.extend(held)
        assert not {
            rows[i][f"cluster_id_{s}"] for i in keep for s in ("left", "right")
        }.intersection(held)
    assert sorted(visited) == list(range(10))
