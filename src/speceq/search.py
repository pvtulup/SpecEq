"""Filter or stably reorder an existing search result set."""

from collections.abc import Iterable, Iterator
from functools import lru_cache
from typing import Literal, TypeVar

from . import _batch
from ._native import BLOCK_SIZE, NATIVE_BLOCK_SIZE
from ._policy import Policy, Tolerance
from ._quantities import BUILTIN
from ._rules.engine import engine
from ._rules.parsing import _TITLE_PARSE_CACHE_SIZE
from ._validation import check_collection, check_flag, check_text, checked_titles
from .core import (
    _compare,
    _compare_many,
    _comparison_fields,
    _native_inputs,
    _supports_native_query,
)
from .parsing import Parser, _resolve_parser

# Batch.statuses returns one byte per title, with 3 reserved for fallback.
_MATCH, _UNKNOWN, _CONFLICT, _FALLBACK = range(4)
_RANK = {"match": _MATCH, "unknown": _UNKNOWN, "conflict": _CONFLICT}


def _ranks(query: str, titles: list[str] | tuple[str, ...], policy: Policy) -> Iterator[int]:
    parsed = _comparison_fields(query, policy, is_query=True, native=bool(titles))
    if (
        engine is None
        or policy.table is not BUILTIN
        or not titles
        or not _supports_native_query(parsed)
        or not hasattr(_batch.compiler(), "statuses")
    ):
        for result in _compare_many(query, titles, policy, parsed=parsed):
            yield _RANK[result.status]
        return

    q, fields, options = _native_inputs(query, parsed, policy)
    expected = [
        (attr, [(s.attribute, s.value, s.unit, s.source, s.operator) for s in group])
        for attr, group in fields
    ]
    statuses = _batch.compiler().statuses

    @lru_cache(maxsize=BLOCK_SIZE)
    def fallback(title: str) -> int:
        return _RANK[_compare(query, parsed, title, policy=policy).status]

    # Status bytes are cheap. Align the first block with the default LRU
    # so later blocks can stay on workers without creating Python handles.
    block_size = max(NATIVE_BLOCK_SIZE, min(_TITLE_PARSE_CACHE_SIZE, 5000))
    for start in range(0, len(titles), block_size):
        block = titles[start : start + block_size]
        if q is None or any(type(t) is not str for t in block):
            yield from map(fallback, checked_titles(block, start))
            continue
        unique = list(dict.fromkeys(block))
        try:
            if start >= _TITLE_PARSE_CACHE_SIZE:
                ranks: bytes = _batch.compiler().uncached_statuses(
                    engine, q, expected, unique, options
                )
            else:
                ranks = statuses(engine, q, expected, _batch.handles(unique, start), options)
        except UnicodeEncodeError:
            yield from map(fallback, block)
            continue
        if _FALLBACK in ranks:
            ranks = bytes(
                fallback(t) if r == _FALLBACK else r for t, r in zip(unique, ranks, strict=True)
            )
        if len(unique) == len(block):
            yield from ranks
        else:
            lookup = dict(zip(unique, ranks, strict=True))
            yield from map(lookup.__getitem__, block)


def _titles(query: str, titles: Iterable[str], return_indices: bool) -> list[str] | tuple[str, ...]:
    check_text(query, "query")
    check_flag(return_indices, "return_indices")
    check_collection(titles, "titles")
    return titles if isinstance(titles, (list, tuple)) else list(checked_titles(titles))


def filter_results(
    query: str,
    titles: Iterable[str],
    *,
    mode: Literal["safe", "strict"] = "safe",
    return_indices: bool = False,
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> list[str] | list[int]:
    """Keep non-conflicting titles in input order. Strict mode keeps only matches."""
    check_text(mode, "mode")
    if mode not in ("safe", "strict"):
        raise ValueError("mode must be 'safe' or 'strict'")
    policy = _resolve_parser(parser)._policy(ignore, tolerance, required)
    items = _titles(query, titles, return_indices)
    cutoff = _UNKNOWN if mode == "strict" else _CONFLICT
    ranks = _ranks(query, items, policy)
    if return_indices:
        return [i for i, rank in enumerate(ranks) if rank < cutoff]
    return [t for t, rank in zip(items, ranks, strict=True) if rank < cutoff]


_T = TypeVar("_T")


def _partition(items: Iterable[_T], ranks: Iterator[int]) -> list[_T]:
    groups: tuple[list[_T], ...] = ([], [], [])
    for item, rank in zip(items, ranks, strict=True):
        groups[rank].append(item)
    groups[0].extend(groups[1])
    groups[0].extend(groups[2])
    return groups[0]


def rerank(
    query: str,
    titles: Iterable[str],
    *,
    return_indices: bool = False,
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> list[str] | list[int]:
    """Stable partition into matches, unknowns and conflicts. Keep duplicates."""
    policy = _resolve_parser(parser)._policy(ignore, tolerance, required)
    items = _titles(query, titles, return_indices)
    ranks = _ranks(query, items, policy)
    if return_indices:
        return _partition(range(len(items)), ranks)
    return _partition(items, ranks)
