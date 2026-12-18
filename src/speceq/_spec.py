from dataclasses import dataclass
from typing import Literal

Status = Literal["match", "conflict", "unknown"]


@dataclass(frozen=True)
class Spec:
    attribute: str
    value: str
    unit: str
    source: str
    operator: Literal["eq", "ne", "ge", "gt", "le", "lt", "any"] = "eq"
