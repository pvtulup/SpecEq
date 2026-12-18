"""Rule-based, query-directed comparisons with source evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from decimal import Context, Decimal, localcontext
from functools import lru_cache
from typing import Literal

from ._rules.engine import Diagnostics, first_conflict_rule

Status = Literal["match", "conflict", "unknown"]


@dataclass(frozen=True)
class Spec:
    attribute: str
    value: str
    unit: str
    source: str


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


_NUM = r"\d{1,9}(?:[.,]\d{1,6})?"
_X = r"\s*[xх×*]\s*"
_START = r"(?<![\w.,+-])"
_UNITS = {
    "kg кг": ("mass", "g", 1000),
    "g г гр": ("mass", "g", 1),
    "ml мл": ("volume", "ml", 1),
    "l л": ("volume", "ml", 1000),
    "tb тб": ("storage", "GB", 1000),
    "gb гб": ("storage", "GB", 1),
    "mah мач": ("battery", "mAh", 1),
    "hz гц": ("frequency", "Hz", 1),
    "w вт": ("power", "W", 1),
    "kw квт": ("power", "W", 1000),
}
_LOOKUP = {u: info for aliases, info in _UNITS.items() for u in aliases.split()}
_AMOUNT = re.compile(
    rf"{_START}(?:(?P<count>\d{{1,5}}){_X})?(?P<num>{_NUM})\s*"
    rf"(?P<unit>{'|'.join(_LOOKUP)})(?:{_X}(?P<after>\d{{1,5}})(?:\s*(?:шт|pcs))?)?(?!\w)",
    re.I,
)
_MEMORY = re.compile(rf"{_START}(\d{{1,3}})\s*/\s*(\d{{1,4}})\s*(gb|гб|tb|тб)(?!\w)", re.I)
_SIZE = re.compile(
    rf"{_START}({_NUM}){_X}({_NUM})(?:{_X}({_NUM}))?\s*(mm|мм|cm|см|m|м)(?!\w)", re.I
)
_TIRE = re.compile(rf"{_START}(\d{{3}})\s*/\s*(\d{{2}})\s*[rр](\d{{2}})(?!\d)", re.I)
_OIL = re.compile(rf"{_START}(0|5|10|15|20|25)\s*w\s*[-–‑]?\s*(16|20|30|40|50|60)(?!\w)", re.I)
_RAM = r"(?:ram|озу)"
_COUNT = re.compile(rf"{_START}(\d{{1,5}})\s*(?:шт(?:ук[аи]?)?|pcs|pieces)(?!\w)", re.I)


def _scale(value: str, multiplier: int) -> str:
    # Input grammar bounds the product to fewer than 28 significant digits.
    with localcontext(Context(prec=28)):
        number = Decimal(value.replace(",", ".")) * multiplier
        return format(number.normalize(), "f")


def extract(text: str) -> tuple[Spec, ...]:
    """Return recognized values, normalized units and exact matching substrings."""
    if not isinstance(text, str):
        raise TypeError("expected a string")
    specs: list[Spec] = []
    # Consume compound forms first, so 8/256 GB is never parsed as two drives.
    remaining = text
    for pattern in (_TIRE, _OIL, _SIZE, _MEMORY, _AMOUNT, _COUNT):
        spans = []
        for m in pattern.finditer(remaining):
            source = text[m.start() : m.end()]
            spans.append(m.span())
            if pattern is _TIRE:
                specs.append(Spec("tire", f"{m[1]}/{m[2]} R{m[3]}", "", source))
            elif pattern is _OIL:
                specs.append(Spec("viscosity", f"{m[1]}W-{m[2]}", "", source))
            elif pattern is _SIZE:
                factor = {"mm": 1, "мм": 1, "cm": 10, "см": 10, "m": 1000, "м": 1000}[m[4].lower()]
                dims = "x".join(_scale(s, factor) for s in m.groups()[:3] if s)
                specs.append(Spec("dimensions", dims, "mm", source))
            elif pattern is _MEMORY:
                specs.append(Spec("ram", _scale(m[1], 1), "GB", source))
                specs.append(Spec("storage", _scale(m[2], _LOOKUP[m[3].lower()][2]), "GB", source))
            elif pattern is _COUNT:
                specs.append(Spec("count", str(int(m[1])), "pcs", source))
            else:
                attr, unit, factor = _LOOKUP[m["unit"].lower()]
                count = m["count"] or m["after"]
                if attr == "storage":
                    before = text[max(0, m.start() - 12) : m.start()]
                    after = text[m.end() : m.end() + 12]
                    if re.match(rf"\s*{_RAM}\b", after, re.I) or (
                        re.search(rf"\b{_RAM}\s*:?\s*$", before, re.I)
                        and not re.search(r"\d\s*(?:gb|гб)\s*(?:ram|озу)\s*$", before, re.I)
                    ):
                        attr = "ram"
                value = _scale(m["num"], factor)
                specs.append(Spec(attr, value, unit, source))
                if count:
                    specs.append(Spec("count", str(int(count)), "pcs", source))
        if spans:
            chars = list(remaining)
            for start, end in spans:
                chars[start:end] = ["#"] * (end - start)
            remaining = "".join(chars)
    # A separate count can qualify a single amount, e.g. "500 ml, 6 pcs".
    counts = [s for s in specs if s.attribute == "count"]
    amounts = [s for s in specs if s.attribute in ("mass", "volume")]
    if len(counts) == len(amounts) == 1:
        amount, count_spec = amounts[0], counts[0]
        evidence = amount.source if count_spec.source == amount.source else text
        total = _scale(amount.value, int(count_spec.value))
        specs.append(Spec("total_" + amount.attribute, total, amount.unit, evidence))
    return tuple(specs)


def _group(specs: tuple[Spec, ...]) -> dict[str, list[Spec]]:
    groups: dict[str, list[Spec]] = {}
    for s in specs:
        groups.setdefault(s.attribute, []).append(s)
    return groups


_PHONE = re.compile(r"\b(?:iphone|айфон|pixel|galaxy|samsung\s+s)\s*\d*", re.I)
_CASE = re.compile(r"\b(?:чехол|бампер|case|cover)\b", re.I)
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
    text: str, query: dict[str, list[Spec]], title: str, diagnostics: Diagnostics | None = None
) -> Result:
    candidate = _group(extract(title))
    checks = []
    for attr, expected in query.items():
        actual = candidate.get(attr, [])
        left = {s.value for s in expected}
        right = {s.value for s in actual}
        status: Status = "unknown"
        if len(left) == len(right) == 1:
            status = "match" if left == right else "conflict"
            if attr == "storage" and _ambiguous_storage(text, title, expected[0], actual[0]):
                status = "unknown"
        checks.append(Check(attr, status, tuple(expected), tuple(actual)))
    if not any(c.status == "conflict" for c in checks):
        rule = first_conflict_rule(text, title, diagnostics)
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
            and _CASE.search(title)
            and not _CASE.search(text)
        ):
            rule = "accessory"
        if rule:
            checks.append(
                Check(
                    rule, "conflict", (Spec(rule, text, "", text),), (Spec(rule, title, "", title),)
                )
            )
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
