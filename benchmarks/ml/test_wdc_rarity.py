"""Run with the optional ML dependencies."""

import numpy as np

from benchmarks.ml.wdc_mining import hard_negative_weights
from benchmarks.ml.wdc_rarity import evidence, extract, fit, prepare, rarity


def test_idf_counts_documents_and_caps_unknown_tokens():
    weights, fallback = fit(["SSD ssd 1tb", "SSD 2tb"])
    assert weights["ssd"] == 1
    assert weights["1tb"] == weights["2tb"] == fallback > 1
    a = prepare(("SSD ZX123", ""), lambda t: weights.get(t, fallback))
    assert a[0]["zx123"] == fallback
    assert "zx123" not in weights


def test_weighted_title_overlap_is_symmetric():
    pairs = [(("Mouse MX12", ""), ("Mouse MX12 Black", "")), (("", None), ("", None))]
    result = extract(pairs, len, (rarity, evidence))
    np.testing.assert_array_equal(
        result, extract([pair[::-1] for pair in pairs], len, (rarity, evidence))
    )
    np.testing.assert_allclose(result[0, :5], [9 / 14, 1, 5, 4, 0])
    assert not result[1].any()


def test_explain_title_differences_before_counting_code_conflicts():
    a = prepare(("Камера AX10", ""), len)
    b = prepare(("Камера AX11", ""), len)
    assert evidence(a, b) == (0, 1, 1, 4, 0)
    c = prepare(("Камера AX11", "Также AX10"), len)
    assert evidence(a, c) == (1, 0, 0, 0, 0)


def test_mining_default_keeps_positives_and_doubles_hardest_negative():
    scores = np.array([-1, *np.linspace(0, 1, 10)])
    np.testing.assert_array_equal(hard_negative_weights(scores), [1] * 10 + [2])
