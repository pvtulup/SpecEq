"""Conservative title cleanup using a closed vocabulary of known names."""

import re
import unicodedata
from typing import Protocol

from ._attributes import _PATTERNS, _TERMS
from ._native import _backend
from ._quantities import _LOOKUP, _NUM, _scale, _unit_pattern

_BRANDS = {
    name.lower(): name
    for name in (
        "Apple",
        "Samsung",
        "Google",
        "Xiaomi",
        "Redmi",
        "POCO",
        "Huawei",
        "Honor",
        "OnePlus",
        "ASUS",
        "Lenovo",
        "Acer",
        "Dell",
        "MSI",
        "HP",
        "Kingston",
        "SanDisk",
        "Logitech",
        "Sony",
        "Philips",
        "LG",
        "Bosch",
        "Nike",
        "Adidas",
        "JBL",
        "Intel",
        "AMD",
        "NVIDIA",
        "Crucial",
        "Western Digital",
    )
}
_ALIASES = {
    "самсунг": "Samsung",
    "сяоми": "Xiaomi",
    "ксиаоми": "Xiaomi",
    "эппл": "Apple",
    "эпл": "Apple",
    "хуавей": "Huawei",
    "хонор": "Honor",
    "асус": "ASUS",
    "леново": "Lenovo",
    "сони": "Sony",
    "бош": "Bosch",
    "айфон": "iPhone",
    "iphone": "iPhone",
    "галакси": "Galaxy",
    "galaxy": "Galaxy",
    "пиксель": "Pixel",
    "pixel": "Pixel",
    "macbook": "MacBook",
    "ipad": "iPad",
    "ssd": "SSD",
    "hdd": "HDD",
    "ram": "RAM",
    "озу": "RAM",
    "vram": "VRAM",
    "fhd": "FHD",
    "rtx": "RTX",
    "gtx": "GTX",
    "ryzen": "Ryzen",
}
_WORDS = {**_BRANDS, **_ALIASES}
_RU_KEYS = str.maketrans("йцукенгшщзхъфывапролджэячсмитьбю", "qwertyuiop[]asdfghjkl;'zxcvbnm,.")
_LOOKALIKES = str.maketrans("аеорсхукмт", "aeopcxykmt")
_WORD = re.compile(r"\b[a-zа-яё]+\b", re.I)
_PHONE = re.compile(
    r"\b(?P<family>iphone|айфон|pixel|пиксель|(?:galaxy|галакси)\s*[sс])\s*"
    r"(?P<number>\d{1,2})(?P<variant>\s*(?:(?:pro|про)\s*(?:max|макс)|pro|про|plus|плюс|mini|мини|ultra|ультра|max|макс))?\b",
    re.I,
)
_VARIANTS = {
    "про": "Pro",
    "промакс": "Pro Max",
    "promax": "Pro Max",
    "макс": "Max",
    "плюс": "Plus",
    "мини": "Mini",
    "ультра": "Ultra",
}
_LONG_UNITS = {
    "литр": "л",
    "литра": "л",
    "литров": "л",
    "litre": "l",
    "litres": "l",
    "litro": "l",
    "litros": "l",
    "litr": "l",
    "litry": "l",
    "litrów": "l",
    "liter": "l",
    "liters": "l",
    "грамм": "г",
    "грамма": "г",
    "граммов": "г",
    "килограмм": "кг",
    "килограмма": "кг",
    "килограммов": "кг",
    "гигабайт": "гб",
    "гигабайта": "гб",
    "гигабайтов": "гб",
}
_UNIT_NAMES = "|".join(
    _unit_pattern(u) for u in sorted(set(_LOOKUP) | set(_LONG_UNITS), key=len, reverse=True)
)
_MEASURE = re.compile(rf"(?<![\w.,-])({_NUM})\s*({_UNIT_NAMES})(?!\w)", re.I)
_MULTIPLIER = re.compile(
    rf"(?<![\w-])({_NUM})(?:\s*[хx×*]\s*{_NUM}){{1,2}}(?=$|\s|{_UNIT_NAMES}\b|mm\b|cm\b|мм\b|см\b)",
    re.I,
)
_DISPLAY = {
    "kg": "kg",
    "кг": "kg",
    "l": "L",
    "л": "L",
    "tb": "TB",
    "тб": "TB",
    "gbps": "Gbps",
    "gbit/s": "Gbps",
    "гбит/с": "Gbps",
    "kw": "kW",
    "квт": "kW",
}


def _word(m: re.Match[str]) -> str:
    token = m[0].lower()
    if token in _WORDS:
        return _WORDS[token]
    if token.isascii():
        return m[0]
    if len(token) >= 4 and re.fullmatch("[а-я]+", token):
        return _WORDS.get(token.translate(_RU_KEYS), m[0])
    if re.search("[a-z]", token):
        return _WORDS.get(token.translate(_LOOKALIKES), m[0])
    return m[0]


def _phone(m: re.Match[str]) -> str:
    family = m["family"].lower()
    prefix = _ALIASES.get(family, "Galaxy S")
    base = prefix + ("" if prefix == "Galaxy S" else " ") + m["number"]
    suffix = "".join((m["variant"] or "").lower().split())
    return base + (" " + _VARIANTS.get(suffix, suffix.title()) if suffix else "")


def _measure(m: re.Match[str]) -> str:
    token = m[2].lower()
    key = _LONG_UNITS.get(token, token)
    attr, unit, _ = _LOOKUP[key]
    if attr == "diagonal":
        return _scale(m[1], 1) + '"'
    if unit == "W" and re.match(r"\s*[-–]?\s*\d", m.string[m.end() :]):
        return m[0]
    return _scale(m[1], 1) + " " + _DISPLAY.get(key, unit)


class _Normalizer(Protocol):
    def normalize(self, text: str) -> str | None: ...


def _make_normalizer() -> _Normalizer | None:
    cls = getattr(_backend, "Normalizer", None)
    if cls is None or not hasattr(getattr(_backend, "ProductParser", None), "batch_clean"):
        return None
    units = {}
    for symbol in (*_LOOKUP, *_LONG_UNITS):
        key = _LONG_UNITS.get(symbol, symbol)
        attr, unit, _ = _LOOKUP[key]
        units[symbol] = '"' if attr == "diagonal" else " " + _DISPLAY.get(key, unit)
    fn: _Normalizer = cls(
        _WORDS,
        (_RU_KEYS, _LOOKALIKES),
        _VARIANTS,
        units,
        [name.title() for name in _TERMS["color"]],
        (
            _PHONE.pattern,
            _PATTERNS["color"].pattern,
            rf"({_NUM})\s*({_UNIT_NAMES})",
            _MULTIPLIER.pattern,
        ),
    )
    return fn


_normalizer = _make_normalizer()
_normalize = _normalizer.normalize if _normalizer else None
_normalize_batch = getattr(_normalizer, "batch", None)


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).replace("\u200b", " ").split())


def normalize(text: str) -> str:
    """Canonicalize known spellings without translating arbitrary text or guessing typos."""
    if not isinstance(text, str):
        raise TypeError("expected a string")
    text = _clean(text)
    if _normalize is not None:
        try:
            result = _normalize(text)
        except UnicodeEncodeError:
            result = None
        if result is not None:
            return result
    return _normalize_python(text)


def _normalize_python(text: str) -> str:
    text = _WORD.sub(_word, text)
    text = _PHONE.sub(_phone, text)
    text = re.sub(r"\b(RTX|GTX)\s*(\d{4})\b", lambda m: m[1].upper() + " " + m[2], text, flags=re.I)
    text = re.sub(r"\bчерн\.(?=\s|$)", "Black", text, flags=re.I)
    colors = tuple(_TERMS["color"])
    text = _PATTERNS["color"].sub(lambda m: colors[int(str(m.lastgroup)[1:])].title(), text)
    text = _MULTIPLIER.sub(lambda m: re.sub(r"\s*[хx×*]\s*", " × ", m[0], flags=re.I), text)
    text = re.sub(r"(?<=\d)\s*/\s*(?=\d)", "/", text)
    return _MEASURE.sub(_measure, text)
