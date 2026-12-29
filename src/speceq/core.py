"""Rule-based, query-directed comparisons with source evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import replace
from decimal import Context, Decimal, localcontext
from functools import lru_cache

from . import _batch
from ._attributes import _DEVICE, _SCREEN_EXTRA, _SCREEN_HINT, _candidates, attributes, size_status
from ._colors import FAMILIES
from ._conditions import compare_conditions
from ._constraints import constraint_status
from ._native import BLOCK_SIZE, NATIVE_BLOCK_SIZE, BatchRow, batchable
from ._policy import Policy, Tolerance
from ._quantities import (
    BUILTIN,
    UnitTable,
    _complex_quantities,
    _scanner,
    extract_quantities,
    mobile_family,
    phone_memory,
)
from ._results import Check as Check
from ._results import Result as Result
from ._results import _Rule
from ._rules.engine import Diagnostics, engine, first_conflict_rule
from ._rules.facts import available, facts, required_features
from ._rules.parsing import (
    _PARSE_CACHE_MAX_TEXT_LENGTH,
    _QUERY_PARSE_CACHE_SIZE,
    Features,
    Parsed,
    _memoized_for_evaluation,
    _norm_text,
    _parse_query_cached,
    _parse_title_cached,
)
from ._rules.product_type import incompatible, type_conflict
from ._spec import Spec, Status
from ._validation import check_collection, check_text, checked_titles


def extract(text: str) -> tuple[Spec, ...]:
    """Return normalized attributes and exact source evidence."""
    check_text(text, "text")
    return _extract(text, BUILTIN)


def _screen_text(raw: str) -> str:
    # Hide only the extra size from both extraction and model-code rules.
    if _SCREEN_HINT.search(raw):
        return _SCREEN_EXTRA.sub(r"\g<link>\g<lead> \g<monitor>", raw)
    return raw


def _extract(text: str, table: UnitTable) -> tuple[Spec, ...]:
    # In product comparisons the raw title and its normalized form often
    # coincide. Share immutable specs only for the same unit table and text.
    return _memoized_for_evaluation(
        table,
        _screen_text(text),
        lambda raw: extract_quantities(raw, table) + tuple(attributes(raw)),
    )


def _group(specs: tuple[Spec, ...]) -> dict[str, list[Spec]]:
    groups: dict[str, list[Spec]] = {}
    for s in specs:
        groups.setdefault(s.attribute, []).append(s)
    return groups


_PHONE = re.compile(r"\b(?:iphone|айфон|pixel|galaxy|samsung\s+s)\s*\d*", re.I)
_DRIVE = re.compile(r"\b(?:ssd|hdd|storage|flash|microsd|накопитель|флешка)\b", re.I)
_UNSUPPORTED_QUANTITY = re.compile(r"(?<!\w)[+-]\d|\d+[.,]\d{7,}")


def _ambiguous_storage(text: str, title: str, left: Spec, right: Spec) -> bool:
    # A small unlabelled capacity often refers to RAM on one side and storage
    # on the other. Defer to the context-sensitive rules in that case.
    small, large = sorted((left, right), key=lambda s: Decimal(s.value))
    if Decimal(small.value) > 32 or Decimal(large.value) < 64 or "/" in small.source:
        return False
    if _DRIVE.search(text) or _DRIVE.search(title):
        return False
    # Keep smaller capacities ambiguous even on phones and tablets.
    if small.value == "32":
        family = mobile_family(text)
        if family is not None and family == mobile_family(title):
            return False
    return True


# Cache only immutable evidence. Grouping and policy-specific inference stay
# local to the call, including when a parser supplies custom units.
@lru_cache(maxsize=_QUERY_PARSE_CACHE_SIZE)
def _query_specs(text: str, native: bool) -> tuple[Spec, ...]:
    if native:
        try:
            rows = _batch.compiler().query_specs(text)
        except UnicodeEncodeError:
            rows = None
        if rows is not None:
            return tuple(Spec(*row) for row in rows)
    return extract(text)


def _comparison_fields(
    text: str,
    policy: Policy,
    row: BatchRow | None = None,
    source: Parsed | None = None,
    *,
    is_query: bool = False,
    native: bool = False,
) -> dict[str, list[Spec]]:
    if (
        is_query
        and policy.table is BUILTIN
        and isinstance(text, str)
        and len(text) <= _PARSE_CACHE_MAX_TEXT_LENGTH
    ):
        specs = _query_specs(text, native and _batch.available)
    elif row is None or _screen_text(text) != text:
        specs = _extract(text, policy.table)
    elif source is not None and source.batch_specs is not None and source.raw == text:
        specs = source.batch_specs
    else:
        readings = row[2]
        specs = (
            _complex_quantities(text, policy.table)
            if readings is None
            else tuple(Spec(*reading) for reading in readings)
        )
        specs += tuple(attributes(text, row[3]))
        # Keep immutable built-in evidence with the bounded title cache.
        # Whitespace and policy-dependent phone masking must not leak between calls.
        if source is not None and source.raw == text:
            source.batch_specs = specs
    if "/" in text and policy.memory and _PHONE.search(text):
        device = _DEVICE.search(text)
        end = device.end() if device else -1
        if not any(s.attribute in {"ram", "storage"} for s in specs):
            specs += tuple(phone_memory(text, end))
        if device and text[end:].startswith("/"):
            # Mask only the capacity in "iPhone 15/256", never the model number.
            pair = next(
                (
                    s.source
                    for s in specs
                    if s.attribute == "storage"
                    and "/" in s.source
                    and text.startswith(s.source, device.start(2))
                ),
                None,
            )
            if pair:
                specs = tuple(
                    replace(s, source=pair.split("/", 1)[1]) if s.source == pair else s
                    for s in specs
                    if not (s.attribute == "ram" and s.source == pair)
                )
    return _group(specs)


# Equality checks on raw range endpoints can override valid constraints.
def _context(
    raw: str, fields: dict[str, list[Spec]], policy: Policy, masked: set[str] | frozenset[str]
) -> str:
    raw = _screen_text(raw)
    # Labelled capacities already have explicit checks. Context rules can
    # otherwise read "RAM 24 GB" as a model code or mix RAM and drive sizes.
    if "ram" in fields and ("storage" not in fields or _DRIVE.search(raw)):
        masked = masked | {"ram", "storage"}
    for values in fields.values():
        for spec in values:
            if spec.attribute in policy.table.fields or (
                spec.attribute in masked and not spec.attribute.startswith("total_")
            ):
                # Do not compile a new pattern per numeric value. Repeated
                # substrings still need boundaries (e.g. 8 V inside 128 V).
                if raw.count(spec.source) == 1:
                    raw = raw.replace(spec.source, " ")
                else:
                    raw = re.sub(r"(?<!\w)" + re.escape(spec.source) + r"(?!\w)", " ", raw)
            elif spec.operator != "eq" or spec.attribute in {
                "shoe_size",
                "diameter",
                "fan_size",
                "hose_length",
                "hose_diameter",
                "port_count",
                "link_speed",
            }:
                raw = raw.replace(spec.source, " ")
    return raw.strip()


def _color_status(want: str, found: str, exclude: bool) -> Status:
    if want == found or FAMILIES.get(found) == want:
        return "conflict" if exclude else "match"
    if FAMILIES.get(want) == found or {want, found} == {"navy", "dark blue"}:
        return "unknown"
    return "match" if exclude else "conflict"


def _compare(
    text: str,
    query: dict[str, list[Spec]],
    title: str,
    diagnostics: Diagnostics | None = None,
    *,
    policy: Policy,
    candidate: dict[str, list[Spec]] | None = None,
    symmetric: bool = False,
    labeled_storage: bool = False,
    query_features: Features | None = None,
    row: BatchRow | None = None,
    normalized: str = "",
    source: Parsed | None = None,
) -> Result:
    if candidate is None:
        candidate = _comparison_fields(title, policy, row, source)
    checks = []
    masked = set(policy.ignore)
    # Legacy code rules lowercase symbols, losing the distinction between
    # milli and mega. Leave these readings to the explicit power check.
    if "power" in query or "power" in candidate:
        if any(
            s.source.endswith(("mW", "MW", "мВт", "МВт"))
            for group in (query, candidate)
            for s in group.get("power", ())
        ):
            masked.add("power")
    applied: list[_Rule] = (
        [("required", key, None) for key in sorted(policy.required)] if policy.required else []
    )
    for attr, expected in query.items():
        if attr in policy.ignore:
            applied.append(("ignored", attr, None))
            continue
        # A pack total is derived from the count and amount. Do not compare it
        # a second time after relaxing a component unless explicitly requested.
        if (
            attr.startswith("total_")
            and attr not in policy.required
            and attr not in policy.tolerance
        ):
            if {"count", attr.removeprefix("total_")} & masked:
                continue
        actual = candidate.get(attr, [])
        left = {s.value for s in expected}
        right = {s.value for s in actual}
        status: Status = "unknown"
        if attr == "condition":
            status = compare_conditions(expected, actual)
        elif (
            attr == "color"
            and len(expected) == 1
            and len(right) == 1
            and all(s.operator == "eq" for s in actual)
        ):
            status = _color_status(expected[0].value, actual[0].value, expected[0].operator == "ne")
        elif any(s.operator != "eq" for s in (*expected, *actual)):
            status = constraint_status(expected, actual)
        elif attr == "shoe_size":
            status = size_status(text, title, expected, actual)
        elif len(left) == len(right) == 1:
            status = "match" if left == right else "conflict"
            if (
                attr == "storage"
                and not labeled_storage
                and _ambiguous_storage(text, title, expected[0], actual[0])
            ):
                status = "unknown"
            elif status == "conflict" and attr in policy.tolerance:
                applied.append(("tolerance", attr, policy.tolerance[attr]))
                with localcontext(Context(prec=32)):
                    delta = abs(Decimal(expected[0].value) - Decimal(actual[0].value))
                if delta <= policy.tolerance[attr]:
                    status = "match"
                    masked.add(attr)
        checks.append(Check(attr, status, tuple(expected), tuple(actual)))
    for attr in sorted(policy.required - query.keys()):
        actual = candidate.get(attr, [])
        if symmetric and actual:
            continue  # The reverse comparison reports the missing side.
        if attr == "condition":
            status = compare_conditions([], actual)
        else:
            present = len({s.value for s in actual}) == 1 and all(
                s.operator == "eq" for s in actual
            )
            status = "match" if present else "unknown"
        checks.append(Check(attr, status, (), tuple(actual)))
    if not any(c.status == "conflict" for c in checks):
        rule = first_conflict_rule(
            _context(text, query, policy, masked),
            _context(title, candidate, policy, masked),
            diagnostics,
            products=symmetric,
            query_features=query_features,
            prepared=(normalized, row[0], row[1]) if row is not None else None,
        )
        if (
            rule == "measure"
            and ("mass" in query or "volume" in query)
            and _UNSUPPORTED_QUANTITY.search(title)
        ):
            rule = None
        if rule == "dimension" and ("total_mass" in query or "total_volume" in query):
            # A multiplier before a quantity is a pack, not a physical dimension.
            rule = None
        if (
            _PHONE.search(text)
            and _PHONE.search(title)
            and "accessory" in candidate
            and "accessory" not in query
        ):
            rule = "accessory"
        if not rule and type_conflict(text, title):
            rule = "product_type"
        if rule:
            checks.append(
                Check(
                    rule, "conflict", (Spec(rule, text, "", text),), (Spec(rule, title, "", title),)
                )
            )
    return _result(checks, tuple(applied))


def _result(checks: list[Check], rules: tuple[_Rule, ...] = ()) -> Result:
    statuses = {c.status for c in checks}
    verdict: Status = (
        "conflict" if "conflict" in statuses else "match" if statuses == {"match"} else "unknown"
    )
    return Result(verdict, tuple(checks), _rules=rules)


def compare(
    query: str,
    title: str,
    *,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> Result:
    """Compare only attributes requested by the query. Missing evidence is unknown."""
    return _compare_query(query, title, Policy(ignore, tolerance, required))


def _compare_query(query: str, title: str, policy: Policy) -> Result:
    check_text(query, "query")
    check_text(title, "title")
    return _compare(query, _comparison_fields(query, policy, is_query=True), title, policy=policy)


def compare_many(
    query: str,
    titles: Iterable[str],
    *,
    diagnostics: Diagnostics | None = None,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> Iterator[Result]:
    """Parse the query once, then stream results in input order."""
    policy = Policy(ignore, tolerance, required)
    yield from _compare_many(query, titles, policy, diagnostics)


def _compare_many(
    query: str,
    titles: Iterable[str],
    policy: Policy,
    diagnostics: Diagnostics | None = None,
    *,
    parsed: dict[str, list[Spec]] | None = None,
) -> Iterator[Result]:
    check_text(query, "query")
    check_collection(titles, "titles")
    if diagnostics is not None:
        if not isinstance(diagnostics, dict):
            raise TypeError("diagnostics must be a dict or None")
        for rule, counters in diagnostics.items():
            if not isinstance(counters, dict) or not all(
                isinstance(counters.get(key), (int, float)) for key in ("calls", "hits", "seconds")
            ):
                raise ValueError(f"diagnostics[{rule!r}] requires numeric calls, hits and seconds")
    if parsed is None:
        parsed = _comparison_fields(
            query, policy, is_query=True, native=diagnostics is None and batchable(titles)
        )
    query_features: Features = {}

    batch: dict[str, BatchRow] = {}
    sources: dict[str, Parsed] = {}
    normalized = ""

    def evaluate(title: str) -> Result:
        return _compare(
            query,
            parsed,
            title,
            diagnostics,
            policy=policy,
            query_features=query_features,
            row=batch.get(title),
            source=sources.get(title),
            normalized=normalized,
        )

    # Do not read ahead from an iterator. Only plain in-memory sequences
    # permit bounded speculation without changing the order of exceptions.
    if (
        engine is None
        or _scanner is None
        or _candidates is None
        or policy.table is not BUILTIN
        or diagnostics is not None
        or not batchable(titles)
    ):
        if diagnostics is not None:
            # Profiling counts depend on the exact LRU access order.
            yield from map(lru_cache(maxsize=256)(evaluate), checked_titles(titles))
            return
        # Fuse indexed validation with iteration. Avoid a second generator
        # and a function call on every cache hit in duplicate-heavy streams.
        recent: dict[str, Result] = {}
        for i, title in enumerate(titles):
            if type(title) is not str:
                check_text(title, "title", i)
            try:
                result = recent[title]
            except KeyError:
                if len(recent) == 256:
                    del recent[next(iter(recent))]
                result = recent[title] = evaluate(title)
            yield result
        return
    if _supports_native_query(parsed):
        yield from _native_many(query, parsed, titles, policy)
        return
    cached = lru_cache(maxsize=256)(evaluate)
    normalized = query.strip() if available else _norm_text(query)
    for start in range(0, len(titles), BLOCK_SIZE):
        block = titles[start : start + BLOCK_SIZE]
        batch.clear()
        sources.clear()
        if all(type(t) is str for t in block):
            unique = list(dict.fromkeys(block))
            try:
                if available:
                    q = _parse_query_cached(normalized)
                    needs = required_features(q)
                    sources = {t: _parse_title_cached(t.strip()) for t in unique}
                    rows = engine.batch(
                        facts(q),
                        unique,
                        [facts(p, needs) for p in sources.values()],
                        _scanner,
                        _candidates.index,
                    )
                else:
                    rows = engine.batch(normalized, unique, _scanner, _candidates.index)
            except (ValueError, OverflowError):
                # Retry lazily so an invalid later title cannot fail an earlier row.
                pass
            else:
                batch.update(zip(unique, rows, strict=True))
        for title in checked_titles(block, start):
            yield cached(title)


def _supports_native_query(parsed: dict[str, list[Spec]]) -> bool:
    return _batch.available and not any(
        (s.attribute == "power" and s.source.endswith(("mW", "MW", "мВт", "МВт")))
        for group in parsed.values()
        for s in group
    )


def _query_facts(text: str) -> object:
    native = _batch.compiler().query_facts(text)
    return native if native is not None else facts(_parse_query_cached(text))


_cached_query_facts = lru_cache(maxsize=_QUERY_PARSE_CACHE_SIZE)(_query_facts)


def _native_inputs(
    query: str, parsed: dict[str, list[Spec]], policy: Policy
) -> tuple[object | None, list[tuple[str, tuple[Spec, ...]]], _batch.Options]:
    fields = [
        (attr, tuple(group))
        for attr, group in parsed.items()
        if attr not in policy.ignore
        and not (
            attr.startswith("total_")
            and attr not in policy.required
            and attr not in policy.tolerance
            and {"count", attr.removeprefix("total_")} & policy.ignore
        )
    ]
    options = _batch.Options(
        query,
        set(policy.ignore),
        set(policy.tolerance),
        set(parsed),
        policy.memory,
        incompatible(query),
    )
    fields.extend((attr, ()) for attr in sorted(policy.required - parsed.keys()))
    try:
        context = _context(query, parsed, policy, policy.ignore)
        q = (_cached_query_facts if len(context) <= _PARSE_CACHE_MAX_TEXT_LENGTH else _query_facts)(
            context
        )
    except (ValueError, OverflowError):
        q = None
    return q, fields, options


def _native_many(
    query: str, parsed: dict[str, list[Spec]], titles: list[str] | tuple[str, ...], policy: Policy
) -> Iterator[Result]:
    """Only materialize public evidence after the worker finishes a row."""
    q, fields, options = _native_inputs(query, parsed, policy)
    applied: tuple[_Rule, ...] = tuple(("required", k, None) for k in sorted(policy.required))
    applied += tuple(("ignored", k, None) for k in parsed if k in policy.ignore)
    compiler = _batch.compiler()

    projection = None
    if _batch.Projection is not None and q is not None:
        try:
            projection = _batch.Projection((Spec, Check, Result), fields, applied, options)
        except UnicodeEncodeError:
            q = None
    else:
        # Native 0.6 returns raw rows.
        wanted = [
            (attr, [(s.attribute, s.value, s.unit, s.source, s.operator) for s in group])
            for attr, group in fields
        ]
        missing = tuple(Check(attr, "unknown", group, ()) for attr, group in fields)
        unknown = Result("unknown", missing, _rules=applied)

    @lru_cache(maxsize=BLOCK_SIZE)
    def fallback(title: str) -> Result:
        return _compare(query, parsed, title, policy=policy)

    def compare_block(block: list[str] | tuple[str, ...], start: int) -> Iterator[Result]:
        try:
            handles = _batch.handles(block, start)
            if projection is not None:
                results, skipped = projection.run(compiler, engine, q, handles)
            else:
                rows = compiler.compare(engine, q, wanted, handles, options)
        except UnicodeEncodeError:
            yield from map(fallback, block)
            return
        if projection is not None:
            for i in skipped:
                results[i] = fallback(block[i])
            yield from results
            return
        for title, row in zip(block, rows, strict=True):
            if row is None:
                yield fallback(title)
                continue
            status, rule, values = row
            checks = missing
            if values:
                checks = tuple(
                    Check(attr, verdict, group, tuple(Spec(*v) for v in actual))
                    for (attr, group), (verdict, actual) in zip(fields, values, strict=True)
                )
            elif not rule:
                yield unknown
                continue
            if rule:
                checks += (
                    Check(
                        rule,
                        "conflict",
                        (Spec(rule, query, "", query),),
                        (Spec(rule, title, "", title),),
                    ),
                )
            yield Result(status, checks, _rules=applied)

    for start in range(0, len(titles), NATIVE_BLOCK_SIZE):
        block = titles[start : start + NATIVE_BLOCK_SIZE]
        if q is None or any(type(t) is not str for t in block):
            yield from map(fallback, checked_titles(block, start))
            continue
        unique = list(dict.fromkeys(block))
        if len(unique) == len(block):
            yield from compare_block(block, start)
        else:
            results = dict(zip(unique, compare_block(unique, start), strict=True))
            yield from map(results.__getitem__, block)
