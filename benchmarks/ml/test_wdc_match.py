from types import SimpleNamespace

import numpy as np

from benchmarks.ml import wdc_match as m
from benchmarks.ml.wdc_residual import outcomes


def test_default_does_not_run_optional_retrieval(monkeypatch):
    def fail(*args):
        raise AssertionError("expanded retrieval should be disabled")

    index = SimpleNamespace(top=[{1: 0.9}, {0: 0.9}, {}])
    monkeypatch.setattr(m, "extra_edges", fail)
    assert m.candidates([], index) == ([(0, 1)], 1)
    monkeypatch.setattr(m, "extra_edges", lambda *_: {(0, 1), (1, 2), (0, 2)})
    assert m.candidates([], index, expand=True) == ([(0, 1), (0, 2), (1, 2)], 1)


def test_pruning_preserves_linkage_and_pair_order():
    rng = np.random.default_rng(42)
    for n in (2, 7, 30):
        ids = np.column_stack(np.triu_indices(n, 1))
        d = dict(labels=range(n), ids=ids)
        for s in (np.zeros(len(ids)), rng.random(len(ids)) ** 6, np.full(len(ids), 0.24)):
            np.testing.assert_array_equal(m.linked_pairs(n, ids, s), ids[outcomes(d, s, 0.24)])


def test_empty_catalog_needs_no_models():
    for cards in ([], [{"title": "test"}]):
        assert m.match_catalog(cards, None, None, None).shape == (0, 2)


def test_packaged_inference_matches_experimental_pipeline():
    from benchmarks.ml.wdc_groups import augment
    from benchmarks.ml.wdc_local import scores
    from benchmarks.ml.wdc_recall import penalize_rivals
    from benchmarks.ml.wdc_residual import features
    from benchmarks.ml.wdc_search import predict
    from speceq._ml.context import CatalogContext
    from speceq._ml.engine import adaptive, residual
    from speceq._ml.matcher import _load, _matrix, match

    cols, first, second = _load()
    titles = [f"camera kit lens 50mm model B{i:04}" for i in range(10)]
    cards = [dict(title=t, brand="", description="") for t in titles + titles[:2]]
    index = CatalogContext([card["title"] for card in cards])
    n = len(cards)
    for expand in (False, True):
        pairs, start = m.candidates(cards, index, expand=expand)
        ids = np.asarray(pairs)
        raw = _matrix(cards, pairs, cols, 1)
        x = augment(raw, [(card["title"], "") for card in cards], pairs, index)
        d = dict(labels=range(n), ids=ids, x=x)
        p = predict(first, x)
        expected = features(d, p, cols)
        np.testing.assert_array_equal(residual(n, ids, x, p, cols), expected)
        d["clean"] = predict(second, expected)
        np.testing.assert_allclose(
            adaptive(n, ids, x, d["clean"], cols),
            penalize_rivals(n, ids, scores(d, cols, "adaptive")),
            atol=1e-12,
        )
        assert [list(pair) for pair in match(cards, expand, 1)] == m.classify(
            n, ids, x, start, (first, second), cols
        ).tolist()
