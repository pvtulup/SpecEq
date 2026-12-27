"""Optional eager DataFrame adapters. Importing this module loads neither backend."""

import sys
from collections.abc import Iterable, Iterator
from functools import lru_cache
from typing import Any, TypeVar, cast

from ._policy import Policy, Tolerance
from ._validation import check_text
from .core import Result, _compare_query
from .parsing import Parser, _resolve_parser
from .products import ProductResult, _compare_products

_Frame = TypeVar("_Frame")
_OUTPUT = ("status", "is_match", "has_conflict", "is_unknown", "reason")


def _rows(
    pairs: Iterable[tuple[Any, Any]], products: bool, policy: Policy, parser: Parser
) -> Iterator[tuple[str | bool | None, ...]]:
    @lru_cache(maxsize=256)
    def cached(left: str, right: str) -> Result:
        if products:
            return _compare_products(left, right, policy, parser)
        return _compare_query(left, right, policy)

    for left, right in pairs:
        if (
            not isinstance(left, str)
            or not isinstance(right, str)
            or not left.strip()
            or not right.strip()
        ):
            extra = ("unknown", "", "Missing input.") if products else ()
            yield "unknown", False, False, True, "missing_input", *extra
            continue
        result = cached(left, right)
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
    df: _Frame, left: str, right: str, prefix: str, products: bool, policy: Policy, parser: Parser
) -> _Frame:
    # The caller already loaded the frame's library. Avoid importing the other one.
    for backend in ("pandas", "polars"):
        lib: Any = sys.modules.get(backend)
        if isinstance(df, getattr(lib, "DataFrame", ())):
            break
    else:
        raise TypeError("expected an eager pandas or polars DataFrame")
    check_text(prefix, "prefix")
    check_text(left, "left" if products else "query")
    check_text(right, "right" if products else "title")
    frame: Any = df
    additional = ("relation", "differences", "relation_reason") if products else ()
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
        for row in _rows(pairs, products, policy, parser):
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
            lib.DataFrame(_rows(pairs, products, policy, parser), schema=schema, orient="row")
        )
    return cast(_Frame, result)


def compare_dataframe(
    df: _Frame,
    query: str = "query",
    title: str = "title",
    *,
    prefix: str = "",
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> _Frame:
    """Append directional query/title results to a new pandas or Polars frame."""
    parser = _resolve_parser(parser)
    return _append(
        df, query, title, prefix, False, parser._policy(ignore, tolerance, required), parser
    )


def compare_product_dataframe(
    df: _Frame,
    left: str = "left",
    right: str = "right",
    *,
    prefix: str = "",
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> _Frame:
    """Append symmetric product comparisons to a new pandas or Polars frame."""
    parser = _resolve_parser(parser)
    return _append(
        df, left, right, prefix, True, parser._policy(ignore, tolerance, required), parser
    )
