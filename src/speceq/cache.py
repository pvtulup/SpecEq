from __future__ import annotations

from typing import TYPE_CHECKING

from ._rules.parsing import (
    _PARSE_CACHE_MAX_TEXT_LENGTH,
    _QUERY_PARSE_CACHE_SIZE,
    _TITLE_PARSE_CACHE_SIZE,
    _parse_query_cache_entry,
    _parse_title_cache_entry,
)

if TYPE_CHECKING:
    from functools import _CacheInfo
else:
    _CacheInfo = type(_parse_query_cache_entry.cache_info())


def query_parse_cache_info() -> _CacheInfo:
    return _parse_query_cache_entry.cache_info()


def title_parse_cache_info() -> _CacheInfo:
    return _parse_title_cache_entry.cache_info()


def parse_cache_stats() -> dict[str, dict[str, int | None]]:
    from . import _batch
    from .core import _cached_query_facts, _query_specs

    query_info = query_parse_cache_info()
    title_info = title_parse_cache_info()
    return {
        "query": query_info._asdict(),
        "query_specs": _query_specs.cache_info()._asdict(),
        "native_query": _cached_query_facts.cache_info()._asdict(),
        "title": title_info._asdict(),
        "native_title": _batch._cached.cache_info()._asdict(),
        "native_long_title": _batch._long_cached.cache_info()._asdict(),
    }


def parse_cache_config() -> dict[str, int]:
    return {
        "max_size": _TITLE_PARSE_CACHE_SIZE,
        "query_max_size": _QUERY_PARSE_CACHE_SIZE,
        "title_max_size": _TITLE_PARSE_CACHE_SIZE,
        "max_text_length": _PARSE_CACHE_MAX_TEXT_LENGTH,
    }


def clear_parse_cache() -> None:
    from . import _batch
    from ._rules import product_type
    from .core import _cached_query_facts, _query_specs
    from .datasets import _alternatives
    from .quality import _builtin_value, _description_fields

    _cached_query_facts.cache_clear()
    _query_specs.cache_clear()
    product_type._cached.cache_clear()
    _alternatives.cache_clear()
    _builtin_value.cache_clear()
    _description_fields.cache_clear()
    _batch._cached.cache_clear()
    _batch._long_cached.cache_clear()
    _parse_query_cache_entry.cache_clear()
    _parse_title_cache_entry.cache_clear()
