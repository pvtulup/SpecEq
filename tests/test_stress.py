"""Regression checks at Unicode, cache and batch boundaries."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from speceq import compare, compare_many, filter_results, parse, parse_many, rerank


@pytest.mark.parametrize(
    "title",
    [
        "★ " + "X" * 4097 + " 8 GB RAM",
        "Laptop " + "x" * 65537,
        "TV " + "9" * 512 + " inch",
        "cafe\u0301\x00蓝色\u2063 " * 16,
        "Hülle für Tablet 12,9″ + " * 8,
        "SSD " + " / - , . " * 128,
        "USB-C \ud800 65 W",
    ],
)
def test_unusual_text(title):
    query = "Laptop 16 GB RAM"
    rows = ["Laptop 16 GB RAM"] * 32 + [title] + ["Laptop 8 GB RAM"] * 32
    results = list(compare_many(query, rows))
    assert results[32] == compare(query, title)
    assert list(parse_many(rows))[32] == parse(title)
    assert json.loads(json.dumps(results[32].to_dict()))["status"] == results[32].status
    assert filter_results(query, rows) == [
        t for t, r in zip(rows, results, strict=True) if not r.has_conflict
    ]


def test_parallel_requests_keep_independent_policies():
    rows = [f"Tablet {i % 3 + 9} inch SKU A{i}" for i in range(1025)]

    def request(ignore):
        return rerank("Tablet 10 inch", rows, ignore=ignore)

    policies = [(), ("diagonal",)]
    expected = [request(p) for p in policies]
    assert expected[0] != expected[1]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(request, policies * 3)) == expected * 3


def test_search_keeps_order_across_cache_and_block_boundaries():
    rows = ["TV 60 inch", "TV 55 inch", "TV"] * 1679
    indices = list(range(len(rows)))
    assert filter_results("TV 55 inch", rows, return_indices=True) == [i for i in indices if i % 3]
    assert rerank("TV 55 inch", rows, return_indices=True) == (
        indices[1::3] + indices[2::3] + indices[::3]
    )
