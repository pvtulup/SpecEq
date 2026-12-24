"""Symmetric comparison of product listing titles."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from ._attributes import device_specs
from ._identifiers import identifiers
from ._policy import Policy, Tolerance
from ._rules.brands import _extract_brands
from ._rules.parsing import _EVALUATION_CACHE, _norm_text
from ._rules.series import _series_sig
from ._spec import Spec
from .core import Check, Result, _compare, _comparison_fields, _result
from .parsing import (
    _MULTI_TARGET,
    _SSD_MODEL,
    Parser,
    Product,
    _category_patterns,
    _default,
    _split_bundle,
)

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


_VARIANT_FIELDS = {
    "color",
    "storage",
    "ram",
    "vram",
    "material",
    "clothing_size",
    "panel_type",
    "shoe_size",
    "condition",
    "grade",
}


def _key(name: str) -> str:
    return "".join(name.casefold().split())


def _family(model: str) -> str:
    return re.split(r"\d", _key(model), maxsplit=1)[0]


def _relation(
    a: Product,
    b: Product,
    result: Result,
    left: dict[str, set[str]],
    right: dict[str, set[str]],
    policy: Policy,
) -> tuple[Relation, str]:
    missing = [
        c.attribute
        for c in result.checks
        if c.attribute in policy.required and c.status == "unknown"
    ]
    if missing and not result.has_conflict:
        return "unknown", f"Missing or ambiguous required fields: {', '.join(missing)}."
    if any(
        p.category in {"phone", "accessory"} and _MULTI_TARGET.search(p.normalized) for p in (a, b)
    ):
        return "unknown", "Multiple possible target models."
    if any(
        len({s.value for s in p.specs if s.attribute == field}) > 1
        for p in (a, b)
        for field in ("condition", "grade")
        if field not in policy.ignore
    ):
        return "unknown", "Multiple condition or grade labels in one title."
    if (a.category == "accessory") != (b.category == "accessory"):
        accessory, device = (a, b) if a.category == "accessory" else (b, a)
        target = accessory.compatible_with
        if not target or device.category != "phone" or not device.model:
            return "unknown", "Missing accessory target or device model."
        if _key(target) == _key(device.model):
            return "accessory", f"Accessory targets {target}."
        return "incompatible", f"Accessory targets {target} instead of {device.model}."

    # Compare like with like. A weaker identifier cannot overrule a stronger one.
    kind = ""
    matched = False
    for name in ("GTIN", "MPN", "SKU"):
        if len(left.get(name, ())) > 1 or len(right.get(name, ())) > 1:
            return "unknown", f"Multiple {name} values in one title."
        if name in left and name in right:
            kind, matched = name, left[name] == right[name]
            break

    model_a, model_b = a.model or a.compatible_with, b.model or b.compatible_with
    different_model = bool(model_a and model_b and _key(model_a) != _key(model_b))
    different_brand = bool(a.brand and b.brand and a.brand != b.brand)
    different_category = bool(a.category and b.category and a.category != b.category)
    conflicts = {c.attribute for c in result.conflicts}
    if conflicts == {"measure"} and a.category == "phone" and a.storage and b.storage:
        conflicts = {k for k in ("ram", "storage") if a.get(k) != b.get(k)} or conflicts
    if (
        matched
        and kind != "SKU"
        and (conflicts or different_model or different_brand or different_category)
    ):
        fields = ", ".join(sorted(conflicts)) or (
            "model" if different_model else "brand" if different_brand else "category"
        )
        return "unknown", f"Matching {kind} conflicts with {fields}."
    if different_category:
        return "unrelated", "Different product categories."
    if different_brand:
        if not (a.category and b.category):
            return "unknown", "Different brands without confirmed product categories."
        if {a.brand, b.brand} <= {"Xiaomi", "Redmi", "POCO"}:
            return "unknown", "Brand and sub-brand may overlap."
        return "unrelated", "Different brands."
    if any(
        s.operator != "eq" and s.attribute not in policy.ignore for p in (a, b) for s in p.specs
    ):
        return "unknown", "A constraint or alternative leaves the configuration open."
    if matched and not conflicts and not different_model:
        return "same", f"Matching {kind}."
    if a.category == b.category == "accessory":
        return "unknown", "The target alone cannot identify an accessory."
    consistent = all(c.status == "match" or c.attribute == "identity" for c in result.checks)
    if a.model and b.model:
        if different_model:
            if a.category == b.category and _family(a.model) == _family(b.model):
                return "related", "Different models in the same family."
            return "unknown", "No shared model family established."
        if "bundle" in conflicts:
            return "bundle", "Same model, different listed accessories."
        if conflicts and conflicts <= _VARIANT_FIELDS:
            return "variant", f"Same model, different {', '.join(sorted(conflicts))}."
    if kind and not matched:
        return "unknown", f"Different {kind} values."
    if not a.model or not b.model:
        if a.sku and a.sku == b.sku and not (a.model or b.model) and consistent:
            return "same", "Matching inferred product code."
        return "unknown", "No shared model or identifier."
    if a.sku and b.sku and a.sku != b.sku:
        return "unknown", "Different inferred product codes."
    allowed = policy.ignore | {
        c.attribute
        for c in result.checks
        if c.attribute in policy.tolerance and c.status == "match"
    }
    if consistent and all(a.get(k) == b.get(k) for k in _VARIANT_FIELDS - allowed):
        if any(a.get(k) != b.get(k) for k in allowed):
            return "same", "Same model under the selected comparison settings."
        return "same", "Same model and consistent specifications."
    return "unknown", "Model matches but specifications are incomplete or inconsistent."


def _fields(text: str, policy: Policy, parser: Parser) -> dict[str, list[Spec]]:
    fields = _comparison_fields(text, policy)
    devices = list(device_specs(text))
    if devices:
        fields["device"] = devices
    elif sigs := _series_sig(_norm_text(text)):
        fields["series_model"] = [
            Spec("series_model", " ".join(filter(None, (name, *parts))), "", text)
            for name, parts in sigs
        ]
    categories = [
        Spec("category", name, "", m[0])
        for name, rx in _category_patterns(text)
        if (m := rx.search(text))
    ]
    if devices and "accessory" not in fields:
        categories = [Spec("category", "phone", "", devices[0].source)]
    if names := parser._categories.find(text):
        categories = [Spec("category", name, "", text) for name in sorted(names)]
    if categories:
        fields["category"] = categories
        if not devices and (brands := _extract_brands(_norm_text(text))):
            fields["brand"] = [Spec("brand", name, "", text) for name in sorted(brands)]
    if "accessory" not in fields and (custom := parser._brands.find(text)):
        fields["brand"] = [Spec("brand", name, "", text) for name in sorted(custom)]
    if any(c.value == "ssd" for c in categories):
        codes = [
            Spec("drive_model", "".join(m[0].lower().split()), "", m[0])
            for m in _SSD_MODEL.finditer(text)
        ]
        if codes:
            fields["drive_model"] = codes
    return fields


def _compare_fields(left: str, right: str, policy: Policy, parser: Parser) -> Result:
    """Compare two title strings. Reversing them swaps evidence but preserves status."""
    left, left_bundle = _split_bundle(left)
    right, right_bundle = _split_bundle(right)
    a, b = _fields(left, policy, parser), _fields(right, policy, parser)
    forward = _compare(left, a, right, candidate=b, policy=policy, symmetric=True)
    reverse = _compare(right, b, left, candidate=a, policy=policy, symmetric=True)
    checks = {c.attribute: c for c in forward.checks}
    if left_bundle or right_bundle:
        equal = [s.value for s in left_bundle] == [s.value for s in right_bundle]
        checks["bundle"] = Check(
            "bundle", "match" if equal else "conflict", left_bundle, right_bundle
        )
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
    if (
        not model
        and not policy.table.fields.intersection(checks)
        and ("category" not in checks or not detail)
    ):
        checks["identity"] = Check("identity", "unknown", (), ())
    rules = (
        tuple(sorted(set(forward._rules + reverse._rules)))
        if forward._rules or reverse._rules
        else ()
    )
    return _result([checks[k] for k in sorted(checks)], rules)


def compare_products(
    left: str,
    right: str,
    *,
    ignore: Iterable[str] | None = None,
    tolerance: Tolerance | None = None,
    required: Iterable[str] | None = None,
) -> ProductResult:
    """Keep original specification evidence and explain the symmetric relationship."""
    return _compare_products(left, right, Policy(ignore, tolerance, required))


def _compare_products(
    left: str, right: str, policy: Policy, parser: Parser = _default
) -> ProductResult:
    token = _EVALUATION_CACHE.set({})
    try:
        result = _compare_fields(left, right, policy, parser)
        a, left_ids = identifiers(left)
        b, right_ids = identifiers(right)
        evidence = result if (a, b) == (left, right) else _compare_fields(a, b, policy, parser)
        relation, reason = _relation(
            parser.parse(a), parser.parse(b), evidence, left_ids, right_ids, policy
        )
        return ProductResult(result.status, result.checks, relation, reason, _rules=result._rules)
    finally:
        _EVALUATION_CACHE.reset(token)
