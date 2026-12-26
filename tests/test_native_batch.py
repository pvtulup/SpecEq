"""Verify complete native rows and Python fallbacks with the same public queries."""

import os
import pickle
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace

import pytest

from speceq import Check, Result, Spec, _batch, compare_many, core, filter_results
from speceq._rules.series import _series_filter, _series_patterns
from speceq.cache import clear_parse_cache, parse_cache_config, parse_cache_stats

pytestmark = pytest.mark.skipif(not _batch.available, reason="requires native 0.6")


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("масло 5W30", "масло 5w30"),
        ("масло 15W-40 4 л", "масло 15w40 5 л"),
        ("от 128 GB до 512 GB", "256 GB"),
        ("128 GB", "от 128 GB до 512 GB"),
        ("128 GB", "от 128 GB до 1000 г"),
        ("кофе 1 кг", "кофе 2 x 500 г"),
        ("от 1.25 до 2 л", "чай 1.5 л"),
        ("10 or 20 kg", "weight 20 kg"),
        ("не белый", "белый"),
        ("Smartphone 32 GB", "Смартфон 128 ГБ"),
        ("Tablet 64 GB", "Планшет 32 ГБ"),
        ("Smartphone 32 GB LPDDR5", "Smartphone 128 GB"),
        ("32 GB", "64 GB"),
        ("RAM 16 GB SSD 1 TB", "1000 GB SSD 16 GB RAM"),
        ("RAM 32 ГБ SSD 256 ГБ", "SSD 256 ГБ ОЗУ 32 ГБ"),
        ("RAM 24 GB Laptop", "Laptop 24 GB RAM 4000 GB SSD"),
        ("монитор 75Hz 42″", "монитор 42″ 75Hz"),
        ("монитор 34″", "монитор 60 Гц"),
        ("Monitor 27″ 1920x1080", "Monitor 27″ 2560 × 1440"),
        ("wie neu", "como nuevo"),
        ("jak nowa", "nueva"),
        ("cuero auténtico", "skóra syntetyczna"),
        ("4 Stück", "6 uds"),
        ("6 x 500 ml", "500 ml x 6szt."),
        ("2 unidades", "2 sztuki"),
        ("телевизор 50 дюймов 4k", "телевизор 2024,55 дюймов 4K"),
        ("куртка детская размер 128", "куртка 122-134"),
        ("Redmi Note 13 Pro", "Redmi Note 13 Pro Max"),
        ("Poco X6 Pro", "Poco 6X"),
        ("Honor Magic 6", "Honor Magic6 Lite"),
        ("Pixel 7 Pro", "Pixel 7a"),
        ("Nothing Phone (2)", "Nothing Phone (2a)"),
        ("iPhone 14 eSIM + eSIM", "iPhone 14 SIM + eSIM"),
        ("iPhone 15", "Case for iPhone 15 Pro"),
        ("Galaxy S23 8/256 GB", "Samsung Galaxy S23 Ultra 12/256GB"),
        ("Линзы -2.0", "Линзы -3.50"),
        ("adidas men's shoes US 9", "adidas EU 42⅔"),
        ("adidas men's shoes US 9", "adidas EU 42 2/3"),
        ("Nike women's shoes UK 7.5", "Nike EU 42"),
        ("Jeans W32L34", "Jeans W32 L32"),
        ("Краска матовая", "Paint glossy"),
        ("Шины зимние 205/55 R16", "Summer tires 205/55 R16"),
        ("шины 205/55 R16 91V", "шины 205/55 R16 94H"),
        ("стол 120x60 cm", "стол 1200x600 мм"),
        ("Видеокарта RTX 4060 8GB", "RTX 4060 Ti 16GB"),
        ("DDR4", "DDR5"),
        ("DDR5-5600 16GB", "16GB DDR5 5600 MT/s"),
        ("RAM 16GB SSD 1TB", "16GB DDR5 1TB SSD"),
        ("SO-DIMM DDR5-5600", "DDR5 5600 MT/s SODIMM"),
        ("SSD M.2 2280", "SSD M.2 2230"),
        ("Board microATX AM4", "Board mATX AM5"),
    ],
)
def test_native_row_includes_original_evidence(query, title, monkeypatch):
    clear_parse_cache()
    titles = [title, "  " + title + "  "] * 16
    expected = list(compare_many(query, titles, diagnostics={}))

    def unexpected(*args, **kwargs):
        pytest.fail("supported row fell back to the Python comparator")

    monkeypatch.setattr(core, "_compare", unexpected)
    assert list(compare_many(query, titles)) == expected


def test_cache_is_bounded_and_reset():
    clear_parse_cache()
    titles = [f"DDR4 {i}" for i in range(40)]
    list(compare_many("DDR4", titles))
    before = _batch._cached.cache_info()
    list(compare_many("DDR5", titles))
    limit = parse_cache_config()["max_text_length"]
    eligible = sum(len(t) <= limit for t in titles)
    assert before.currsize == min(eligible, before.maxsize or 0)
    if eligible and before.currsize == eligible:
        assert _batch._cached.cache_info().hits > before.hits
    clear_parse_cache()
    assert _batch._cached.cache_info().currsize == 0


def test_concurrent_queries_share_only_immutable_evidence():
    titles = [
        "iPhone 15/256",
        "iPhone 15 Pro black",
        "набор 2x500 мл",
        "monitor 24 inch",
        "TV ８K",
        "Honor Magic6 Lite",
        "масло 5w30",
    ] * 80
    cases = [
        ("iPhone 15 128GB", dict(ignore="color", required="storage")),
        ("monitor 23.8 inch", dict(tolerance={"diagonal": 0.2})),
        ("Honor Magic 6", {}),
        ("масло 5w-40", {}),
        ("2x500 ml", dict(ignore="volume")),
    ]
    expected = [list(compare_many(q, titles, diagnostics={}, **options)) for q, options in cases]
    clear_parse_cache()

    def run(case):
        q, options = case
        return list(compare_many(q, titles, **options))

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(run, cases * 2)) == expected * 2


@pytest.mark.skipif(_batch.Projection is None, reason="requires native 0.7")
@pytest.mark.parametrize("query", ["SSD 256 GB black", "Galaxy S23", "DDR4"])
def test_projected_results_preserve_exact_evidence_and_public_types(query, monkeypatch):
    titles = [
        f"{title} SKU A{i}"
        for i in range(60)
        for title in (
            "SSD 256 GB black",
            "SSD 256GB black",
            "SSD 128 GB black",
            "Galaxy S24",
            "DDR5",
            "TV ８K",
        )
    ]
    options = dict(required="storage", ignore="condition")
    projected = list(compare_many(query, titles, **options))
    monkeypatch.setattr(_batch, "Projection", None)
    raw = list(compare_many(query, titles, **options))
    assert projected == raw
    assert [r.to_dict() for r in projected] == [r.to_dict() for r in raw]
    for result in projected[:6]:
        assert type(result) is Result
        assert replace(result) == result
        assert asdict(pickle.loads(pickle.dumps(result))) == asdict(result)
        for check in result.checks:
            assert type(check) is Check
            assert all(type(s) is Spec for s in check.expected + check.actual)


@pytest.mark.skipif(not _batch._LONG_SIZE, reason="long cache disabled")
def test_long_titles_use_separate_bounded_cache():
    clear_parse_cache()
    short = _batch.title("DDR4")
    title = "A" * _batch._LONG_LIMIT
    first = _batch.title(title)
    assert _batch.title(title) is first
    assert _batch.title(title + "x") is not _batch.title(title + "x")
    for i in range(_batch._LONG_SIZE):
        _batch.title(str(i) + "b" * 1025)
    assert parse_cache_stats()["native_long_title"]["currsize"] == _batch._LONG_SIZE
    assert _batch.title(title) is not first
    assert _batch.title("DDR4") is short
    clear_parse_cache()
    assert parse_cache_stats()["native_long_title"]["currsize"] == 0


@pytest.mark.parametrize(
    "env", [{"SPECEQ_TITLE_PARSE_CACHE_SIZE": "0"}, {"SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH": "1024"}]
)
def test_explicit_limits_prevent_long_title_retention(env):
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from speceq import _batch
assert _batch.available
text = 'x' * 1025
assert _batch.title(text) is not _batch.title(text)
""",
        ],
        env={**os.environ, **env},
        check=True,
    )


def test_concurrent_long_titles_keep_the_original_text():
    titles = ["Galaxy S24 " + "black " * 180 + str(i) for i in range(32)]
    queries = ["Galaxy S23", "Galaxy S24", "black", "white"]
    reference = [list(compare_many(q, titles, diagnostics={})) for q in queries]
    clear_parse_cache()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda q: list(compare_many(q, titles)), queries * 3))
    assert results == reference * 3


def test_series_guards_keep_all_matching_patterns():
    examples = [
        "Bambu Lab X1 Carbon",
        "Bambulab H 2 D",
        "пмс-123",
        "Revyline RL 450",
        "умная колонка cтанция мини 2",
        "станция яндекс макс",
        "Яндекс Лайт 2",
        "PS5",
        "3 в 1",
        "RTX 4060",
        "4060 Ti RTX",
        "4060 видеокарта",
        "RX 7600",
        "Soundcore Liberty 4",
        "Sport X10 Soundcore",
        "Galaxy Buds 2",
        "Tab S9",
        "Core Ultra 7",
        "Camon 30",
        "RAG-123",
        "Kugo V2",
        "NR 1510",
    ]
    patterns = _series_patterns()
    select = _series_filter()
    covered = set()
    for title in examples:
        hits = {i for i, (_, _, rx) in enumerate(patterns) if rx.search(title)}
        assert hits <= set(select(title))
        covered.update(hits)
    assert all(prefix or i in covered for i, (_, prefix, _) in enumerate(patterns))


def test_cached_titles_after_early_conflicts():
    titles = ["Galaxy S23 256 GB black", "Galaxy S24 256 GB black"] * 16
    clear_parse_cache()
    assert filter_results("Galaxy S23 128 GB", titles) == []
    for query, options in [
        ("Galaxy S23 128 GB red", {}),
        ("Galaxy S23 128 GB", {"ignore": ["storage"]}),
        ("Galaxy S23 256 GB", {}),
        ("Galaxy S23 255 GB", {"tolerance": {"storage": 1}}),
        ("Galaxy S24 256 GB", {}),
    ]:
        reference = list(compare_many(query, titles, diagnostics={}, **options))
        assert list(compare_many(query, titles, **options)) == reference
        assert filter_results(query, titles, **options) == [
            t for t, r in zip(titles, reference, strict=True) if not r.has_conflict
        ]


def test_latin_titles_run_natively(monkeypatch):
    from speceq import parsing, search
    from speceq.normalization import _clean, _normalize_python

    examples = [
        "Ładowarka sieciowa USB-C 65 W",
        "Zewnętrzny SSD 2 TB, żółty",
        "Hülle für Pixel 9 weiß",
        "Monitor 27 Zoll grün, Größe L",
        "Portátil 32 GB RAM 1 TB SSD",
        "Café sin cafeína 500 g",
        "Câble USB 3.0 SKU ÉTÉ-42",
        "Адаптер Weiß USB-C 65 Вт",
        "BIAŁY SSD 256GB SKU ŁÓDŹ-127",
    ]
    titles = examples * 4
    query = "SSD 2 TB"
    expected = list(compare_many(query, titles, diagnostics={}))
    products = [parsing._parse(t, parsing._default, _normalize_python(_clean(t))) for t in titles]

    def unexpected(*args, **kwargs):
        pytest.fail("unexpected Python fallback for supported Latin text")

    monkeypatch.setattr(core, "_compare", unexpected)
    monkeypatch.setattr(search, "_compare", unexpected)
    monkeypatch.setattr(parsing, "_parse", unexpected)
    assert list(parsing.parse_many(titles)) == products
    assert list(compare_many(query, titles)) == expected
    assert filter_results(query, titles) == [
        t for t, r in zip(titles, expected, strict=True) if not r.has_conflict
    ]


def test_unicode_boundaries_keep_original_evidence():
    from speceq import parsing, rerank

    titles = [
        "Café 500 g",
        "Cafe\u0301 500 g",
        "Ł500g",
        "500gü",
        "ıphone 15",
        "İPhone 15",
        "ſSD 256GB",
        "ССД ５００ г",
        "Straße ẞ-12345",
        "SSD 256 GB 📦",
    ] * 4
    reference = list(compare_many("500 g", titles, diagnostics={}))
    assert list(compare_many("500 g", titles)) == reference
    assert rerank("500 g", titles, return_indices=True) == [
        i
        for status in ("match", "unknown", "conflict")
        for i, row in enumerate(reference)
        if row.status == status
    ]
    assert list(parsing.parse_many(titles)) == [parsing._parse(t, parsing._default) for t in titles]


@pytest.mark.parametrize("limit", [0, 1, 255, 256, 257])
def test_oversize_scan_preserves_prefix_without_retaining_tail(limit):
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from speceq import compare_many, filter_results, rerank
from speceq.cache import parse_cache_stats, parse_cache_config, clear_parse_cache

limit = parse_cache_config()["title_max_size"]
titles = [f"SSD {i+128} GB" for i in range(513)]
query = "SSD 256 GB"
reference = list(compare_many(query, titles, diagnostics={}))
clear_parse_cache()
assert list(compare_many(query, titles)) == reference
assert filter_results(query, titles) == ["SSD 256 GB"]
assert rerank(query, titles)[0] == "SSD 256 GB"
stats = parse_cache_stats()["native_title"]
assert stats["currsize"] == limit
assert stats["hits"] == 2 * limit
clear_parse_cache()
assert parse_cache_stats()["native_title"]["currsize"] == 0
""",
        ],
        env={**os.environ, "SPECEQ_TITLE_PARSE_CACHE_SIZE": str(limit)},
        check=True,
    )


def test_cold_query_uses_native_parser_and_respects_masks(monkeypatch):
    query = "Laptop 16 GB RAM 1 TB SSD black"
    titles = ["Laptop 16 GB RAM 1 TB SSD white", "Laptop 32 GB RAM 1 TB SSD black"] * 16
    expected = list(compare_many(query, titles, ignore="color", diagnostics={}))
    clear_parse_cache()

    def unexpected(*args):
        pytest.fail("supported query fell back to Python parsing")

    monkeypatch.setattr(core, "_parse_query_cached", unexpected)
    assert list(compare_many(query, titles, ignore="color")) == expected
    assert filter_results(query, titles, ignore="color") == titles[::2]
    assert filter_results(query, titles) == []
    assert filter_results(query, titles, ignore="color") == titles[::2]
    stats = parse_cache_stats()
    for key in ("native_query", "query_specs"):
        assert stats[key]["maxsize"] == parse_cache_config()["query_max_size"]
        if stats[key]["maxsize"] and len(query) <= parse_cache_config()["max_text_length"]:
            assert stats[key]["hits"] > 0
    clear_parse_cache()
    assert parse_cache_stats()["native_query"]["currsize"] == 0


@pytest.mark.parametrize(
    "query",
    [
        "東京 SSD 128 GB",
        "Case for iPhone 15 EU 42",
        "TV ５０ inch",
        "IP camera at least 4 MP 2.8 mm",
        "Кроссовки размер 40–42",
        "Шины 205/55 R16",
        "Oil 5W-30 4 L",
        "2×500 ml",
        "2*500 ml",
        "RAM 16 GB",
        "2 kg do 3 kg",
        "at most 2 pcs",
        "500 ml or 1 L",
    ],
)
def test_query_evidence_matches_reference(query):
    clear_parse_cache()
    assert core._query_specs(query, True) == core.extract(query)
    titles = [query, "500 ml", "SSD 256 GB", "Laptop 16 GB RAM"] * 8
    reference = list(compare_many(query, titles, diagnostics={}))
    assert list(compare_many(query, titles)) == reference
    assert filter_results(query, titles) == [
        title for title, row in zip(titles, reference, strict=True) if not row.has_conflict
    ]


@pytest.mark.parametrize(
    "query", ["SSD 256 GB", "Samsung Galaxy S23", "ThinkPad T14", "iPhone 14 SE"]
)
def test_uncached_tail_matches_reusable_titles(query, monkeypatch):
    from speceq import rerank, search

    # End the cache partway through the first block. The second block
    # contains both repeated titles and rows requiring the Python parser.
    monkeypatch.setattr(search, "_TITLE_PARSE_CACHE_SIZE", 3)
    monkeypatch.setattr(_batch.p, "_TITLE_PARSE_CACHE_SIZE", 3)
    titles = [
        "SSD 256 GB",
        "SSD 512 GB",
        "Samsung Galaxy S22",
        "Lenovo ThinkPad T14",
        "Lenovo ThinkPad T16",
        "iPhone 14",
        "iPhone 14 SE",
        "東京 SSD 256 GB",
        "SSD black 256 GB",
        "SSD 1 TB",
        "Samsung Galaxy S23",
    ] * 52
    expected = list(compare_many(query, titles, diagnostics={}))
    clear_parse_cache()
    assert list(compare_many(query, titles)) == expected
    assert filter_results(query, titles, return_indices=True) == [
        i for i, x in enumerate(expected) if not x.has_conflict
    ]
    assert filter_results(query, titles, mode="strict", return_indices=True) == [
        i for i, x in enumerate(expected) if x.is_match
    ]
    assert rerank(query, titles, return_indices=True) == [
        i
        for status in ("match", "unknown", "conflict")
        for i, x in enumerate(expected)
        if x.status == status
    ]


def test_batch_cleanup_preserves_raw_titles_and_unicode():
    from speceq import parse, parse_many

    titles = [
        "  SSD\t256   GB ",
        "Монитор\u00a027″",
        "Cafe\u0301 500 g",
        "Чехол\u200biPhone 15",
        " \t ",
        "  Laptop  16 GB   SKU T14001  ",
        "Ładowarka 65 W",
        "東京 32 GB",
    ] * 5
    assert list(parse_many(titles)) == list(map(parse, titles))
