"""Public entry points shared by installed wheels and the Python implementation."""

import pickle
from inspect import isclass, isfunction, signature
from typing import get_type_hints

import pytest

import speceq
from speceq import Parser, cache, integrations


def test_public_surface_and_annotations():
    expected = {
        "Spec",
        "Product",
        "Parser",
        "Check",
        "Result",
        "ProductResult",
        "Relation",
        "AuditSummary",
        "AuditIssue",
        "Negative",
        "SyntheticNegative",
        "normalize",
        "extract",
        "validate",
        "enrich",
        "profile",
        "parse",
        "parse_many",
        "compare",
        "compare_many",
        "compare_products",
        "filter_results",
        "rerank",
        "audit",
        "mine_negatives",
        "generate_negatives",
    }
    assert set(speceq.__all__) == expected
    for name in expected - {"Relation"}:
        obj = getattr(speceq, name)
        get_type_hints(obj)
        if isclass(obj):
            for key, value in vars(obj).items():
                if key.startswith("_"):
                    continue
                if isinstance(value, property):
                    value = value.fget
                if isfunction(value):
                    get_type_hints(value)
    for func in (
        cache.query_parse_cache_info,
        cache.title_parse_cache_info,
        cache.parse_cache_stats,
        cache.parse_cache_config,
        cache.clear_parse_cache,
        integrations.compare_dataframe,
        integrations.compare_product_dataframe,
    ):
        get_type_hints(func)


@pytest.mark.parametrize(
    "name", ["parse", "parse_many", "compare", "compare_many", "compare_products"]
)
def test_default_and_configured_signatures(name):
    default = getattr(speceq, name)
    method = getattr(Parser(), name)
    assert get_type_hints(default) == get_type_hints(method)
    assert [(p.name, p.kind, p.default) for p in signature(default).parameters.values()] == [
        (p.name, p.kind, p.default) for p in signature(method).parameters.values()
    ]


def test_result_pickle_paths():
    from speceq import core, products

    assert core.Check is speceq.Check
    assert core.Result is speceq.Result
    assert products.ProductResult is speceq.ProductResult
    for cls in (speceq.Check, speceq.Result, speceq.ProductResult):
        assert cls.__module__ == "speceq"
    for compare in (speceq.compare, speceq.compare_products):
        result = compare("1 kg", "2 kg")
        assert pickle.loads(pickle.dumps(result)) == result


def test_parser_diagnostics_preserve_streaming():
    parser = Parser()
    stats = {}
    titles = iter(["2xDDR5", "2xDDR4", "2xDDR5"])
    results = parser.compare_many("2xDDR4", titles, diagnostics=stats)
    assert not stats
    assert list(results) == list(speceq.compare_many("2xDDR4", ["2xDDR5", "2xDDR4", "2xDDR5"]))
    assert stats["_ddr_conflict"]["hits"] == 1


def test_custom_parser_is_selected_by_identity():
    class CustomParser(Parser):
        def __bool__(self):
            raise AssertionError("parser truthiness is unrelated to its configuration")

    parser = CustomParser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
    query = "pump 8 bar"
    titles = ["pump 1 MPa", "pump 0.8 MPa"]
    assert speceq.filter_results(query, titles, parser=parser) == titles[1:]
    assert speceq.rerank(query, titles, parser=parser) == titles[::-1]
    assert [r.index for r in speceq.mine_negatives(query, titles, parser=parser)] == [0]
    assert len(list(speceq.audit([(query, titles[0], 1)], parser=parser))) == 1
    assert next(parser.compare_many(query, titles, diagnostics={})).has_conflict
