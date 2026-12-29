"""Lightweight tests without benchmark data or saved models."""

import numpy as np

from benchmarks.ml.wdc_search import blocks, identifiers, models


def test_code_spelling_and_direction():
    a = identifiers(("RX-7800 red", ""))
    b = identifiers(("GPU RX7800", "RX 7800"))
    assert models(a, b) == models(b, a)
    assert models(a, b)[:2] == [6, 6]
    c = identifiers(("GPU RX7900", ""))
    assert models(a, c)[:2] == [0, 0]
    assert models(a, c)[4:6] == [6, 6]


def test_no_category_or_pair_frequency_leakage():
    a = ("SSD P100", "")
    b = ("SSD P200", "")
    c = ("Mouse MX2", "")
    pairs = [(a, b), (b, c), (c, a)]
    keys = ["length", "parts", "codes", "catalog"]
    features = blocks(pairs, keys)
    np.testing.assert_array_equal(features, blocks([(y, x) for x, y in pairs], keys))
    np.testing.assert_array_equal(features, blocks(pairs + [(a, b)] * 10, keys)[:3])
    np.testing.assert_array_equal(features[:1, :-5], blocks([(a, b)], keys[:-1]))


def test_missing_text():
    empty = ("", None)
    result = blocks([(empty, empty)], ["length", "parts", "codes", "catalog"])
    assert result.shape == (1, 29)
    assert not result.any()
