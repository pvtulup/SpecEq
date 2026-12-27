from dataclasses import dataclass
from typing import Literal

Status = Literal["match", "conflict", "unknown"]


@dataclass(frozen=True)
class Spec:
    """One requirement or observation with a canonical value and source fragment."""

    attribute: str
    value: str
    unit: str
    source: str
    operator: Literal["eq", "ne", "ge", "gt", "le", "lt", "any"] = "eq"
