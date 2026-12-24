from concurrent.futures import ThreadPoolExecutor

import pytest

from speceq import cache, compare, compare_many


@pytest.mark.parametrize(
    "query,title,rule",
    [
        ("iPhone 15 Pro 128 GB", "iPhone 15 Pro Max 128 GB", "phone"),
        ("Galaxy S23", "Galaxy S24", "phone"),
        ("RTX 4060", "RTX 4060 Ti", "series"),
        ("Ryzen 5 5600", "Ryzen 5 7600", "series"),
        ("PlayStation 4", "PlayStation 5", "series"),
        ("DDR4", "DDR5", "memory_type"),
        ("205/55 R16 91V", "205/55 R16 94W", "tire_load_index"),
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
    # Compact slot counts use the contextual rule after explicit field extraction.
    titles = ["2xDDR5", "2xDDR4", "2xDDR5", ""]
    stats = {}
    results = list(compare_many("2xDDR4", titles, diagnostics=stats))
    assert results == [compare("2xDDR4", title) for title in titles]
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


def test_batch_only_reuses_query_features(monkeypatch):
    from speceq._rules import engine, semantic
    from speceq._rules.parsing import _EVALUATION_CACHE

    monkeypatch.setattr(engine, "engine", None)

    seen = []
    original = semantic._semantic_query_context_uncached

    def track(query):
        seen.append(query.text)
        return original(query)

    monkeypatch.setattr(semantic, "_semantic_query_context_uncached", track)
    for _ in range(2):
        stream = compare_many("Ryzen DDR4", ["Ryzen DDR4 memory", "DDR5", "DDR3"])
        assert next(stream).has_conflict is False
        assert _EVALUATION_CACHE.get() is None
        assert all(r.has_conflict for r in stream)
    assert seen == ["ryzen ddr4", "ryzen ddr4"]


def test_batch_masked_query_and_distinct_candidates():
    query = "Monitor 23.8 inch DDR4"
    titles = ["Monitor 24 inch DDR5", "Monitor DDR4", "23.8 inch DDR5", "24 inch DDR4"]
    opts = {"tolerance": {"diagonal": 0.2}}
    assert list(compare_many(query, titles, **opts)) == [compare(query, t, **opts) for t in titles]


def test_series_prefilter_preserves_unicode_and_overlapping_rules():
    from speceq._rules.series import _series_sig

    assert _series_sig("aırpods pro 2") == _series_sig("airpods pro 2") != []
    assert _series_sig("ſpeedway 4") == _series_sig("speedway 4") != []
    names = [name for name, _ in _series_sig("redmi watch 3 lite")]
    assert names == ["watch", "redmi_watch"]


def test_phone_prefilter_keeps_case_insensitive_alias():
    from speceq._rules.phones import _phone_galaxy

    assert _phone_galaxy("ſansuang s23") == ("galaxy", "s23", ())
