"""Rule-based, query-directed comparisons with source evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from decimal import Decimal
from functools import lru_cache

from ._attributes import attributes, size_status
from ._constraints import constraint_status
from ._quantities import extract_quantities
from ._rules.engine import Diagnostics, first_conflict_rule
from ._spec import Spec, Status


@dataclass(frozen=True)
class Check:
    attribute: str
    status: Status
    expected: tuple[Spec, ...]
    actual: tuple[Spec, ...]


@dataclass(frozen=True)
class Result:
    status: Status
    checks: tuple[Check, ...]

    @property
    def is_match(self) -> bool:
        """All recognized requirements match and no conflict was detected."""
        return self.status == "match"

    @property
    def has_conflict(self) -> bool:
        """At least one explicit or contextual conflict was detected."""
        return self.status == "conflict"

    @property
    def is_unknown(self) -> bool:
        """The available evidence cannot establish a match or conflict."""
        return self.status == "unknown"

    @property
    def conflicts(self) -> tuple[Check, ...]:
        return tuple(c for c in self.checks if c.status == "conflict")

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "is_match": self.is_match,
            "has_conflict": self.has_conflict,
            "is_unknown": self.is_unknown,
            "checks": [asdict(c) for c in self.checks],
        }


def extract(text: str) -> tuple[Spec, ...]:
    """Return normalized attributes and exact source evidence."""
    return extract_quantities(text) + tuple(attributes(text))


def _group(specs: tuple[Spec, ...]) -> dict[str, list[Spec]]:
    groups: dict[str, list[Spec]] = {}
    for s in specs:
        groups.setdefault(s.attribute, []).append(s)
    return groups


_PHONE = re.compile(r"\b(?:iphone|айфон|pixel|galaxy|samsung\s+s)\s*\d*", re.I)
_DRIVE = re.compile(r"\b(?:ssd|hdd|flash|microsd|накопитель|флешка)\b", re.I)
_UNSUPPORTED_QUANTITY = re.compile(r"(?<!\w)[+-]\d|\d+[.,]\d{7,}")


def _ambiguous_storage(text: str, title: str, left: Spec, right: Spec) -> bool:
    # A small unlabelled capacity often refers to RAM on one side and storage
    # on the other. Defer to the context-sensitive rules in that case.
    if _DRIVE.search(text) or _DRIVE.search(title):
        return False
    small, large = sorted((left, right), key=lambda s: Decimal(s.value))
    return Decimal(small.value) <= 32 and Decimal(large.value) >= 64 and "/" not in small.source


def _compare(
    text: str,
    query: dict[str, list[Spec]],
    title: str,
    diagnostics: Diagnostics | None = None,
    *,
    candidate: dict[str, list[Spec]] | None = None,
) -> Result:
    if candidate is None:
        candidate = _group(extract(title))
    checks = []
    for attr, expected in query.items():
        actual = candidate.get(attr, [])
        left = {s.value for s in expected}
        right = {s.value for s in actual}
        status: Status = "unknown"
        if any(s.operator != "eq" for s in (*expected, *actual)):
            status = constraint_status(expected, actual)
        elif attr == "shoe_size":
            status = size_status(text, title, expected, actual)
        elif len(left) == len(right) == 1:
            status = "match" if left == right else "conflict"
            if attr == "storage" and _ambiguous_storage(text, title, expected[0], actual[0]):
                status = "unknown"
        checks.append(Check(attr, status, tuple(expected), tuple(actual)))
    if not any(c.status == "conflict" for c in checks):
        # Equality checks on raw range endpoints can override valid constraints.
        def context(raw: str, fields: dict[str, list[Spec]]) -> str:
            for values in fields.values():
                for spec in values:
                    if spec.operator != "eq" or spec.attribute == "shoe_size":
                        raw = raw.replace(spec.source, " ")
            return raw.strip()

        rule = first_conflict_rule(context(text, query), context(title, candidate), diagnostics)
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
        if rule:
            checks.append(
                Check(
                    rule, "conflict", (Spec(rule, text, "", text),), (Spec(rule, title, "", title),)
                )
            )
    return _result(checks)


def _result(checks: list[Check]) -> Result:
    statuses = {c.status for c in checks}
    verdict: Status = (
        "conflict" if "conflict" in statuses else "match" if statuses == {"match"} else "unknown"
    )
    return Result(verdict, tuple(checks))


def compare(query: str, title: str) -> Result:
    """Compare only attributes requested by the query. Missing evidence is unknown."""
    return _compare(query, _group(extract(query)), title)


def compare_many(
    query: str, titles: Iterable[str], *, diagnostics: Diagnostics | None = None
) -> Iterator[Result]:
    """Parse the query once, then stream results in input order."""
    if isinstance(titles, str):
        raise TypeError("titles must be an iterable of strings, not a string")
    parsed = _group(extract(query))

    @lru_cache(maxsize=256)
    def evaluate(title: str) -> Result:
        return _compare(query, parsed, title, diagnostics)

    for title in titles:
        yield evaluate(title)
