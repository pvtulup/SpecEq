"""Optional eager DataFrame adapters. Importing this module loads neither backend."""

import sys
from collections.abc import Callable, Iterable, Iterator
from functools import lru_cache
from typing import Any, TypeVar, cast

from ._policy import Policy, Tolerance
from .core import Result, _compare_query
from .products import ProductResult, _compare_products

_Frame = TypeVar("_Frame")
_Compare = Callable[[str, str, Policy], Result]
_OUTPUT = ("status", "is_match", "has_conflict", "is_unknown", "reason")


def _rows(
    pairs: Iterable[tuple[Any, Any]], evaluate: _Compare, policy: Policy
) -> Iterator[tuple[str | bool | None, ...]]:
    cached = lru_cache(maxsize=256)(evaluate)
    for left, right in pairs:
        if (
            not isinstance(left, str)
            or not isinstance(right, str)
            or not left.strip()
            or not right.strip()
        ):
            extra = ("unknown", "", "Missing input.") if evaluate is _compare_products else ()
            yield "unknown", False, False, True, "missing_input", *extra
            continue
        result = cached(left, right, policy)
        reason = None
        if not result.is_match:
            fields = [c.attribute for c in result.checks if c.status == result.status]
            reason = ",".join(fields) or "insufficient_evidence"
        extra = (
            (result.relation, ",".join(result.differences), result.relation_reason)
            if isinstance(result, ProductResult)
            else ()
        )
        yield result.status, result.is_match, result.has_conflict, result.is_unknown, reason, *extra


def _append(
    df: _Frame, left: str, right: str, prefix: str, evaluate: _Compare, policy: Policy
) -> _Frame:
    # The caller already loaded the frame's library. Avoid importing the other one.
    for backend in ("pandas", "polars"):
        lib: Any = sys.modules.get(backend)
        if isinstance(df, getattr(lib, "DataFrame", ())):
            break
    else:
        raise TypeError("expected an eager pandas or polars DataFrame")
    frame: Any = df
    additional = (
        ("relation", "differences", "relation_reason") if evaluate is _compare_products else ()
    )
    names = [prefix + field for field in (*_OUTPUT, *additional)]
    columns = list(frame.columns)
    for key in (left, right):
        if key not in columns:
            raise KeyError(key)
        if columns.count(key) > 1:
            raise ValueError(f"ambiguous input column: {key}")
    overlap = set(names).intersection(columns)
    if overlap:
        raise ValueError(
            f"output columns already exist: {sorted(overlap)}. Use prefix= to avoid collisions."
        )
    if backend == "pandas":
        # Assign positionally so duplicate and non-monotone indexes are preserved.
        result = frame.copy()
        pairs = zip(frame[left], frame[right], strict=True)
        values: list[list[Any]] = [[] for _ in names]
        for row in _rows(pairs, evaluate, policy):
            for target, item in zip(values, row, strict=True):
                target.append(item)
        dtypes = ("string", "bool", "bool", "bool", "string") + ("string",) * len(additional)
        for name, data, dtype in zip(names, values, dtypes, strict=True):
            result[name] = lib.array(data, dtype=dtype)
    else:
        pairs = zip(frame[left], frame[right], strict=True)
        types = (lib.String, lib.Boolean, lib.Boolean, lib.Boolean, lib.String) + (
            lib.String,
        ) * len(additional)
        schema = dict(zip(names, types, strict=True))
        result = frame.hstack(
            lib.DataFrame(_rows(pairs, evaluate, policy), schema=schema, orient="row")
        )
    return cast(_Frame, result)


def compare_dataframe(
    df: _Frame,
    query: str = "query",
    title: str = "title",
    *,
    prefix: str = "",
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> _Frame:
    """Append directional query/title results to a new pandas or Polars frame."""
    return _append(df, query, title, prefix, _compare_query, Policy(ignore, tolerance, required))


def compare_product_dataframe(
    df: _Frame,
    left: str = "left",
    right: str = "right",
    *,
    prefix: str = "",
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> _Frame:
    """Append symmetric product comparisons to a new pandas or Polars frame."""
    return _append(df, left, right, prefix, _compare_products, Policy(ignore, tolerance, required))
