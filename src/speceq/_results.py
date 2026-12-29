"""Comparison evidence shared by query and product APIs."""

from dataclasses import asdict, dataclass, field
from decimal import Decimal
from math import isfinite
from typing import Literal

from ._spec import Listing, Product, Spec, Status


@dataclass(frozen=True)
class Check:
    """Evidence for a single attribute on both sides of a comparison."""

    attribute: str
    status: Status
    expected: tuple[Spec, ...]
    actual: tuple[Spec, ...]


def _relative_gap(check: Check) -> float | None:
    # Only compare scalar readings in the same canonical unit. Never
    # interpret model numbers, exclusions or range boundaries as quantities.
    if len(check.expected) != 1 or len(check.actual) != 1:
        return None
    left, right = check.expected[0], check.actual[0]
    if not left.unit or left.unit != right.unit or left.operator != "eq" or right.operator != "eq":
        return None
    try:
        x, y = float(left.value), float(right.value)
    except ValueError:
        return None
    if not isfinite(x) or not isfinite(y):
        return None
    scale = max(abs(x), abs(y))
    return abs(x / scale - y / scale) if scale else 0.0


_Rule = tuple[str, str, Decimal | None]


@dataclass(frozen=True)
class Result:
    """Comparison verdict with ordered field checks and applied settings."""

    status: Status
    checks: tuple[Check, ...]
    _rules: tuple[_Rule, ...] = field(default=(), kw_only=True, repr=False)

    @property
    def applied_rules(self) -> dict[str, object]:
        """Report settings actually used. Return a fresh snapshot for cached results."""
        out: dict[str, object] = {}
        for key in ("ignored", "required"):
            names = sorted(name for kind, name, _ in self._rules if kind == key)
            if names:
                out[key] = names
        limits = {
            name: float(value) if Decimal(str(float(value))) == value else str(value)
            for _, name, value in self._rules
            if value is not None
        }
        if limits:
            out["tolerance"] = limits
        return out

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

    @property
    def score(self) -> float:
        """Fraction of all checks that match. This is not a probability."""
        return (
            sum(c.status == "match" for c in self.checks) / len(self.checks) if self.checks else 0.0
        )

    @property
    def coverage(self) -> float:
        """Fraction of checks that reached a definite decision."""
        return (
            sum(c.status != "unknown" for c in self.checks) / len(self.checks)
            if self.checks
            else 0.0
        )

    def features(
        self, left: str | Product | None = None, right: str | Product | None = None
    ) -> dict[str, float]:
        """Add text and identifier similarities when given both original inputs."""
        if (left is None) != (right is None):
            raise TypeError("features() requires both left and right or neither")
        row: dict[str, float] = {}
        matched = conflicts = missing = numeric = 0
        total_gap = max_gap = 0.0
        for c in self.checks:
            key = f"field.{c.attribute}."
            row[key + c.status] = 1
            if c.status == "match":
                matched += 1
            elif c.status == "conflict":
                conflicts += 1
            elif not c.expected or not c.actual:
                missing += 1
                row[key + "missing"] = 1
            gap = _relative_gap(c)
            if gap is not None:
                row[key + "numeric"] = 1
                row[key + "gap"] = gap
                numeric += 1
                total_gap += gap
                max_gap = max(max_gap, gap)
        n = len(self.checks)
        row.update(
            check_count=n,
            matched_count=matched,
            conflict_count=conflicts,
            unknown_count=n - matched - conflicts,
            missing_count=missing,
            score=matched / n if n else 0.0,
            coverage=(matched + conflicts) / n if n else 0.0,
            numeric_count=numeric,
            mean_gap=total_gap / numeric if numeric else 0.0,
            max_gap=max_gap,
        )
        if left is not None and right is not None:
            from ._similarity import add_similarity

            add_similarity(row, left, right)
        return row

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "is_match": self.is_match,
            "has_conflict": self.has_conflict,
            "is_unknown": self.is_unknown,
            "checks": [asdict(c) for c in self.checks],
            **({"applied_rules": self.applied_rules} if self._rules else {}),
        }


Relation = Literal[
    "same", "variant", "related", "accessory", "bundle", "incompatible", "unrelated", "unknown"
]


@dataclass(frozen=True)
class ProductResult(Result):
    """Specification checks plus a symmetric prediction about the two listings."""

    relation: Relation
    relation_reason: str = ""

    def features(
        self, left: Listing | None = None, right: Listing | None = None
    ) -> dict[str, float]:
        """Listing features have no query side. Swapping both inputs preserves values."""
        row = super().features()
        if left is None and right is None:
            return row
        if left is None or right is None:
            raise TypeError("features() requires both left and right or neither")
        from collections.abc import Mapping

        from ._similarity import add_similarity

        if isinstance(left, Mapping) or isinstance(right, Mapping):
            from ._cards import add_card_features

            add_card_features(row, left, right)
        else:
            add_similarity(row, left, right, symmetric=True)
        return row

    @property
    def differences(self) -> list[str]:
        """Confirmed conflicts only. Missing fields are excluded."""
        return [check.attribute for check in self.conflicts]

    def to_dict(self) -> dict[str, object]:
        return {
            **super().to_dict(),
            "relation": self.relation,
            "relation_reason": self.relation_reason,
            "differences": self.differences,
        }
