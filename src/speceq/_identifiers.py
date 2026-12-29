"""Labeled identifiers used only for product relationships."""

import re

_CODE = r"[^\W_]+(?:[./_-][^\W_]+)*"

_MPN = r"mpn|part\s+(?:no|number)|p/n|teilenummer|número de pieza"
_SELLER = r"sku|артикул|арт|artikelnummer|art[. -]nr|référence|referencia|ref|nr katalogowy"
_LABEL = re.compile(
    rf"\b(?:(?P<gtin>gtin(?:-?(?:8|12|13|14))?|ean(?:-?(?:8|13))?|upc(?:-a)?)"
    rf"|(?P<mpn>{_MPN})|(?P<sku>{_SELLER}))"
    rf"\b\.?\s*[:=#№-]?\s*(?P<value>{_CODE})",
    re.I,
)


def _gtin(value: str, label: str) -> str | None:
    """Check GS1 lengths and the alternating 1/3 checksum, including the final digit."""
    lengths: tuple[int, ...] = (8, 12, 13, 14)
    if label.startswith("ean"):
        lengths = (8, 13)
    elif label.startswith("upc"):
        lengths = (12,)
    width = re.search(r"\d+$", label)
    if len(value) not in lengths or (width and int(width[0]) != len(value)):
        return None
    if not value.isascii() or not value.isdigit() or not value.strip("0"):
        return None
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(reversed(value)))
    return value.zfill(14) if total % 10 == 0 else None


def identifiers(title: str) -> tuple[str, dict[str, set[str]]]:
    """Keep code digits out of model matching and preserve competing identifiers."""
    codes: dict[str, set[str]] = {}

    def collect(m: re.Match[str]) -> str:
        value = m["value"]
        if not any(c.isdigit() for c in value):
            return m[0]
        if m["gtin"]:
            code = _gtin(value, m["gtin"].lower())
            if code:
                codes.setdefault("GTIN", set()).add(code)
        else:
            kind = "MPN" if m["mpn"] else "SKU"
            codes.setdefault(kind, set()).add(value.casefold() if kind == "MPN" else value)
        return " "

    return _LABEL.sub(collect, title), codes
