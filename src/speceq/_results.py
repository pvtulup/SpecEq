"""Comparison evidence shared by query and product APIs."""

from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Literal

from ._spec import Spec, Status


@dataclass(frozen=True)
class Check:
    """Evidence for a single attribute on both sides of a comparison."""

    attribute: str
    status: Status
    expected: tuple[Spec, ...]
    actual: tuple[Spec, ...]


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
