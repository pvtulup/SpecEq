"""Symmetric comparison of product listing titles."""

import re

from ._attributes import device_specs
from ._rules.brands import _extract_brands
from ._rules.parsing import _norm_text
from ._rules.series import _series_sig
from ._spec import Spec
from .core import Check, Result, _compare, _group, _result, extract

_CATEGORIES = {
    "ssd": r"ssd|твердотельный накопитель",
    "hdd": r"hdd|жесткий диск|hard drive",
    "coffee": r"coffee|кофе|kaffee|café|kawa",
    "tea": r"tea|чай|tee|té|herbata",
    "monitor": r"monitor|монитор",
    "laptop": r"laptop|notebook|ноутбук",
    "phone": r"smartphone|смартфон|phone",
    "television": r"television|tv|телевизор",
    "headphones": r"headphones|наушники",
}
_PATTERNS = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in _CATEGORIES.items()}
_SSD_MODEL = re.compile(
    r"\b(?:[89]\d0(?:\s*(?:pro|evo(?:\s*plus)?|qvo))?|sn\d{3,4}x?)\b(?!\s*(?:gb|гб|tb|тб|mb/s|мб/с))",
    re.I,
)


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


def compare_products(left: str, right: str) -> Result:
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
    return _result([checks[k] for k in sorted(checks)])
