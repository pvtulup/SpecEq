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
    monkeypatch.setattr(parsing, "_product_parser", lambda: None)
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
        "ЧЕРН. 10x20x3 мм черн.",
        "8 / 256 / 512 GB",
        "6 × 0,5 л + 2*500ml",
        "Pixel 9 white 128GB",
        "ABC-12x30 5W-30 4x4pro",
        "10x20x30x40 mm",
        "2 X 10 cm 3 х 0.25 L",
        "черн.серый 8 / GB",
    ]
    assert n._normalize is not None
    assert all(n._normalize(t) is not None for t in titles)
    titles.extend(["１公斤", "\ud800", "cafe\u0301"])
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


@pytest.mark.parametrize(
    "query,title,rule",
    [
        ("DDR4", "DDR5", "ddr"),
        ("TV 4K", "TV 8K", "resolution"),
        ("16:9", "4:3", "ratio"),
        ("5W-30", "5W-40", "oil"),
        ("подписка 1 год", "подписка 6 месяцев", "subscription"),
        ("перчатки XL", "перчатки S", "size_token"),
        ("зарядка 2А", "зарядка 3А", "current"),
        ("RAM 2x8gb", "RAM 8gb", "ram_kit"),
        ("рубанок", "дрель", "category_requirement"),
        ("Аквафор кристалл", "Аквафор B15", "filter_cartridge"),
    ],
)
def test_rust_rule_verdict(query, title, rule):
    from speceq._rules.engine import _CONFLICT_CHECKS, _NAMES, engine
    from speceq._rules.parsing import _parse

    q, t = _parse(query), _parse(title)
    from speceq._rules.facts import available, facts

    index = _NAMES.index(rule)
    assert _CONFLICT_CHECKS[index](q, t)
    if available:
        assert engine.evaluate(facts(q), facts(t)).hit == index
        assert engine.evaluate(facts(q), facts(q)).hit is None
        return
    assert engine.plan(q.text, t.text).hit == index
    assert engine.plan(q.text, q.text).hit is None


def test_native_plan_keeps_earlier_contextual_conflict():
    from speceq._rules.engine import first_conflict_rule

    assert first_conflict_rule("iPhone 14 DDR4", "iPhone 15 DDR5") == "phone"
    assert first_conflict_rule("DDR4 TV 4K", "DDR5 TV 8K") == "ddr"


def test_parallel_blocks_match_reference(monkeypatch):
    from speceq import compare, parse_many
    from speceq._rules import engine

    titles = [
        f"  Monitor {i} DDR{4 + i % 2} {23.8 if i % 2 else 24} inch black  " for i in range(530)
    ]
    titles[255:259] = ["1 kg", "1 kg", "TV ８K", "Monitor 1/2"]
    titles += ["iPhone 15 + case", "6 × 500 ml", "test \ud800"]
    query = "Monitor 24 inch DDR4 white"
    options = dict(ignore="color", tolerance={"diagonal": 0.2}, required="diagonal")
    parallel = list(compare_many(query, titles, **options))
    assert list(parse_many(tuple(titles))) == list(map(parse, titles))
    monkeypatch.setattr(engine, "engine", None)
    assert parallel == [compare(query, title, **options) for title in titles]


def test_batch_errors_remain_lazy():
    from speceq import parse_many

    titles = ["DDR4"] * 33 + [None]
    for stream in (parse_many(titles), compare_many("DDR4", titles)):
        for _ in range(33):
            next(stream)
        with pytest.raises(TypeError):
            next(stream)


@pytest.mark.skipif(not hasattr(_native._backend, "Facts"), reason="requires native 0.5")
@pytest.mark.parametrize(
    ("rule", "query", "title"),
    [
        ("semantic", "рюкзак", "сумка"),
        ("sim", "eSIM + eSIM", "SIM + eSIM"),
        ("phone", "iPhone 14", "iPhone 15"),
        ("series", "Ryzen 5 5600", "Ryzen 5 7600"),
        ("paper", "бумага A4", "бумага A3"),
        ("model_suffix", "наушники 123 SE", "наушники 123"),
        ("slash_model", "ноутбук 8/16", "ноутбук 8/32"),
        ("tire", "205/55 R16", "205/55 R17"),
        ("tire_index", "205/55 R16 91V", "205/55 R16 94H"),
        ("diopter", "линзы -2.00", "линзы -3.50"),
        ("dimension", "ковер 160x200 см", "ковер 180x240 см"),
        ("measure", "кабель 2 м", "кабель 3 м"),
        ("context_dimension", "коврик 40x60 см", "коврик 50x70 см"),
        ("drill_bit", "сверло 5", "сверло 6 мм"),
        ("size", "куртка размер 46", "куртка размер 48"),
        ("thread", "кран 1/2", "кран 3/4 дюйм"),
        ("bike_tire", "покрышка велосипед 26x2.1", "26-2.3"),
        ("diameter", "диаметр 22 мм", "диаметр 24 мм"),
        ("wiper", "дворник 400 мм 550 мм", "дворник 400 мм 600 мм"),
        ("explicit_weight", "рис 500 г", "рис 800 г"),
        ("pack_count", "линзы 30 шт", "линзы 10 шт"),
        ("explicit_tv_diagonal", "TV 55", "TV 65"),
        ("furniture_size", "стол 120 см", "стол 150 см"),
        ("count", "абонемент 30 дней", "абонемент 60 дней"),
        ("brand", "Samsung 1234", "Bosch 1234"),
        ("same_brand_model", "Bosch WAT1234", "Bosch WAT5678"),
        ("generic_code", "ABC1234", "ABC5678"),
        ("known_brand_code", "Bosch WAT1234", "Bosch WAT5678"),
        ("shared_context_code", "деталь ABC1234", "деталь ABC5678"),
    ],
)
def test_native_context_rule(rule, query, title):
    from speceq._rules.engine import (
        _CONFLICT_CHECKS,
        _DDR_GENERATION_RX,
        _NAMES,
        _WEAR_CONTEXT_STEMS,
        engine,
    )
    from speceq._rules.facts import Tables, facts
    from speceq._rules.parsing import _parse

    # Isolate each predicate even when another rule would win on priority.
    single = type(engine)([rule], _DDR_GENERATION_RX.pattern, list(_WEAR_CONTEXT_STEMS), Tables)
    q, t = _parse(query), _parse(title)
    check = _CONFLICT_CHECKS[_NAMES.index(rule)]
    assert check(q, t)
    for a, b in [(q, t), (t, q), (q, q)]:
        result = single.evaluate(facts(a), facts(b))
        assert result.complete
        assert result.hit == (0 if check(a, b) else None)


def test_native_batch_reuses_titles_across_queries_and_masks():
    from speceq._rules.engine import first_conflict_rule

    titles = [
        f"{label} номер {i}"
        for i in range(10)
        for label in ["Ryzen 5 7600", "куртка размер 46", "Pixel 7", "iPhone 15/128", "кофе 250 г"]
    ]
    clear_parse_cache()
    for query in [
        "DDR4",
        "Ryzen 5 5600",
        "куртка размер 48",
        "Pixel 8",
        "iPhone 15 256GB",
        "кофе 500 г",
    ]:
        options = dict(ignore="color", tolerance={"mass": 0.2})
        expected = list(compare_many(query, titles, diagnostics={}, **options))
        assert list(compare_many(query, titles, **options)) == expected
        assert [first_conflict_rule(t, query, products=True) for t in titles] == [
            first_conflict_rule(t, query, {}, products=True) for t in titles
        ]


@pytest.mark.parametrize("size", [1, 31, 32, 255, 256, 257, 513])
def test_native_product_projection_matches_reference(size, monkeypatch):
    if parsing._product_parser() is None:
        pytest.skip("native product parser unavailable")
    examples = [
        "ASUS TUF Gaming 15.6 FHD Ryzen 7 7735HS 16GB DDR5 SSD 1TB RTX 4060 8GB",
        "Apple iPhone 15/256 GB Black",
        "Galaxy S23 FE 8/128",
        "Case for Samsung Galaxy S23 Ultra SKU: ab-123",
        "Samsung SSD 970 EVO 1TB MZ-V7E1T0BW",
        "SSD SN850X 2TB SN770",
        "iPhone 15 + case + cable",
        "Чехол для iPhone 15 EU 42",
        "Монитор 27 дюймов 3840x2160",
        "Кофе без кофеина 4 x 250 г",
        "от 128 GB до 512 GB",
        "RTX 4060 8GB 8GB DDR5",
        "Redmi Note 13 Pro 12/512",
        "Intel Core i7-12700K",
        "не красный",
        "ABC-1234 ABC-5678",
        "",
    ]
    titles = [examples[i % len(examples)] for i in range(size)]
    expected = [parsing._parse(t, parsing._default) for t in titles]

    def unexpected(*args, **kwargs):
        pytest.fail("supported title fell back to Python parsing")

    monkeypatch.setattr(parsing, "_parse", unexpected)
    assert list(parsing.parse_many(titles)) == expected
    assert list(map(parse, titles)) == expected


def test_product_fallbacks_and_custom_settings(monkeypatch):
    titles = ["iPhone 15 + case SKU: A123", "Кофе 250 г", "SSD １ TB", "10 mW", "📱"] * 8
    reference = [parsing._parse(t, parsing._default) for t in titles]
    assert list(parsing.parse_many(titles)) == reference
    custom = parsing.Parser(
        brands={"Example": ["ACME"]},
        categories={"pump": ["compressor"]},
        attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}},
    )
    items = list(custom.parse_many(["ACME compressor 0.8 MPa"] * 33))
    assert all(
        (p.brand, p.category, p.get("pressure")) == ("Example", "pump", "8 bar") for p in items
    )
    monkeypatch.setattr(parsing, "_product_parser", lambda: None)
    assert list(parsing.parse_many(titles)) == reference
