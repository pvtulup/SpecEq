"""Adapt catalog records to the existing symmetric product comparison."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace

from ._identifiers import _gtin, identifiers
from ._spec import Listing, Product, Spec
from .parsing import _CATALOG_BRANDS, Parser, _default

_KEYS = {"title", "brand", "category", "model", "sku", "gtin", "mpn", "description", "attributes"}
_WORDS = re.compile(r"[^\W_]+")


@dataclass
class Card:
    product: Product
    ids: dict[str, set[str]]
    explicit: dict[str, Spec]
    description: str


def _text(value: object, key: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string")
    return value.strip()


def _attribute(parser: Parser, field: str, value: str) -> Spec:
    text = value
    if field == "diagonal" and value.endswith(" in"):
        text += "ch"
    specs = parser.parse(text).specs
    choices = [s for s in specs if s.attribute == field]
    if not choices and field in {"ram", "vram"}:
        choices = [s for s in specs if s.attribute == "storage"]
    if not choices and field in {"total_volume", "total_mass"}:
        choices = [s for s in specs if s.attribute == field.removeprefix("total_")]
    if len(choices) != 1 or choices[0].operator != "eq":
        raise ValueError(
            f"expected a single {field} value with its unit where applicable: {value!r}"
        )
    return replace(choices[0], attribute=field, source=value)


def card(value: Listing, name: str, parser: Parser = _default, *, read_specs: bool = True) -> Card:
    if isinstance(value, Product):
        _, codes = identifiers(value.original)
        return Card(value, codes, {}, "")
    fields: Mapping[str, object]
    if isinstance(value, str):
        fields = {"title": value}
    elif isinstance(value, Mapping) and value:
        fields = value
    else:
        raise TypeError(f"{name} must be a string, Product or non-empty mapping")
    for key in fields:
        if key not in _KEYS:
            raise ValueError(f"unsupported {name} field: {key!r}")

    def text(key: str) -> str:
        return _text(fields.get(key), f"{name}.{key}")

    title, ids = identifiers(text("title"))
    p = parser.parse(title)
    for key in ("gtin", "mpn", "sku"):
        code = text(key)
        if not code:
            continue
        if key == "gtin":
            valid = _gtin(code, "gtin")
            if not valid:
                raise ValueError(f"invalid {name}.gtin")
            code = valid
        ids[key.upper()] = {code.casefold() if key == "mpn" else code}
    explicit = {}
    attrs = fields.get("attributes", {}) if read_specs else {}
    if not isinstance(attrs, Mapping):
        raise TypeError(f"{name}.attributes must be a mapping")
    for field, raw in attrs.items():
        if not isinstance(field, str):
            raise TypeError(f"{name}.attributes keys must be strings")
        if v := _text(raw, f"{name}.attributes.{field}"):
            explicit[field] = _attribute(parser, field, v)
    specs = tuple(s for s in p.specs if s.attribute not in explicit) + tuple(explicit.values())
    brand = text("brand")
    if brand:
        brand = parser._brands.names.get(
            brand.casefold(), _CATALOG_BRANDS.get(brand.lower(), brand)
        )
    category = text("category")
    if category:
        category = parser._categories.names.get(category.casefold(), category.casefold())
    sku = ids.get("SKU", set())
    p = replace(
        p,
        brand=brand or p.brand,
        category=category or p.category,
        model=text("model") or p.model,
        sku=next(iter(sku)) if len(sku) == 1 else p.sku,
        specs=specs,
    )
    for key in ("brand", "model", "category"):
        if text(key):
            label = getattr(p, key)
            explicit[key] = Spec(key, label.casefold(), "", text(key))
    return Card(p, ids, explicit, text("description"))


def add_card_features(row: dict[str, float], left: Listing, right: Listing) -> None:
    from ._similarity import _jaccard, add_similarity

    a, b = card(left, "left", read_specs=False), card(right, "right", read_specs=False)
    add_similarity(
        row, a.product, b.product, symmetric=True, descriptions=(a.description, b.description)
    )
    for key in ("gtin", "mpn"):
        x, y = a.ids.get(key.upper(), set()), b.ids.get(key.upper(), set())
        row[key + ".available"] = int(len(x) == len(y) == 1)
        row[key + ".exact"] = int(len(x) == 1 and x == y)
    if a.description or b.description:
        lhs = set(_WORDS.findall(a.description.casefold()))
        rhs = set(_WORDS.findall(b.description.casefold()))
        row["description.available"] = int(bool(lhs and rhs))
        row["description.jaccard"] = _jaccard(lhs, rhs)
