"""Input errors should not depend on hashing, backend or block position."""

from collections import UserString
from decimal import Decimal
from itertools import islice

import pytest

import speceq as s
from speceq._native import BLOCK_SIZE


@pytest.mark.parametrize("bad", [None, 42, b"SSD", [], {}])
def test_text_arguments(bad):
    for func in (s.normalize, s.parse, s.Parser().parse, s.extract):
        with pytest.raises(TypeError, match="text must be a string"):
            func(bad)
    for func in (s.compare, s.Parser().compare):
        with pytest.raises(TypeError, match="query must be a string"):
            func(bad, "SSD")
        with pytest.raises(TypeError, match="title must be a string"):
            func("SSD", bad)
    for func in (s.compare_products, s.Parser().compare_products):
        with pytest.raises(TypeError, match="left must be a string"):
            func(bad, "SSD")
        with pytest.raises(TypeError, match="right must be a string"):
            func("SSD", bad)


@pytest.mark.parametrize("bad", [None, "abc", b"abc", bytearray(), 123])
def test_collection_errors(bad):
    with pytest.raises(TypeError, match="titles"):
        s.parse_many(bad)
    for func in (s.compare_many, s.filter_results, s.rerank, s.mine_negatives):
        with pytest.raises(TypeError, match="titles"):
            list(func("SSD", bad))


@pytest.mark.parametrize("container", [list, tuple, iter])
def test_global_index_and_lazy_error(container):
    i = 2 * BLOCK_SIZE + 1
    items = ["1 kg"] * i + [{}]
    for stream in (
        s.parse_many(container(items)),
        s.compare_many("1 kg", container(items)),
        s.Parser().compare_many("1 kg", container(items), diagnostics={}),
    ):
        assert len(list(islice(stream, i))) == i
        with pytest.raises(TypeError, match=f"title at index {i} must be a string"):
            next(stream)
    for func in (s.filter_results, s.rerank):
        with pytest.raises(TypeError, match=f"title at index {i} must be a string"):
            func("1 kg", container(items))


@pytest.mark.parametrize("func", [s.compare_many, s.Parser().compare_many])
def test_lazy_options(func):
    for options, exc, name in [
        ({"ignore": [[]]}, TypeError, "ignore"),
        ({"required": 1}, TypeError, "required"),
        ({"required": "typo"}, ValueError, "required"),
        ({"tolerance": {1: 2}}, TypeError, "tolerance"),
        ({"diagnostics": []}, TypeError, "diagnostics"),
        ({"diagnostics": {"invalid": {}}}, ValueError, "diagnostics"),
    ]:
        stream = func("1 kg", [], **options)
        with pytest.raises(exc, match=name):
            next(stream)


def test_stream_eviction_and_non_string_equal_to_a_cached_title():
    titles = [f"SSD {i} GB" for i in range(1, 260)]
    titles.extend([titles[0], titles[-1], titles[0]])
    results = s.compare_many("SSD 1 GB", iter([*titles, UserString(titles[0])]))
    assert list(islice(results, len(titles))) == [s.compare("SSD 1 GB", t) for t in titles]
    with pytest.raises(TypeError, match=f"title at index {len(titles)}"):
        next(results)


def test_user_iterator_errors_pass_through():
    def source():
        yield "1 kg"
        raise RuntimeError("source disconnected")

    for stream in (s.parse_many(source()), s.compare_many("1 kg", source())):
        next(stream)
        with pytest.raises(RuntimeError, match="source disconnected"):
            next(stream)


def test_search_options_before_consuming_titles():
    def unread():
        pytest.fail("unexpected read")
        yield

    for func in (s.filter_results, s.rerank):
        with pytest.raises(TypeError, match="query"):
            func(None, unread())
        with pytest.raises(TypeError, match="parser"):
            func("SSD", unread(), parser=False)
        with pytest.raises(TypeError, match="return_indices"):
            func("SSD", unread(), return_indices="false")


def test_dataset_validation():
    with pytest.raises(TypeError, match="summary"):
        list(s.audit([], summary={}))
    with pytest.raises(TypeError, match="check_duplicates"):
        list(s.audit([], check_duplicates="false"))
    with pytest.raises(TypeError, match="title at index 1"):
        list(s.audit([("SSD", "SSD", 1), ("SSD", None, 1)]))
    with pytest.raises(ValueError, match="title at index 0"):
        list(s.audit([("SSD", "  ", 1)]))
    with pytest.raises(TypeError, match="exclude at index 1"):
        s.generate_negatives("SSD 1 TB", exclude=["SSD", []])
    with pytest.raises(TypeError, match="min_similarity"):
        s.mine_negatives("SSD", [], min_similarity=True)
    with pytest.raises(ValueError, match="min_similarity"):
        s.mine_negatives("SSD", [], min_similarity=Decimal("NaN"))


@pytest.mark.parametrize("config", [{1: {}}, {"pressure": []}, {"pressure": {"unit": 1}}])
def test_bad_definition_types(config):
    with pytest.raises(TypeError):
        s.Parser(attributes=config)


def test_empty_text_remains_valid_for_comparisons():
    assert s.compare("", "").is_unknown
    assert s.compare_products(" ", "").is_unknown
    assert s.parse("").specs == ()
    assert s.filter_results("SSD 1 TB", [""]) == [""]
