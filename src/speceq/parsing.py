"""Structured product titles. All Spec.source values refer to normalized text."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace

from ._attributes import _DEVICE
from ._rules.brands import _extract_brands
from ._rules.phones import _phone_galaxy
from ._spec import Spec
from .core import extract
from .normalization import _BRANDS, normalize
from .products import _PATTERNS, _SSD_MODEL

_CPU = re.compile(
    r"\b(?:Ryzen\s+[3579]\s+\d{4}[a-z]{0,3}|(?:Core\s+)?i[3579][ -]\d{4,5}[a-z]{0,3})\b", re.I
)
_GPU = re.compile(r"\b(?:(?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:ti|super|xtx?))?)\b", re.I)
_DDR = re.compile(r"\b(?:LP)?DDR[345](?:X)?\b", re.I)
_SCREEN = re.compile(r"\b(?:FHD|QHD|UHD|HD|4K|8K|\d{3,4} × \d{3,4})\b", re.I)
_INCH = re.compile(r"\b(1[0-9][.,]\d)(?=\s+(?:FHD|HD|UHD|QHD|IPS|OLED)\b)", re.I)
_SERIES = re.compile(
    r"\b(?:TUF Gaming|ROG Strix|ThinkPad|MacBook(?: Air| Pro)?|IdeaPad|Legion)\b", re.I
)
_COMPONENT_BRANDS = {"AMD", "Intel", "NVIDIA"}
_BRAND = re.compile(r"\b(?:" + "|".join(re.escape(s) for s in _BRANDS) + r")\b", re.I)
_ACCESSORY = re.compile(
    r"\b(?:чехол|case|cover|защитное стекло|screen protector|бампер|hülle|funda|etui)\b", re.I
)
_ANDROID = re.compile(
    r"\b(?:Redmi (?:Note )?\d{1,2}[a-z]?|POCO [a-z]\d{1,2}|OnePlus \d{1,2}[a-z]?|"
    r"Honor Magic ?\d{1,2}|Xiaomi \d{1,2}T?|Huawei P\d{2})(?: Pro Max| Pro| Ultra| Lite)?\b",
    re.I,
)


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

    def get(self, attribute: str) -> str | None:
        """Return a single exact value with its canonical unit, if available."""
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
    if re.search(r"\b(?:SSD|HDD|storage|накопитель)$", before, re.I):
        return replace(spec, attribute="storage")
    if re.search(r"\bVRAM$", before, re.I) or re.match(r"VRAM\b", after, re.I):
        return replace(spec, attribute="vram")
    if re.match(r"(?:RAM|(?:LP)?DDR[345]X?)\b", after, re.I):
        return replace(spec, attribute="ram")
    if re.search(r"\b(?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:ti|super|xtx?))?$", before, re.I):
        return replace(spec, attribute="vram")
    if spec.attribute == "ram" or re.search(r"\b(?:LP)?DDR[345]X?$", before, re.I):
        return replace(spec, attribute="ram")
    if re.match(r"(?:SSD|HDD)\b", after, re.I):
        return replace(spec, attribute="storage")
    return spec


def _specs(text: str, category: str | None, model: str | None) -> tuple[Spec, ...]:
    result: list[Spec] = []
    model_end = text.index(model) + len(model) if model and model in text else -1
    offsets: dict[tuple[str, str], int] = {}
    for spec in extract(text):
        if spec.attribute in {"storage", "ram"}:
            key = (spec.attribute if "/" in spec.source else "", spec.source)
            found = re.compile(r"(?<!\d)" + re.escape(spec.source)).search(
                text, offsets.get(key, 0)
            )
            if found:
                start = found.start()
                offsets[key] = start + len(spec.source)
                adjusted = _memory(text, spec, start, model_end)
                if adjusted is not None:
                    result.append(adjusted)
                continue
        result.append(spec)
    for name, pattern in (
        ("cpu", _CPU),
        ("gpu", _GPU),
        ("memory_type", _DDR),
        ("resolution", _SCREEN),
    ):
        for m in pattern.finditer(text):
            if (
                name == "resolution"
                and "×" in m[0]
                and category not in {"monitor", "laptop", "television", "phone"}
            ):
                continue
            value = m[0].upper() if name in {"resolution", "memory_type"} else m[0]
            result.append(Spec(name, value, "", m[0]))
    if category == "laptop" and not any(s.attribute == "diagonal" for s in result):
        for m in _INCH.finditer(text):
            result.append(Spec("diagonal", m[1].replace(",", "."), "in", m[1]))
    if category == "phone" and not any(s.attribute in {"ram", "storage"} for s in result):
        for m in re.finditer(r"(?<![\w/])(\d{1,2})/(64|128|256|512|1024)(?![\w/])", text):
            if m.end(1) != model_end:
                if m[1] not in {"4", "6", "8", "12", "16", "24"}:
                    continue
                result.append(Spec("ram", m[1], "GB", m[0]))
            result.append(Spec("storage", m[2], "GB", m[0]))
    return tuple(result)


def parse(text: str) -> Product:
    """Normalize once and extract product metadata and typed specifications."""
    title = normalize(text)
    series = _unique(m[0] for m in _SERIES.finditer(title))
    devices = _devices(title)
    device = _unique(devices)
    accessory = _ACCESSORY.search(title)
    categories = {k for k, v in _PATTERNS.items() if v.search(title)}
    category: str | None
    if accessory:
        category = "accessory"
    elif "laptop" in categories or series:
        category = "laptop"
    elif re.search(r"\b(?:desktop|компьютер|системный блок|gaming pc)\b", title, re.I):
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
    scope = (
        re.split(r"\b(?:for|для|für|para)\b", title, maxsplit=1, flags=re.I)[0]
        if accessory
        else title
    )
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
    return Product(
        text,
        title,
        category,
        _unique(brands),
        model,
        series,
        device if accessory else None,
        _specs(title, category, model),
    )
