"""Structured product titles. All Spec.source values refer to normalized text."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from typing import Any

from . import _batch
from ._attributes import _DEVICE
from ._attributes import _PATTERNS as _ATTRIBUTE_PATTERNS
from ._identifiers import _CODE, identifiers
from ._native import NATIVE_BLOCK_SIZE, _backend, batchable, prefilter
from ._policy import Policy, Tolerance, build_units
from ._quantities import BUILTIN, UnitTable, phone_memory
from ._results import ProductResult, Result
from ._rules.brands import _extract_brands
from ._rules.codes import _KNOWN_BRANDS
from ._rules.engine import Diagnostics
from ._rules.phones import _phone_galaxy
from ._spec import Spec
from ._validation import check_collection, check_text, checked_titles
from .core import _compare_many, _compare_query, _extract
from .normalization import (
    _BRANDS,
    _clean,
    _normalize_batch,
    _normalize_python,
    _normalizer,
    normalize,
)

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
_CATEGORY_ITEMS = tuple(_PATTERNS.items())
_category_filter = prefilter(_CATEGORIES.values())


def _category_patterns(text: str) -> Iterable[tuple[str, re.Pattern[str]]]:
    if _category_filter is None:
        return _CATEGORY_ITEMS
    return (_CATEGORY_ITEMS[i] for i in _category_filter(text))


_SSD_MODEL = re.compile(
    r"\b(?:[89]\d0(?:\s*(?:pro|evo(?:\s*plus)?|qvo))?|sn\d{3,4}x?)\b(?!\s*(?:gb|гб|tb|тб|mb/s|мб/с))",
    re.I,
)


_CPU = re.compile(
    r"\b(?:Ryzen\s+[3579]\s+\d{4}[a-z]{0,3}|(?:Core\s+)?i[3579][ -]\d{4,5}[a-z]{0,3})\b", re.I
)
_GPU = re.compile(r"\b(?:(?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:ti|super|xtx?))?)\b", re.I)
_SCREEN = re.compile(r"\b(?:FHD|QHD|UHD|HD|4K|8K|\d{3,4} × \d{3,4})\b", re.I)
_INCH = re.compile(r"\b(1[0-9][.,]\d)(?=\s+(?:FHD|HD|UHD|QHD|IPS|OLED)\b)", re.I)
_SERIES = re.compile(
    r"\b(?:TUF Gaming|ROG Strix|ThinkPad|MacBook(?: Air| Pro)?|IdeaPad|Legion)\b", re.I
)
_DESKTOP = re.compile(r"\b(?:desktop|компьютер|системный блок|gaming pc)\b", re.I)
_COMPONENT_BRANDS = {"AMD", "Intel", "NVIDIA"}
_BRAND = re.compile(r"\b(?:" + "|".join(re.escape(s) for s in _BRANDS) + r")\b", re.I)
_ACCESSORY = _ATTRIBUTE_PATTERNS["accessory"]
_ANDROID = re.compile(
    r"\b(?:Redmi (?:Note )?\d{1,2}[a-z]?|POCO [a-z]\d{1,2}|OnePlus \d{1,2}[a-z]?|"
    r"Honor Magic ?\d{1,2}|Xiaomi \d{1,2}T?|Huawei P\d{2})(?: Pro Max| Pro| Ultra| Lite)?\b",
    re.I,
)
_FOR = re.compile(r"\b(?:for|для|für|para)\b", re.I)
_LABEL = re.compile(rf"\b(?:sku|артикул|арт|part\s+no|p/n)\b\.?\s*[:=#№-]?\s*({_CODE})", re.I)
_TOKEN = re.compile(rf"(?<!\w){_CODE}(?!\w)")
_NON_SKU = re.compile(
    r"(?:[ireu][3579]-?\d{4,5}[a-z0-9]*|(?:rtx|gtx|rx|lga)-?\d{3,4}[a-z]*|(?:lp)?ddr\d.*|"
    r"(?:iphone|айфон|pixel|galaxy[sam]?|redmi|xiaomi|oneplus)\d.*|"
    r"\d*(?:gb|гб|tb|тб)[/-].*|\d+/\d+(?:gb|гб|tb|тб|r\d+)?|\d+w-\d+|"
    r"\d+(?:\.\d+)?(?:[xх]\d+)*[a-zа-я]{0,4})",
    re.I,
)


def _sku(text: str, scope: str) -> str | None:
    """Keep the original spelling. An explicit label outranks an inferred code."""
    labeled = [m[1] for m in _LABEL.finditer(text) if any(c.isdigit() for c in m[1])]
    if labeled:
        return _unique(labeled)
    candidates = set()
    for m in _TOKEN.finditer(scope):
        token = m[0]
        if not (6 <= len(token) <= 64 and token.isupper()):
            continue
        if sum(c.isdigit() for c in token) < 2 or sum(c.isalpha() for c in token) < 2:
            continue
        if _NON_SKU.fullmatch(token):
            continue
        candidates.add(token)
    return _unique(candidates)


def _devices(title: str) -> list[str]:
    devices = [
        m[0]
        for m in _ANDROID.finditer(title)
        if not re.match(r"\s+(?:GB|TB|W|Hz)\b", title[m.end() :], re.I)
    ]
    for match in _DEVICE.finditer(title):
        name = match[0].removeprefix("Samsung ")
        if name.startswith("S") and not name.startswith("Samsung"):
            name = "Galaxy " + name
        if name.startswith("Galaxy") and re.match(r"\s*FE\b", title[match.end() :], re.I):
            name += " FE"
        elif title[match.end() :].startswith("+"):
            name += " Plus"
        devices.append(name)
    if not devices and (galaxy := _phone_galaxy(title.lower())):
        _, model, variants = galaxy
        devices.append(
            " ".join(
                [
                    "Galaxy",
                    model.upper(),
                    *(v.upper() if v == "fe" else v.title() for v in variants),
                ]
            )
        )
    return devices


_MULTI_TARGET = re.compile(
    r"(?:/|&|\band\b|\bor\b|\bи\b|\bили\b)\s*(?!64\b)"
    r"(?:[sa]?\d{1,2}(?:pro|plus|ultra|max)?|pro|plus|ultra|max)\b(?!\s*(?:GB|TB)\b)",
    re.I,
)
_ITEM = (
    r"(?:(?P<case>case|cover|чехол|чехлом|кейс)|(?P<charger>charger|зарядка|зарядкой|зарядное устройство)"
    r"|(?P<cable>cable|кабель|кабелем)|(?P<protector>screen protector|(?:защитное )?стекло|защитным стеклом))\b"
)
_EXTRA = re.compile(r"(?:\s\+\s*|\+(?!\s)|\s(?:with|с|в комплекте с)\s+)(?:a\s+)?" + _ITEM, re.I)
_NEXT_EXTRA = re.compile(r"\s*(?:[+,]|and\b|и\b)\s*" + _ITEM, re.I)
_INCLUDED = re.compile(r"\s\(?" + _ITEM + r"\s+(?:в комплекте|included)\)?[. ]*$", re.I)


def _split_bundle(title: str) -> tuple[str, tuple[Spec, ...]]:
    """Only split explicit phone add-ons. Leave model suffixes and standalone cases intact."""
    first = _EXTRA.search(title) or _INCLUDED.search(title)
    if not first:
        return title, ()
    base = title[: first.start()]
    if _ACCESSORY.search(base) or not _devices(base):
        return title, ()
    items = []
    match: re.Match[str] | None = first
    while match:
        items.append(str(match.lastgroup))
        end = match.end()
        match = _NEXT_EXTRA.match(title, end)
    if identifiers(title[end:])[0].strip(" .,"):
        return title, ()
    return base, (
        Spec("bundle", " + ".join(sorted(items)), "", title[first.start() : end].strip()),
    )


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


def _memory(text: str, spec: Spec, start: int, model_end: int) -> Spec | None:
    """Use neighboring component labels rather than capacity thresholds."""
    before = text[max(0, start - 36) : start].rstrip()
    after = text[start + len(spec.source) :].lstrip()
    if "/" in spec.source:
        # In iPhone 15/256 GB the first value denotes the model.
        if spec.attribute == "ram" and start + spec.source.index("/") == model_end:
            return None
        return spec
    if spec.attribute != "ram" and re.search(
        r"\b(?:SSD|HDD|storage|накопитель)\s*:?$", before, re.I
    ):
        return replace(spec, attribute="storage")
    if re.search(r"\b(?:VRAM|GDDR[- ]?[3-7]X?)$", before, re.I) or re.match(
        r"(?:VRAM|GDDR[- ]?[3-7]X?)\b", after, re.I
    ):
        return replace(spec, attribute="vram")
    if re.match(r"(?:RAM|(?:LP[- ]?)?DDR[- ]?[2-5][XLT]?)\b", after, re.I):
        return replace(spec, attribute="ram")
    if re.search(r"\b(?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:ti|super|xtx?))?$", before, re.I):
        return replace(spec, attribute="vram")
    if spec.attribute == "ram" or re.search(
        r"\b(?:LP[- ]?)?DDR[- ]?[2-5][XLT]?(?:-\d{4,5})?$", before, re.I
    ):
        return replace(spec, attribute="ram")
    if re.match(r"(?:SSD|HDD)\b", after, re.I):
        return replace(spec, attribute="storage")
    return spec


def _specs(
    text: str, category: str | None, model: str | None, table: UnitTable
) -> tuple[Spec, ...]:
    result: list[Spec] = []
    model_end = text.index(model) + len(model) if model and model in text else -1
    offsets: dict[tuple[str, str], int] = {}
    for spec in _extract(text, table):
        if spec.attribute in {"storage", "ram"}:
            key = (spec.attribute if "/" in spec.source else "", spec.source)
            start = text.find(spec.source, offsets.get(key, 0))
            while start > 0 and text[start - 1].isdecimal():
                start = text.find(spec.source, start + 1)
            if start >= 0:
                offsets[key] = start + len(spec.source)
                adjusted = _memory(text, spec, start, model_end)
                if adjusted is not None:
                    result.append(adjusted)
                continue
        result.append(spec)
    for name, pattern in (
        ("cpu", _CPU),
        ("gpu", _GPU),
        ("resolution", _SCREEN),
    ):
        for m in pattern.finditer(text):
            if (
                name == "resolution"
                and "×" in m[0]
                and category not in {"monitor", "laptop", "television", "phone"}
            ):
                continue
            value = m[0].upper() if name == "resolution" else m[0]
            result.append(Spec(name, value, "", m[0]))
    if category == "laptop" and not any(s.attribute == "diagonal" for s in result):
        for m in _INCH.finditer(text):
            result.append(Spec("diagonal", m[1].replace(",", "."), "in", m[1]))
    if category == "phone" and not any(s.attribute in {"ram", "storage"} for s in result):
        result.extend(phone_memory(text, model_end))
    return tuple(result)


def _parse(text: str, parser: Parser, normalized: str | None = None) -> Product:
    """Normalize once and extract product metadata and typed specifications."""
    if normalized is None:
        normalized = normalize(text)
    title, bundle = _split_bundle(normalized)
    series = _unique(m[0] for m in _SERIES.finditer(title))
    devices = _devices(title)
    device = None if _MULTI_TARGET.search(title) else _unique(devices)
    accessory = bool(_ACCESSORY.search(title))
    custom_categories = parser._categories.find(
        _FOR.split(text, maxsplit=1)[0] if accessory else text
    )
    accessory = accessory or "accessory" in custom_categories
    categories = {k for k, v in _category_patterns(title) if v.search(title)}
    category: str | None
    category_alias = _unique(custom_categories)
    if category_alias in _PATTERNS:
        category = category_alias
    elif accessory:
        category = "accessory"
    elif "laptop" in categories or series:
        category = "laptop"
    elif _DESKTOP.search(title):
        category = "desktop"
    elif devices:
        category = "phone"
    elif _GPU.search(title) and not categories and not _CPU.search(title):
        category = "graphics_card"
    elif _CPU.search(title) and not categories and not _GPU.search(title):
        category = "processor"
    else:
        category = _unique(categories)
    model = device if category == "phone" else None
    if category == "ssd":
        model = _unique(m[0] for m in _SSD_MODEL.finditer(title))
    elif category == "graphics_card":
        model = _unique(m[0] for m in _GPU.finditer(title))
    elif category == "processor":
        model = _unique(m[0] for m in _CPU.finditer(title))
    # In a case listing, brands following "for" belong to the target.
    scope = _FOR.split(title, maxsplit=1)[0] if accessory else title
    raw_scope = _FOR.split(text, maxsplit=1)[0] if accessory else text
    brands = {_BRANDS[m[0].lower()] for m in _BRAND.finditer(scope)}
    if accessory and device:
        if device.startswith("Galaxy"):
            brands.discard("Samsung")
        elif device.startswith("iPhone"):
            brands.discard("Apple")
        elif device.startswith("Pixel"):
            brands.discard("Google")
        else:
            brands.discard(device.split()[0])
    if "Xiaomi" in brands:
        brands -= {"Redmi", "POCO"}
    if category in {"laptop", "desktop"}:
        brands -= _COMPONENT_BRANDS
    if not brands and not accessory and category not in {"laptop", "desktop"}:
        brands = {_BRANDS.get(b, b.title()) for b in _extract_brands(scope.lower())}
    if not brands and device and category == "phone":
        inferred = {"iPhone": "Apple", "Pixel": "Google", "Galaxy": "Samsung"}.get(
            device.split()[0]
        )
        if inferred:
            brands.add(inferred)
    custom_brands = parser._brands.find(raw_scope)
    return Product(
        text,
        normalized,
        category_alias if custom_categories else category,
        _unique(custom_brands or brands),
        model,
        series,
        device if accessory else None,
        _specs(title, category, model, parser._table) + bundle,
        _sku(text, raw_scope),
    )


class _Aliases:
    def __init__(self, entries: Mapping[str, Iterable[str]] | None) -> None:
        self.names: dict[str, str] = {}
        if entries is not None and not isinstance(entries, Mapping):
            raise TypeError("expected a mapping of names to aliases")
        for name, aliases in (entries or {}).items():
            if not isinstance(name, str):
                raise TypeError("expected a string name")
            if isinstance(aliases, str) or not isinstance(aliases, Iterable):
                raise TypeError("expected a collection of aliases for " + name)
            for alias in (name, *aliases):
                if not isinstance(alias, str):
                    raise TypeError("expected a string alias for " + name)
                key = " ".join(alias.casefold().split())
                if not key:
                    raise ValueError("empty name or alias")
                if self.names.setdefault(key, name) != name:
                    raise ValueError(f"ambiguous alias {alias!r}")
        choices = "|".join(re.escape(s) for s in sorted(self.names, key=len, reverse=True))
        self.pattern = re.compile(rf"(?<!\w)(?:{choices})(?!\w)") if choices else None

    def find(self, text: str) -> set[str]:
        if self.pattern is None:
            return set()
        return {self.names[m[0]] for m in self.pattern.finditer(" ".join(text.casefold().split()))}


@lru_cache(maxsize=1)
def _product_parser() -> Any:
    cls = getattr(_backend, "ProductParser", None)
    if cls is None or _normalizer is None:
        return None
    patterns = {
        "brand": _BRAND,
        "label": _LABEL,
        "series": _SERIES,
        "accessory": _ACCESSORY,
        "for": _FOR,
        "android": _ANDROID,
        "cpu": _CPU,
        "gpu": _GPU,
        "resolution": _SCREEN,
    }
    sources = {key: rx.pattern for key, rx in patterns.items()}
    sources.update(
        token=rf"\b{_CODE}\b",
        non_sku=rf"^{_NON_SKU.pattern}$",
        desktop=_DESKTOP.pattern,
    )
    return cls(
        _batch.compiler(),
        (Spec, Product),
        (_BRANDS, {k: _BRANDS.get(k, k.title()) for k in _KNOWN_BRANDS}),
        list(_CATEGORIES.items()),
        sources,
        {
            "extra": _EXTRA.pattern,
            "included": _INCLUDED.pattern,
            "next_extra": "^" + _NEXT_EXTRA.pattern,
            "ssd": _SSD_MODEL.pattern,
            "multi": _MULTI_TARGET.pattern,
            "inch": _INCH.pattern,
        },
    )


class Parser:
    """Reusable parser with local vocabularies and numeric unit conversions."""

    def __init__(
        self,
        *,
        brands: Mapping[str, Iterable[str]] | None = None,
        categories: Mapping[str, Iterable[str]] | None = None,
        attributes: Mapping[str, Mapping[str, object]] | None = None,
    ) -> None:
        self._brands = _Aliases(brands)
        self._categories = _Aliases(categories)
        self._table = build_units(attributes)
        self._builtin = (
            self._table is BUILTIN and not self._brands.names and not self._categories.names
        )

    def parse(self, text: str) -> Product:
        """Parse one title with the configured vocabularies."""
        if self._builtin and type(text) is str and (native := _product_parser()) is not None:
            try:
                product: Product | None = native.parse_clean(_normalizer, text, _clean(text))
            except UnicodeEncodeError:
                product = None
            return product if product is not None else _parse(text, self)
        return _parse(text, self)

    def _policy(
        self,
        ignore: Iterable[str] | None,
        tolerance: Tolerance | None,
        required: Iterable[str] | None,
    ) -> Policy:
        return Policy(ignore, tolerance, required, self._table)

    def compare(
        self,
        query: str,
        title: str,
        *,
        ignore: Iterable[str] | None = None,
        tolerance: Tolerance | None = None,
        required: Iterable[str] | None = None,
    ) -> Result:
        """Check query requirements using this parser's units."""
        return _compare_query(query, title, self._policy(ignore, tolerance, required))

    def compare_many(
        self,
        query: str,
        titles: Iterable[str],
        *,
        diagnostics: Diagnostics | None = None,
        ignore: Iterable[str] | None = None,
        tolerance: Tolerance | None = None,
        required: Iterable[str] | None = None,
    ) -> Iterator[Result]:
        """Stream query comparisons using this parser's units."""
        yield from _compare_many(
            query, titles, self._policy(ignore, tolerance, required), diagnostics
        )

    def compare_products(
        self,
        left: str,
        right: str,
        *,
        ignore: Iterable[str] | None = None,
        tolerance: Tolerance | None = None,
        required: Iterable[str] | None = None,
    ) -> ProductResult:
        """Compare listings using this parser's vocabularies and units."""
        from .products import _compare_products

        return _compare_products(left, right, self._policy(ignore, tolerance, required), self)

    def parse_many(self, titles: Iterable[str]) -> Iterator[Product]:
        """Stream products in input order without materializing the input."""
        check_collection(titles, "titles")
        if _normalize_batch is not None and type(self) is Parser and batchable(titles):
            return self._parse_blocks(titles)
        return map(self.parse, checked_titles(titles))

    def _parse_blocks(self, titles: list[str] | tuple[str, ...]) -> Iterator[Product]:
        assert _normalize_batch is not None
        native = _product_parser() if self._builtin else None
        for start in range(0, len(titles), NATIVE_BLOCK_SIZE):
            block = titles[start : start + NATIVE_BLOCK_SIZE]
            if all(type(t) is str for t in block):
                if native is not None:
                    try:
                        products = native.batch_clean(_normalizer, block)
                    except UnicodeEncodeError:
                        yield from map(self.parse, block)
                    else:
                        for raw, product in zip(block, products, strict=True):
                            yield product if product is not None else _parse(raw, self)
                    continue
                cleaned = [_clean(t) for t in block]
                try:
                    normalized = _normalize_batch(cleaned)
                except UnicodeEncodeError:
                    pass
                else:
                    for raw, clean, value in zip(block, cleaned, normalized, strict=True):
                        yield _parse(
                            raw, self, value if value is not None else _normalize_python(clean)
                        )
                    continue
            yield from map(self.parse, checked_titles(block, start))


_default = Parser()
parse = _default.parse
parse_many = _default.parse_many


def _resolve_parser(parser: Parser | None) -> Parser:
    if parser is None:
        return _default
    if not isinstance(parser, Parser):
        raise TypeError("parser must be a Parser or None")
    return parser
