"""Verify complete native rows and Python fallbacks with the same public queries."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from speceq import _batch, compare_many, core
from speceq.cache import clear_parse_cache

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
        ("шины 205/55 R16 91V", "шины 205/55 R16 94H"),
        ("стол 120x60 cm", "стол 1200x600 мм"),
        ("Видеокарта RTX 4060 8GB", "RTX 4060 Ti 16GB"),
        ("DDR4", "DDR5"),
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
