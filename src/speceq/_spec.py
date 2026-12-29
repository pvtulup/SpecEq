from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Literal

from ._validation import check_text

Status = Literal["match", "conflict", "unknown"]


@dataclass(frozen=True)
class Spec:
    """One requirement or observation with a canonical value and source fragment."""

    attribute: str
    value: str
    unit: str
    source: str
    operator: Literal["eq", "ne", "ge", "gt", "le", "lt", "any"] = "eq"


def _unique(values: Iterable[str]) -> str | None:
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else None


def _single(specs: tuple[Spec, ...], field: str) -> str | None:
    options = [s for s in specs if s.attribute == field]
    if any(s.operator != "eq" for s in options):
        return None
    return _unique(f"{s.value} {s.unit}".strip() for s in options)


@dataclass(frozen=True, slots=True)
class Product:
    """A parsed title. Missing and ambiguous scalar fields are None."""

    original: str
    normalized: str
    category: str | None
    brand: str | None
    model: str | None
    series: str | None
    compatible_with: str | None
    specs: tuple[Spec, ...]
    sku: str | None = None

    def get(self, attribute: str) -> str | None:
        """Return a single exact value with its canonical unit, if available."""
        check_text(attribute, "attribute")
        return _single(self.specs, attribute)

    @property
    def storage(self) -> str | None:
        return self.get("storage")

    @property
    def ram(self) -> str | None:
        return self.get("ram")

    @property
    def vram(self) -> str | None:
        return self.get("vram")

    @property
    def color(self) -> str | None:
        return self.get("color")

    def to_dict(self) -> dict[str, object]:
        """Include JSON-friendly metadata, exact values and full evidence."""
        return {
            "original": self.original,
            "normalized": self.normalized,
            "category": self.category,
            "brand": self.brand,
            "model": self.model,
            "sku": self.sku,
            "series": self.series,
            "compatible_with": self.compatible_with,
            "attributes": {key: self.get(key) for key in sorted({s.attribute for s in self.specs})},
            "specs": [asdict(s) for s in self.specs],
        }


Listing = str | Product | Mapping[str, object]
