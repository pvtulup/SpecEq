from concurrent.futures import ThreadPoolExecutor

import pytest

from speccheck import cache, compare, compare_many


@pytest.mark.parametrize(
    "query,title,rule",
    [
        ("iPhone 15 Pro 128 GB", "iPhone 15 Pro Max 128 GB", "phone"),
        ("Galaxy S23", "Galaxy S24", "phone"),
        ("RTX 4060", "RTX 4060 Ti", "series"),
        ("Ryzen 5 5600", "Ryzen 5 7600", "series"),
        ("PlayStation 4", "PlayStation 5", "series"),
        ("DDR4", "DDR5", "ddr"),
        ("205/55 R16 91V", "205/55 R16 94W", "tire_index"),
    ],
)
def test_model_rules(query, title, rule):
    assert compare(query, title).conflicts[0].attribute == rule
    assert list(compare_many(query, [title])) == [compare(query, title)]


@pytest.mark.parametrize(
    "query,title",
    [
        ("Samsung S24", "чехол для Samsung S24"),
        ("iPhone 14", "Case for iPhone 14"),
    ],
)
def test_case_for_phone(query, title):
    assert compare(query, title).conflicts[0].attribute == "accessory"
    assert compare(title, title).status != "conflict"


def test_storage_context():
    assert compare("laptop 16 GB", "laptop 512 GB").status == "unknown"
    assert compare("SSD 16 GB", "SSD 512 GB").status == "conflict"


def test_missing_evidence():
    assert compare("iPhone 15", "iPhone 15").is_unknown


def test_strict_pack_and_storage_override():
    assert compare("6 x 500 ml", "6 x 0.5 l").is_match
    assert compare("Pixel 8 256 GB", "Pixel 8 128 GB").has_conflict


def test_batch_diagnostics_and_deduplication():
    titles = ["DDR5", "DDR4", "DDR5", ""]
    stats = {}
    results = list(compare_many("DDR4", titles, diagnostics=stats))
    assert results == [compare("DDR4", title) for title in titles]
    assert [r.has_conflict for r in results] == [True, False, True, False]
    assert stats["_ddr_conflict"]["hits"] == 1
    assert stats["_semantic_conflict"]["calls"] == 2
    assert all(s["seconds"] >= 0 for s in stats.values())
    assert all(r.is_unknown for r in compare_many("", titles))


def test_separate_bounded_caches():
    cache.clear_parse_cache()
    config = cache.parse_cache_config()
    compare("DDR4", "a" * (config["max_text_length"] + 1))
    stats = cache.parse_cache_stats()
    assert stats["title"]["currsize"] == 0
    assert stats["title"]["maxsize"] == config["title_max_size"]
    assert stats["query"]["maxsize"] == config["query_max_size"]
    cache.clear_parse_cache()
    assert cache.query_parse_cache_info().currsize == 0


def test_thread_isolation():
    queries = ["DDR4", "DDR5", "Galaxy S23", "Galaxy S24"] * 5
    titles = ["DDR4", "Galaxy S24", "DDR4"]

    def evaluate(query):
        return list(compare_many(query, titles))

    expected = list(map(evaluate, queries))
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(evaluate, queries)) == expected
