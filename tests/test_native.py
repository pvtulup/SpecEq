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


def test_tokens_and_compact_form(monkeypatch):
    from speceq._rules import parsing as rules

    titles = [
        "iphone15 8/256гб 1,25 кг 3.4.5 xyz",
        "ё: 12, 0.000001 +42v",
        "телевизор 50″ 3840×2160",
        "straße １.５ 123 ıİK",
        "emoji 📱 \ud800",
    ]
    assert rules.tokenize is not None
    assert rules.tokenize(titles[0]) is not None
    got = [rules._tokenize(t) for t in titles]
    monkeypatch.setattr(rules, "tokenize", None)
    assert got == [rules._tokenize(t) for t in titles]


def test_native_amounts_preserve_precision_units_and_sources(monkeypatch):
    from speceq import _quantities as q

    titles = [
        "SSD 001.250000 TB 512 ГБ",
        "999999999.999999 MW 0,000001 mW 10 мВт 2 МВт",
        "1,5 кг 000.0000 L 12.30 inch 250мл",
        "x12kg test -5 g 2.3.4kg 1234567890Hz 1.1234567Hz",
    ]
    assert q._scan is not None
    assert all(q._scan(title) is not None for title in titles)
    titles.extend(f"item 23.001 {key}" for key in q.BUILTIN.lookup)
    titles.extend(
        [
            "1kg\u0345",
            "1kg\u0363",
            "\ud800 2 kg",
            "1 ５ kg",
            "8 GB RAM 128 GB",
            "8/256GB",
            "205/55 R16",
            "5W-30",
            "6 × 500ml",
            "10 cm x 15 cm",
            "100x200x5mm",
            "1kg x 3",
            "1 kg 5 шт",
            "от 5 до 10 кг",
            "1 kg or 2 kg",
            ">=1.5L",
            "2024,55 inch",
        ]
    )
    accelerated = [q.extract_quantities(t) for t in titles]
    monkeypatch.setattr(q, "_scan", None)
    assert accelerated == [q.extract_quantities(t) for t in titles]


def test_context_measure_filter(monkeypatch):
    from speceq._rules import parsing as rules

    titles = [
        "iphone 15 128",
        "8/64",
        "8 gb, 256 gb ssd",
        "16+512gb",
        "phone 8 1000 gb",
        "ноутбук 8 2048 гб",
        "cable 9-12v",
        "220/240 в",
        "ddr4 16",
        "ssd 512",
        "hdd 1 tb",
        "geforce 4060 8gb",
        "tea 500g",
    ]
    assert rules._measure_candidates is not None
    got = [rules._extract_measures(t) for t in titles]
    monkeypatch.setattr(rules, "_measure_candidates", None)
    assert got == [rules._extract_measures(t) for t in titles]


def test_native_normalization_matches_python(monkeypatch):
    from speceq import normalization as n

    titles = [
        "самсунг галакси с23 ультра белый 00128 гб",
        "айфон15 про макс 1,5 тб navy blue",
        "rtx4060 008.00GB чёрный",
        "руддщ фззду sаmsung",
        "1,5 кВт 230 В",
        "32,5 дюймов",
        "ssd 1000 GB",
    ]
    assert n._normalize is not None
    assert all(n._normalize(t) is not None for t in titles)
    titles.extend(["5W-30", "черн. 10x20x3 мм", "8 / 256 GB", "１公斤", "\ud800", "cafe\u0301"])
    results = [n.normalize(t) for t in titles]
    monkeypatch.setattr(n, "_normalize", None)
    assert results == [n.normalize(t) for t in titles]
    assert results[4] == "1,5 кВт 230 В"


def test_native_codes_match_python(monkeypatch):
    from speceq._rules import parsing as rules

    titles = [
        "bosch кт 0123 ао-456",
        "wr 1234 lb5 № 99001",
        "ab 1234 cd 5",
        "до 4096 under 1024 2035 2036 8/256gb 120hz",
        "ssd sn850x-2tb 120 мм a4tech",
        "iphone 15 pro 128gb",
        "rx 6700 xt",
    ]
    assert rules._code_scanner is not None
    assert all(rules._code_scanner(t) is not None for t in titles)
    titles.extend(["１２３４ ab-55", "nr 15 \ud800"])
    codes = [rules._extract_codes(t) for t in titles]
    monkeypatch.setattr(rules, "_code_scanner", None)
    assert codes == [rules._extract_codes(t) for t in titles]
