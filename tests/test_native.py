"""Verify the optional scanner against the Python rules, including evidence order."""

import pytest

from speceq import _attributes, _native, compare_many, compare_products, parse, parsing
from speceq._rules import series
from speceq.cache import clear_parse_cache

pytestmark = pytest.mark.skipif(_native._backend is None, reason="optional Rust extension")


def test_native_pattern_order_and_unicode_fallback():
    candidates = _native.prefilter([r"\bwatch\b", "redmi", r"rtx(?= 4060)", "watch"])
    assert candidates is not None
    assert candidates("Redmi Watch 3") == [0, 1, 2, 3]
    assert candidates("other") == [2]
    for unusual in ("ı", "İ", "\x1c", "１２", "\ud800"):
        assert candidates(unusual) == [0, 1, 2, 3]


def test_native_results_equal_python(monkeypatch):
    titles = [
        "Redmi Watch 3 Lite",
        "iPhone 15 Pro Max 128 GB Black",
        "Case for iPhone 15 red",
        "Monitor 23.8 inch white",
        "Coffee sugar-free decaf 250 g",
        "EU42 synthetic leather navy blue Grade A",
        "Чехол для айфон 15 чёрный",
        "Кофе без кофеина 1 кг",
        "GeForce RTX 4060 Ti 8 GB",
        "MacBook Air 13 M2",
        "aırpods pro 2",
        "ſpeedway 4",
        "RTX ４０６０",
        "Bambu Lab A1 mini combo",
        "Xiaomi 14 📱",
        "unknown \ud800",
    ]

    def snapshot():
        clear_parse_cache()
        return (
            [parse(t) for t in titles],
            list(compare_many("iPhone 15", titles)),
            [compare_products(a, b) for a, b in zip(titles, titles[::-1], strict=True)],
            [series._series_sig(t.lower()) for t in titles],
        )

    assert _attributes._candidates and parsing._category_filter and series._series_filter()
    accelerated = snapshot()
    monkeypatch.setattr(_attributes, "_candidates", None)
    monkeypatch.setattr(parsing, "_category_filter", None)
    monkeypatch.setattr(series, "_series_filter", lambda: None)
    assert accelerated == snapshot()
