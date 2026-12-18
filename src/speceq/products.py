"""Symmetric comparison of product listing titles."""

import re
from dataclasses import dataclass
from typing import Literal

from ._attributes import device_specs
from ._rules.brands import _extract_brands
from ._rules.parsing import _norm_text
from ._rules.series import _series_sig
from ._spec import Spec
from .core import Check, Result, _compare, _group, _result, extract
from .parsing import _PATTERNS, _SSD_MODEL, Product, parse

Relation = Literal[
    "same", "variant", "related", "accessory", "incompatible", "unrelated", "unknown"
]


@dataclass(frozen=True)
class ProductResult(Result):
    """Specification checks plus a symmetric prediction about the two listings."""

    relation: Relation

    @property
    def differences(self) -> list[str]:
        """Confirmed conflicts only. Missing fields are excluded."""
        return [check.attribute for check in self.conflicts]

    def to_dict(self) -> dict[str, object]:
        return {**super().to_dict(), "relation": self.relation, "differences": self.differences}


_VARIANT_FIELDS = {"color", "storage", "ram", "vram", "material", "shoe_size"}
_MULTI_TARGET = re.compile(
    r"(?:/|&|\band\b|\bи\b)\s*(?:[1-5]?\d(?:pro|plus|ultra|max)?|pro|plus|ultra|max)\b(?!\s*(?:GB|TB)\b)",
    re.I,
)


def _key(name: str) -> str:
    return "".join(name.casefold().split())


def _family(model: str) -> str:
    return re.split(r"\d", _key(model), maxsplit=1)[0]


def _relation(a: Product, b: Product, result: Result) -> Relation:
    if any(
        p.category in {"phone", "accessory"} and _MULTI_TARGET.search(p.normalized) for p in (a, b)
    ):
        return "unknown"
    if "accessory" in (a.category, b.category):
        if a.category == b.category:
            # A common target does not identify a particular case or protector.
            return "unknown"
        accessory, device = (a, b) if a.category == "accessory" else (b, a)
        target = accessory.compatible_with
        if not target or device.category != "phone" or not device.model:
            return "unknown"
        return "accessory" if _key(target) == _key(device.model) else "incompatible"

    if a.category and b.category and a.category != b.category:
        return "unrelated"
    if a.category and b.category and a.brand and b.brand and a.brand != b.brand:
        if {a.brand, b.brand} <= {"Xiaomi", "Redmi", "POCO"}:
            return "unknown"
        return "unrelated"
    consistent = all(c.status == "match" or c.attribute == "identity" for c in result.checks)
    if any(s.operator != "eq" for p in (a, b) for s in p.specs):
        return "unknown"
    if not a.model or not b.model:
        if a.sku and a.sku == b.sku and not (a.model or b.model) and consistent:
            return "same"
        return "unknown"
    if _key(a.model) != _key(b.model):
        if a.category == b.category and _family(a.model) == _family(b.model):
            return "related"
        return "unknown"
    conflicts = {c.attribute for c in result.conflicts}
    if conflicts and conflicts <= _VARIANT_FIELDS:
        return "variant"
    # The legacy comparator reports unitless phone pairs as a generic measure.
    if conflicts == {"measure"} and a.category == "phone" and a.storage and b.storage:
        if (a.ram, a.storage) != (b.ram, b.storage):
            return "variant"
    if a.sku and b.sku and a.sku != b.sku:
        return "unknown"
    if consistent and all(a.get(k) == b.get(k) for k in _VARIANT_FIELDS):
        return "same"
    return "unknown"


def _fields(text: str) -> dict[str, list[Spec]]:
    fields = _group(extract(text))
    devices = list(device_specs(text))
    if devices:
        fields["device"] = devices
    elif sigs := _series_sig(_norm_text(text)):
        fields["series_model"] = [
            Spec("series_model", " ".join(filter(None, (name, *parts))), "", text)
            for name, parts in sigs
        ]
    categories = [
        Spec("category", name, "", m[0]) for name, rx in _PATTERNS.items() if (m := rx.search(text))
    ]
    if devices and "accessory" not in fields:
        categories = [Spec("category", "phone", "", devices[0].source)]
    if categories:
        fields["category"] = categories
        if not devices and (brands := _extract_brands(_norm_text(text))):
            fields["brand"] = [Spec("brand", name, "", text) for name in sorted(brands)]
    if any(c.value == "ssd" for c in categories):
        codes = [
            Spec("drive_model", "".join(m[0].lower().split()), "", m[0])
            for m in _SSD_MODEL.finditer(text)
        ]
        if codes:
            fields["drive_model"] = codes
    return fields


def compare_products(left: str, right: str) -> ProductResult:
    """Compare two title strings. Reversing them swaps evidence but preserves status."""
    a, b = _fields(left), _fields(right)
    forward = _compare(left, a, right, candidate=b)
    reverse = _compare(right, b, left, candidate=a)
    checks = {c.attribute: c for c in forward.checks}
    # Both directions can report the same contextual rule. Keep one piece
    # of evidence per field, in the caller's original left/right order.
    severity = {"match": 0, "unknown": 1, "conflict": 2}
    for c in reverse.checks:
        previous = checks.get(c.attribute)
        if previous is None or severity[c.status] > severity[previous.status]:
            checks[c.attribute] = Check(c.attribute, c.status, c.actual, c.expected)
    # A shared color or quantity alone is weak evidence for product identity.
    model = any(key in checks for key in ("device", "series_model", "drive_model"))
    detail = checks.keys() - {"category", "brand", "color", "condition"}
    if not model and ("category" not in checks or not detail):
        checks["identity"] = Check("identity", "unknown", (), ())
    result = _result([checks[k] for k in sorted(checks)])
    return ProductResult(result.status, result.checks, _relation(parse(left), parse(right), result))
