"""Review relevance labels and mine or generate hard negatives."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from heapq import heappush, heapreplace
from itertools import islice, zip_longest
from numbers import Real
from operator import index
from random import Random

from ._native import BLOCK_SIZE
from ._policy import Policy, Tolerance, _names
from ._quantities import _COUNT, _MEMORY, BUILTIN
from ._spec import Spec
from ._validation import check_collection, check_flag, check_text
from .core import Result, _compare, _compare_many, _compare_query, _comparison_fields
from .parsing import Parser, _resolve_parser


@dataclass(frozen=True, slots=True)
class AuditIssue:
    """A label to review, with the original zero-based row index and evidence."""

    index: int
    query: str
    title: str
    label: bool
    result: Result
    conflicts_with: int | None = None


@dataclass(slots=True)
class AuditSummary:
    """Counters updated as audit() consumes rows. Attribute counts cover positive conflicts."""

    total: int = 0
    flagged: int = 0
    unknown: int = 0
    positive_conflicts: int = 0
    negative_matches: int = 0
    contradictory_pairs: int = 0
    conflicts_by_attribute: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Negative:
    """A conflicting catalog title ranked by query/title token overlap."""

    index: int
    title: str
    similarity: float
    result: Result


def _text(value: str, field: str, position: int | None = None) -> None:
    check_text(value, field, position)
    if not value.strip():
        where = field if position is None else f"{field} at index {position}"
        raise ValueError(f"{where} must be a non-empty string")


def audit(
    rows: Iterable[tuple[str, str, int]],
    *,
    check_duplicates: bool = False,
    summary: AuditSummary | None = None,
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> Iterator[AuditIssue]:
    """Yield suspect (query, title, label) rows in input order. 1 means relevant.

    check_duplicates remembers exact pairs for this scan. The first opposite
    label points back to the original row, even when the comparison is unknown.
    Pass an AuditSummary to accumulate counts while consuming the iterator.
    """
    check_collection(rows, "rows")
    check_flag(check_duplicates, "check_duplicates")
    if summary is not None and not isinstance(summary, AuditSummary):
        raise TypeError("summary must be an AuditSummary or None")
    policy = _resolve_parser(parser)._policy(ignore, tolerance, required)
    # None marks a pair already reported with both labels. Keep no Result objects.
    seen: dict[tuple[str, str], tuple[bool, int] | None] = {}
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
            previous = None
            if check_duplicates:
                key = (query, title)
                first = seen.setdefault(key, (positive, i))
                if first is not None and first[0] != positive:
                    previous = first[1]
                    seen[key] = None

            mismatch = result.status == ("conflict" if positive else "match")
            if summary is not None:
                summary.total += 1
                if result.is_unknown:
                    summary.unknown += 1
                if previous is not None:
                    summary.contradictory_pairs += 1
                if mismatch and positive:
                    summary.positive_conflicts += 1
                    counts = summary.conflicts_by_attribute
                    for check in result.checks:
                        if check.status == "conflict":
                            counts[check.attribute] = counts.get(check.attribute, 0) + 1
                elif mismatch:
                    summary.negative_matches += 1
            if mismatch or previous is not None:
                if summary is not None:
                    summary.flagged += 1
                yield AuditIssue(i, query, title, positive, result, previous)


_TOKEN = re.compile(r"[^\W\d_]+|\d+")
_STOP = {"for", "and", "with", "the", "для", "или", "на", "из", "от", "до"}


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.casefold().replace("ё", "е")))


def _check_limit(limit: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")


def _excluded(titles: Iterable[str]) -> set[str] | frozenset[str]:
    if isinstance(titles, str):
        return {titles}
    check_collection(titles, "exclude")
    if isinstance(titles, (set, frozenset)):
        return titles
    excluded = set()
    for i, title in enumerate(titles):
        check_text(title, "exclude", i)
        excluded.add(title)
    return excluded


def mine_negatives(
    query: str,
    titles: Iterable[str],
    *,
    limit: int = 10,
    min_similarity: float = 0.0,
    exclude: Iterable[str] = (),
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> list[Negative]:
    """Return up to limit distinct titles with one observed conflict and no unknown checks."""
    _check_limit(limit)
    if isinstance(min_similarity, bool) or not isinstance(min_similarity, (Real, Decimal)):
        raise TypeError("min_similarity must be a number")
    if (
        isinstance(min_similarity, Decimal) and not min_similarity.is_finite()
    ) or not 0 <= min_similarity <= 1:
        raise ValueError("min_similarity must be between 0 and 1")
    excluded = _excluded(exclude)
    check_collection(titles, "titles")
    _text(query, "query")
    policy = _resolve_parser(parser)._policy(ignore, tolerance, required)
    fields = _comparison_fields(query, policy)
    # A shared unit or colour by itself is insufficient product context.
    context = query
    for group in fields.values():
        for spec in group:
            # DDR and GDDR families are useful product anchors even without a noun.
            if spec.attribute not in {"memory_type", "graphics_memory_type"}:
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
            if title in excluded or title in selected or title in candidates:
                continue
            terms = _tokens(title)
            if anchors.isdisjoint(terms):
                continue
            common = len(wanted & terms)
            score = common / (len(wanted) + len(terms) - common)
            # Later ties cannot displace an earlier title.
            if score >= min_similarity and (len(best) < limit or score > best[0][0]):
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


@dataclass(frozen=True, slots=True)
class SyntheticNegative:
    """A replacement verified against the original title and comparison policy."""

    title: str
    attribute: str
    result: Result


# Values in the displayed unit. Only the numeric span is replaced.
_VALUES = {
    ("storage", 1): (32, 64, 128, 256, 512, 1024, 2048),
    ("storage", 1000): (1, 2, 4, 8),
    ("ram", 1): (4, 6, 8, 12, 16, 24, 32, 64, 128),
    ("mass", 1): (100, 200, 250, 500, 750, 1000),
    ("mass", 1000): (0.25, 0.5, 1, 2, 5),
    ("volume", 1): (100, 250, 330, 500, 750, 1000),
    ("volume", 1000): (0.25, 0.5, 1, 1.5, 2, 5),
    ("power", 1): (20, 30, 45, 65, 100, 120, 500, 1000, 1500, 2000),
    ("power", 1000): (1, 1.5, 2, 2.5, 3),
    ("frequency", 1): (50, 60, 75, 90, 120, 144, 165, 240),
    ("diagonal", 1): (6.1, 6.7, 13.3, 14, 15.6, 17.3, 23.8, 24, 27, 32, 43, 55, 65, 75),
    ("battery", 1): (3000, 4000, 4500, 5000, 6000, 10000, 20000),
    ("count", 1): (1, 2, 3, 4, 6, 8, 10, 12),
}
_COLORS = (
    "black white red blue green gray",
    "чёрный белый красный синий зелёный серый",
    "чёрная белая красная синяя зелёная серая",
    "чёрное белое красное синее зелёное серое",
    "чёрные белые красные синие зелёные серые",
)


# Only swap complete, unambiguous phrases. Preserve language and casing.
_SWAPS = {
    "condition": (
        ("new", "used", "refurbished"),
        ("новый", "восстановленный"),
        ("новая", "восстановленная"),
        ("новое", "восстановленное"),
        ("новые", "восстановленные"),
    ),
    "sugar": (("with sugar", "sugar-free"), ("с сахаром", "без сахара")),
    "caffeine": (("caffeinated", "decaf"), ("с кофеином", "без кофеина")),
    "material": (
        ("cotton", "polyester"),
        ("хлопок", "полиэстер"),
        ("genuine leather", "synthetic leather"),
        ("натуральная кожа", "искусственная кожа"),
    ),
}


@lru_cache(maxsize=256)
def _alternatives(spec: Spec) -> tuple[str, ...]:
    source = spec.source
    if spec.attribute == "grade":
        return tuple(
            source[:-1] + g for g in ("ABC" if source[-1].isupper() else "abc") if g != source[-1]
        )
    if spec.attribute in _SWAPS:
        for group in _SWAPS[spec.attribute]:
            if source.lower() in group:
                return tuple(
                    w.upper() if source.isupper() else w.title() if source.istitle() else w
                    for w in group
                    if w != source.lower()
                )
        return ()
    if spec.attribute == "color":
        color = source.lower().replace("ё", "е")
        for palette in _COLORS:
            if color in palette.replace("ё", "е").split():
                words = [w for w in palette.split() if w.replace("ё", "е") != color]
                if source.isupper():
                    return tuple(w.upper() for w in words)
                return tuple(w.title() if source.istitle() else w for w in words)
        return ()

    factor = 1
    if pair := _MEMORY.fullmatch(source):
        # The first number may be a phone model, as in iPhone 15/256 GB.
        if spec.attribute != "storage":
            return ()
        start, end = pair.span(2)
        factor = int(BUILTIN.resolve(pair[3])[2])
    elif count := _COUNT.fullmatch(source):
        start, end = count.span(1)
    elif amount := BUILTIN.amount.fullmatch(source):
        if amount["count"] or amount["after"]:
            return ()
        start, end = amount.span("num")
        factor = int(BUILTIN.resolve(amount["unit"])[2])
    else:
        return ()
    number = source[start:end]
    value = float(number.replace(",", "."))
    if value == 0:
        return ()
    pool = _VALUES.get((spec.attribute, factor), ())
    # Relative distance keeps doubling and halving equally close.
    nearby = sorted((x for x in pool if x != value), key=lambda x: abs(x - value) / (x + value))[:3]
    return tuple(
        source[:start] + str(x).replace(".", "," if "," in number else ".") + source[end:]
        for x in nearby
    )


def _position(title: str, source: str) -> int:
    start = title.find(source)
    if start < 0 or title.find(source, start + 1) < 0:
        return start
    # "8 GB" occurs twice as a substring in "8 GB RAM 128 GB".
    matches = re.finditer(r"(?<!\w)" + re.escape(source) + r"(?!\w)", title)
    first = next(matches, None)
    return first.start() if first and next(matches, None) is None else -1


def _verified_change(
    title: str,
    fields: dict[str, list[Spec]],
    candidate: str,
    original: Spec,
    replacement: str,
    policy: Policy,
) -> Result | None:
    # Query-directed comparison alone would miss newly introduced fields.
    actual = _comparison_fields(candidate, policy)
    if fields.keys() != actual.keys():
        return None
    for name, (before,) in fields.items():
        group = actual[name]
        if len(group) != 1 or group[0].operator != "eq" or group[0].unit != before.unit:
            return None
        after = group[0]
        if name == original.attribute:
            if after.source != replacement or after.value == before.value:
                return None
        elif after.value != before.value:
            return None

    result = _compare(title, fields, candidate, candidate=actual, policy=policy)
    if result.has_conflict and all(
        c.status == ("conflict" if c.attribute == original.attribute else "match")
        for c in result.checks
    ):
        return result
    return None


def generate_negatives(
    title: str,
    *,
    limit: int = 3,
    seed: int = 0,
    exclude: Iterable[str] = (),
    replacements: Mapping[str, Sequence[str]] | None = None,
    parser: Parser | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> list[SyntheticNegative]:
    """Change one explicit value per title. Custom replacements are complete source fragments."""
    _text(title, "title")
    _check_limit(limit)
    policy = _resolve_parser(parser)._policy(ignore, tolerance, required)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if replacements is not None:
        if not isinstance(replacements, Mapping):
            raise TypeError("replacements must map fields to sequences of strings")
        _names(replacements, policy.table, "replacements")
        for key, values in replacements.items():
            if (
                isinstance(values, str)
                or not isinstance(values, Sequence)
                or any(not isinstance(v, str) or not v.strip() for v in values)
            ):
                raise ValueError(f"{key}: expected a sequence of non-empty strings")
    fields = _comparison_fields(title, policy)
    if policy.required - fields.keys() or any(
        len(group) != 1 or group[0].operator != "eq" for group in fields.values()
    ):
        return []

    excluded = _excluded(exclude)
    choices: list[list[tuple[Spec, int, str]]] = []
    for key, (spec,) in fields.items():
        if key in policy.ignore or key.startswith("total_"):
            continue
        if key in {"mass", "volume"} and "total_" + key in fields:
            continue
        if key == "count" and ("total_mass" in fields or "total_volume" in fields):
            continue
        if replacements is None:
            # Do not keep unusually long source fragments in the LRU.
            options = (
                _alternatives(spec) if len(spec.source) <= 128 else _alternatives.__wrapped__(spec)
            )
        else:
            options = tuple(dict.fromkeys(replacements.get(key, ())))
        if not options:
            continue
        start = _position(title, spec.source)
        if start < 0:
            continue
        edits = [(spec, start, s) for s in options if s != spec.source]
        if edits:
            choices.append(edits)
    if not choices:
        return []
    # Vary edits across titles without depending on traversal order or global state.
    rng = Random(f"{seed}:{title}".encode("utf-8", "surrogatepass"))
    for edits in choices:
        rng.shuffle(edits)
    rng.shuffle(choices)
    output: list[SyntheticNegative] = []
    seen: set[tuple[str, str]] = set()
    # Try different fields before making more changes to the same field.
    for batch in zip_longest(*choices):
        for edit in batch:
            if edit is None:
                continue
            original, start, replacement = edit
            key = original.attribute
            if _MEMORY.fullmatch(original.source) and (
                key != "storage"
                or replacement.partition("/")[0] != original.source.partition("/")[0]
            ):
                continue
            candidate = title[:start] + replacement + title[start + len(original.source) :]
            if candidate in excluded:
                continue
            result = _verified_change(title, fields, candidate, original, replacement, policy)
            if result is None:
                continue
            value = result.conflicts[0].actual[0].value
            if (key, value) in seen:
                continue
            seen.add((key, value))
            output.append(SyntheticNegative(candidate, key, result))
            if len(output) == limit:
                return output
    return output
