"""Exercise calibration and rejection independently of the catalog files."""

import numpy as np

from benchmarks.ml.wdc_no_match import (
    calibrate,
    card_evidence,
    conservative,
    decisions,
    draw,
    logits,
    probabilities,
)


def test_card_evidence_and_permutation():
    ids = np.array([[0, 1], [0, 2], [2, 1]])
    p = np.array([0.7, 0.7, 0.2])
    x = card_evidence(4, ids, p)
    np.testing.assert_allclose(x, card_evidence(4, ids[::-1, ::-1], p[::-1]))
    np.testing.assert_allclose(x[0], [logits(0.7), 0.7, 0])
    np.testing.assert_allclose(x[3], [logits(0), 0, 0])


def test_no_match_blocks_edges_at_either_end():
    d = {"labels": np.array([0, 0, 1]), "ids": np.array([[0, 1], [2, 1]])}
    p = np.array([0.8, 0.99])
    row = decisions(d, p, 0.5, np.array([0.0, 0.0, 0.9]))
    assert row["tp"] == 1 and row["wrong"] == 0
    assert decisions(d, p, 0.5, np.ones(3))["tp"] == 0


def test_probabilities_do_not_require_labels():
    d = {"labels": np.array([0, 0, 1]), "ids": np.array([[0, 1], [2, 1]])}
    p = np.array([0.9, 0.05])
    cal = calibrate([(d, p)])
    q, no = probabilities(cal, 4, d["ids"], p)
    assert q[0] > q[1] and no[3] == 1
    assert no[2] > no[0]
    q, no = probabilities(cal, 3, np.empty((0, 2), dtype=int), np.array([]))
    assert q.size == 0 and np.all(no == 1)


def test_mass_budget_preserves_ranking():
    q, no = conservative(np.array([0.8, 0.3]), np.array([0.1, 0.2, 0.3]))
    assert q[0] > q[1] and q.sum() <= 3 / 21 + 1e-8
    assert no[0] < no[1] < no[2] and (1 - no).sum() <= 6 / 21 + 1e-8


def test_sparse_draw():
    groups = {i: [(i, j) for j in range(5)] for i in range(100)}
    cards, y = draw(groups, 0.95, 42)
    assert len(set(y)) == 100 and len(set(cards)) == len(cards)
    assert sum(y.count(i) == 1 for i in groups) == 95
