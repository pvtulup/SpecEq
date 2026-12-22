"""Review binary relevance labels and mine negatives from real catalog titles."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from heapq import heappush, heapreplace
from itertools import islice
from operator import index

from ._native import BLOCK_SIZE
from ._policy import Policy, Tolerance
from .core import Result, _compare_many, _compare_query, _comparison_fields
from .parsing import Parser, _default


@dataclass(frozen=True, slots=True)
class AuditIssue:
    """A label to review, with the original zero-based row index and evidence."""

    index: int
    query: str
    title: str
    label: bool
    result: Result


@dataclass(frozen=True, slots=True)
class Negative:
    """A conflicting catalog title ranked by query/title token overlap."""

    index: int
    title: str
    similarity: float
    result: Result


def _text(value: str, field: str, position: int) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} at index {position} must be a non-empty string")


def audit(
    rows: Iterable[tuple[str, str, int]],
    *,
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> Iterator[AuditIssue]:
    """Yield suspect (query, title, label) rows in input order. 1 means relevant."""
    policy = Policy(ignore, tolerance, required, (parser or _default)._table)
    source = enumerate(rows)
    while block := list(islice(source, BLOCK_SIZE)):
        groups: dict[str, list[str]] = {}
        labels: list[bool] = []
        for i, row in block:
            if not isinstance(row, (tuple, list)) or len(row) != 3:
                raise ValueError(f"expected (query, title, label) at index {i}")
            query, title, label = row
            _text(query, "query", i)
            _text(title, "title", i)
            try:
                value = index(label)
            except TypeError:
                raise ValueError(f"label at index {i} must be 0 or 1") from None
            if value not in (0, 1):
                raise ValueError(f"label at index {i} must be 0 or 1")
            labels.append(bool(value))
            groups.setdefault(query, []).append(title)

        # Batch even interleaved queries, then consume the results in row order.
        batches = {
            q: _compare_many(q, titles, policy) for q, titles in groups.items() if len(titles) > 1
        }
        for (i, (query, title, _)), positive in zip(block, labels, strict=True):
            batch = batches.get(query)
            result = next(batch) if batch is not None else _compare_query(query, title, policy)
            if not result.is_unknown and result.is_match != positive:
                yield AuditIssue(i, query, title, positive, result)


_TOKEN = re.compile(r"[^\W\d_]+|\d+")
_STOP = {"for", "and", "with", "the", "для", "или", "на", "из", "от", "до"}


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.casefold().replace("ё", "е")))


def mine_negatives(
    query: str,
    titles: Iterable[str],
    *,
    limit: int = 10,
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> list[Negative]:
    """Return up to limit distinct titles with one observed conflict and no unknown checks."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    if isinstance(titles, str):
        raise TypeError("titles must be an iterable of strings, not a string")
    _text(query, "query", 0)
    policy = Policy(ignore, tolerance, required, (parser or _default)._table)
    fields = _comparison_fields(query, policy)
    # A shared unit or colour by itself is insufficient product context.
    context = query
    for group in fields.values():
        for spec in group:
            context = context.replace(spec.source, " ")
    anchors = {t for t in _tokens(context) if len(t) > 1 and t.isalpha()} - _STOP
    if not anchors:
        return []
    wanted = _tokens(query)
    best: list[tuple[float, int, Negative]] = []
    selected: set[str] = set()
    # Fill blocks *after* filtering so sparse hits still use the native batch path.
    source = enumerate(titles)
    while True:
        candidates: dict[str, tuple[float, int]] = {}
        for i, title in source:
            _text(title, "title", i)
            if title in selected or title in candidates:
                continue
            terms = _tokens(title)
            if anchors.isdisjoint(terms):
                continue
            common = len(wanted & terms)
            score = common / (len(wanted) + len(terms) - common)
            # Later ties cannot displace an earlier title.
            if len(best) < limit or score > best[0][0]:
                candidates[title] = (score, i)
                if len(candidates) == BLOCK_SIZE:
                    break
        if not candidates:
            break
        results = _compare_many(query, list(candidates), policy, parsed=fields)
        for (title, (score, i)), result in zip(candidates.items(), results, strict=True):
            if not result.has_conflict or (len(best) == limit and score <= best[0][0]):
                continue
            if len(result.conflicts) != 1 or any(c.status == "unknown" for c in result.checks):
                continue
            entry = (score, -i, Negative(i, title, score, result))
            if len(best) == limit:
                selected.remove(heapreplace(best, entry)[2].title)
            else:
                heappush(best, entry)
            selected.add(title)
    return [entry[2] for entry in sorted(best, reverse=True)]
