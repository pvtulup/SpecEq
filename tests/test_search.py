import pytest

from speceq import Parser, _batch, compare_many, filter_results, rerank, search

QUERY = "SSD 256 GB"
TITLES = ["SSD 512 GB", "SSD", "SSD 256 GB", "SSD 256 GB black", "SSD 128 GB", "SSD"]


def test_filter_and_stable_order():
    items = TITLES.copy()
    assert filter_results(QUERY, items) == items[1:4] + ["SSD"]
    assert filter_results(QUERY, items, mode="strict") == items[2:4]
    assert filter_results(QUERY, items, return_indices=True) == [1, 2, 3, 5]
    assert rerank(QUERY, iter(items), return_indices=True) == [2, 3, 1, 5, 0, 4]
    assert items == TITLES


@pytest.mark.parametrize("func", [filter_results, rerank])
def test_inputs(func):
    assert func(QUERY, []) == []
    with pytest.raises(TypeError):
        func(QUERY, "SSD")


def test_invalid_mode():
    with pytest.raises(ValueError, match="mode"):
        filter_results(QUERY, [], mode="other")


@pytest.mark.parametrize("size", [1, 31, 32, 255, 256, 257, 521])
@pytest.mark.parametrize(
    ("query", "settings"),
    [
        (QUERY, {}),
        ("SSD 256 GB black", {"ignore": ["color"]}),
        (QUERY, {"required": ["color"]}),
        (QUERY, {"tolerance": {"storage": 1}}),
        ("SSD >= 256 GB", {}),
        ("DDR4", {}),
        ("iPhone 15 128GB", {}),
    ],
)
def test_matches_full_comparison(query, settings, size):
    pool = TITLES + ["SSD 255 GB", "DDR3", "DDR4", "TV ８K", "iPhone 15 8/128 GB", "SSD 256 GB red"]
    items = tuple(pool[i % len(pool)] for i in range(size))
    results = list(compare_many(query, items, **settings))
    safe = [t for t, r in zip(items, results, strict=True) if not r.has_conflict]
    strict = [i for i, r in enumerate(results) if r.is_match]
    order = [
        i
        for status in ("match", "unknown", "conflict")
        for i, r in enumerate(results)
        if r.status == status
    ]
    assert filter_results(query, items, **settings) == safe
    assert (
        filter_results(query, iter(items), mode="strict", return_indices=True, **settings) == strict
    )
    assert rerank(query, items, return_indices=True, **settings) == order
    assert rerank(query, items, **settings) == [items[i] for i in order]


def test_custom_attributes():
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
    titles = ["1 MPa", "pump", "0.8 MPa"] * 12
    assert filter_results("8 bar", titles, parser=parser, mode="strict") == ["0.8 MPa"] * 12
    assert (
        rerank("8 bar", titles, parser=parser) == ["0.8 MPa"] * 12 + ["pump"] * 12 + ["1 MPa"] * 12
    )


@pytest.mark.parametrize("repeat", [1, 10])
def test_native_statuses(monkeypatch, repeat):
    if not _batch.available or not hasattr(_batch.compiler(), "statuses"):
        pytest.skip("native statuses unavailable")

    def unexpected(*args, **kwargs):
        pytest.fail("unexpected full comparison")

    monkeypatch.setattr(search, "_compare", unexpected)
    monkeypatch.setattr(search, "_compare_many", unexpected)
    assert filter_results(QUERY, TITLES * repeat, mode="strict") == TITLES[2:4] * repeat
    assert rerank(QUERY, TITLES * repeat)[: 2 * repeat] == TITLES[2:4] * repeat
