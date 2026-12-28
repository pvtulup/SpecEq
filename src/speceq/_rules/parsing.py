import os
import re
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, TypeVar, cast

from .._native import _backend, prefilter, tokenize
from .._spec import Spec

_DASHES = str.maketrans(
    {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00ad": "-",
        "\u2044": "/",
        "\u00d7": "x",
    }
)


_CYR_TO_LAT_IN_CODES = str.maketrans(
    {
        "а": "a",
        "в": "b",
        "с": "c",
        "е": "e",
        "к": "k",
        "м": "m",
        "н": "h",
        "о": "o",
        "р": "p",
        "т": "t",
        "у": "y",
        "х": "x",
    }
)


_NUM = r"[+-]?\d+(?:[.,]\d+)?"


_WORD_RE = re.compile(r"[a-zа-яё]+|\d+(?:[.,]\d+)?|[a-zа-яё]*\d+[a-zа-яё]*", re.I)


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except ValueError:
        return default
    return min(maximum, max(minimum, value))


# Queries are small and frequently reused, while catalog titles have a much
# longer tail. Keep their lifecycles separate so title churn cannot evict hot
# queries or retain an unnecessarily large mixed cache.
_QUERY_PARSE_CACHE_SIZE = _bounded_env_int("SPECEQ_QUERY_PARSE_CACHE_SIZE", 512, 0, 5_000)


_TITLE_PARSE_CACHE_SIZE = _bounded_env_int(
    "SPECEQ_TITLE_PARSE_CACHE_SIZE",
    _bounded_env_int("SPECEQ_PARSE_CACHE_SIZE", 5_000, 0, 20_000),
    0,
    20_000,
)


_PARSE_CACHE_MAX_TEXT_LENGTH = _bounded_env_int(
    "SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH",
    1_024,
    0,
    100_000,
)


_T = TypeVar("_T")


Features = dict[tuple[object, str], object]
_EVALUATION_CACHE: ContextVar[Features | None] = ContextVar(
    "speceq_evaluation_cache",
    default=None,
)


def _memoized_for_evaluation(
    namespace: object,
    text: str,
    factory: Callable[[str], _T],
) -> _T:
    cache = _EVALUATION_CACHE.get()
    if cache is None:
        return factory(text)

    key = (namespace, text)
    if key not in cache:
        cache[key] = factory(text)
    return cast(_T, cache[key])


@dataclass(frozen=True, slots=True)
class Measure:
    kind: str
    value: float
    unit: str = ""
    context: str = ""


@dataclass(slots=True)
class Parsed:
    raw: str
    text: str
    compact: str
    tokens: list[str]
    token_set: set[str]
    measures: dict[str, list[Measure]] = field(default_factory=dict)
    dimensions: list[tuple[float, ...]] = field(default_factory=list)
    tires: set[tuple[int, int, int]] = field(default_factory=set)
    oils: set[str] = field(default_factory=set)
    diopters: list[float] = field(default_factory=list)
    codes: set[str] = field(default_factory=set)
    sim: str = "unknown"
    batch_specs: tuple[Spec, ...] | None = field(default=None, repr=False, compare=False)
    native_facts: tuple[int, object] | None = field(default=None, repr=False, compare=False)


def _norm_text(text: str) -> str:
    return _memoized_for_evaluation("normalized", text, _normalize)


def _normalize(text: str) -> str:
    s = str(text).lower().replace("ё", "е").translate(_DASHES)
    s = s.replace("\u2063", " ").replace("\u00a0", " ")
    if "пл" in s or "playstatio" in s:
        s = re.sub(r"\b(?:пл[еэ]йстейшн|playstatio)(?=\s*5\b)", "playstation", s)
    if "20" in s and ("," in s or ";" in s):
        s = re.sub(r"\b(20\d{2})[,;]\s*(\d{2})(?=\s*(?:\"|дюйм|inch))", r"\1 \2", s)
    if "г" in s or "g" in s:
        s = re.sub(r"(?<![\dxх])(\d{1,3})\s+(\d{3})(?=\s*(?:г|гр|g)\b)", r"\1\2", s)
    if "л" in s or "l" in s:
        s = re.sub(r"(?<!\d)(\d)\s+(\d{2})(?=\s*(?:л|l)\b)", r"\1.\2", s)
    if "v" in s or "в" in s:
        s = re.sub(r"(?<!\d)(\d)\s+(\d)(?=\s*(?:v|в)\b)", r"\1.\2", s)
    if '"' in s or "дюйм" in s or "inch" in s:
        s = re.sub(r"(?<!\d)(1[1-8])\s+(\d)(?=\s*(?:\"|дюйм|inch))", r"\1.\2", s)
    if "x" in s or "х" in s:
        s = re.sub(r"(?<=\d)\s*[xх]\s*(?=\d)", "x", s)
    if "/" in s:
        s = re.sub(r"(?<=\d)\s*/\s*(?=\d)", "/", s)
    if "+" in s:
        s = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", "+", s)
    if "-" in s:
        s = re.sub(r"(?<=[a-zа-я])\s*-\s*(?=\d)", "-", s)
        s = re.sub(r"(?<=\d)\s*-\s*(?=[a-zа-я])", "-", s)
        s = re.sub(r"(?<=[a-zа-я0-9])\s*-\s*(?=(?:версия|version|edition)\b)", " ", s)
    if "масло" in s:
        s = re.sub(
            r"\b(0|5|10|15|20|25)\s*[wв]\s*-?\s*(8|12|16|20|30|40|50|60)(?!\d)", r"\1w-\2", s
        )
        s = re.sub(r"(\b\d{1,2}w-\d{1,2})[.,](?=\d+(?:[.,]\d+)?\s*(?:л|l)\b)", r"\1 ", s)
        s = re.sub(r"\b(?:нс|ns)\s*-?\s*(\d)\b", r"ns-\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _tokens(text: str) -> list[str]:
    return [m.group(0).replace(",", ".") for m in _WORD_RE.finditer(text)]


def _tokenize(text: str) -> tuple[list[str], str]:
    if tokenize is not None:
        try:
            result = tokenize(text)
            if result is not None:
                return result
        except UnicodeEncodeError:
            pass
    return _tokens(text), _compact(text)


def _compact(text: str) -> str:
    return re.sub(r"[^0-9a-zа-я]+", "", text)


def _to_float(s: str) -> float:
    return float(s.replace(",", "."))


def _add(
    dct: dict[str, list[Measure]], kind: str, value: float, unit: str = "", context: str = ""
) -> None:
    dct.setdefault(kind, []).append(Measure(kind, value, unit, context))


def _near(text: str, start: int, end: int, words: Sequence[str], radius: int = 32) -> bool:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    window = text[left:right]
    return any(w in window for w in words)


def _kind_context(text: str, start: int, end: int) -> str:
    before = text[max(0, start - 16) : start]
    after = text[end : end + 16]
    if re.match(r"\s*(?:ssd|hdd)\b", after):
        return "storage"
    if re.match(r"\s*ddr[345l]*\b", after):
        return "ram"
    if re.search(r"(?:ssd|hdd|накопител|диск)\s*$", before):
        return "storage"
    if re.search(r"(?:ram|озу|оператив|ddr[345l]*)\s*$", before):
        return "ram"
    if re.search(r"(?:rtx|geforce|radeon|gpu)\s*\d{3,5}\s*(?:ti|xt)?\s*$", before):
        return "vram"
    if _near(text, start, end, ("ssd", "hdd", "накопител", "диск"), 24):
        return "storage"
    if _near(text, start, end, ("ram", "озу", "оператив", "память ddr", "ddr"), 20):
        return "ram"
    if _near(
        text, start, end, ("rtx", "geforce", "radeon", "видеокарт", "gpu", "график", "ti"), 34
    ):
        return "vram"
    return ""


_PHONE_STORAGE_MODEL_RX = re.compile(
    r"(?:iphone|galaxy|redmi(?:\s+note)?|note|poco|realme|oneplus|vivo|iqoo|honor|huawei|nova|mate|pixel)\s+"
    r"[a-z]*\d+[a-z+]*(?:\s*(?:pro|ultra|plus|\+|lite|max|mini|air|se|fe))?\s*$",
    re.I,
)


def _phone_model_before_storage(before: str) -> bool:
    tail = before.strip()
    if re.search(r"[a-zа-я]\d+\+?\s*$", tail, re.I):
        return True
    return bool(_PHONE_STORAGE_MODEL_RX.search(tail))


def _gb_value(num: float, unit: str) -> float:
    unit = unit.lower().replace("gbyte", "gb")
    if unit in ("tb", "тб"):
        return num * 1024.0
    if unit in ("mb", "мб"):
        return num / 1024.0
    return num


_MEMORY_UNIT_PAIR_RX = re.compile(
    r"(?<![\w.,])(\d{1,3})\s*(gb|гб)?\s*[/+]\s*(\d{1,4}(?:[.,]\d+)?)\s*(tb|тб|gb|гб)(?![\d.,])",
    re.I,
)


_MEMORY_EXPLICIT_UNIT_PAIR_RX = re.compile(
    r"(?<![\w.,])(\d{1,3})\s*(?:gb|гб)\s*[/+]\s*(\d{2,4})\s*(?:gb|гб)(?![\d.,])",
    re.I,
)


_MEMORY_COMMA_SSD_PAIR_RX = re.compile(
    r"(?<![\w.,])(\d{1,3})\s*(?:gb|гб)\s*[,;]\s*(\d{2,4})\s*(?:gb|гб)\s*ssd\b",
    re.I,
)


_MEMORY_PAIR_RX = re.compile(
    r"(?<![\w.,])(\d{1,3})\s*[/+]\s*(\d{2,4}(?:[.,]\d+)?)\s*(tb|тб|gb|гб)?(?![\d.,])",
    re.I,
)


_MEMORY_SPACED_RX = re.compile(
    r"(?<![\w.,])(\d{1,3})\s+(128|256|512|1024|1000|2048)\s*(gb|гб|tb|тб)\b",
    re.I,
)


_MEMORY_BARE_SPACED_RX = re.compile(r"(?<![\w.,])(\d{1,3})\s+(128|256|512|1024)(?![\d.,])", re.I)


_MEMORY_BARE_PHONE_STORAGE_RX = re.compile(r"(?<![\d.,])(128|256|512|1024)(?![\d.,])")


_MEMORY_PHONE_PREFIX_RX = re.compile(
    r"\b(?:iphone|galaxy|redmi|realme|oneplus|honor|poco|pad|ipad|matepad|a|s)\s*$"
)


_MEMORY_PHONE_STORAGE_PREFIX_RX = re.compile(
    r"(?:iphone|galaxy|redmi|realme|oneplus|honor|poco|matepad|смартфон).*$"
)


_MEMORY_FREQUENCY_OR_LENGTH_SUFFIX_RX = re.compile(r"\s*(?:гц|hz|mm|мм|см|cm)")


_RAM_VALUES = frozenset({4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128})


def _extract_memory_pairs(text: str, measures: dict[str, list[Measure]]) -> None:
    # Phone/laptop listings often encode RAM/storage as 8/256, 16+512, 32+1TB.
    device_context = any(
        w in text
        for w in (
            "смартфон",
            "phone",
            "ноутбук",
            "планшет",
            "macbook",
            "iphone",
            "galaxy",
            "redmi",
            "realme",
            "oneplus",
            "poco",
            "honor",
            "tecno",
            "huawei",
            "matepad",
            "ram",
            "ssd",
            "gb",
            "гб",
            "tb",
            "тб",
        )
    )
    if any(w in text for w in ("шина", "шины", "tyre", "tire")) and not device_context:
        return
    for m in _MEMORY_UNIT_PAIR_RX.finditer(text):
        first = float(m.group(1))
        second = _gb_value(_to_float(m.group(3)), m.group(4))
        if first <= 128 and second >= 32:
            _add(measures, "ram", first, "gb", "pair")
            _add(measures, "storage", second, "gb", "pair")
        elif device_context and first >= 32 and second <= 128:
            _add(measures, "storage", first, "gb", "reversed_pair")
            _add(measures, "ram", second, "gb", "reversed_pair")

    for m in _MEMORY_EXPLICIT_UNIT_PAIR_RX.finditer(text):
        first = float(m.group(1))
        second = float(m.group(2))
        if first <= 128 and second >= 32:
            _add(measures, "ram", first, "gb", "pair")
            _add(measures, "storage", second, "gb", "pair")

    for m in _MEMORY_COMMA_SSD_PAIR_RX.finditer(text):
        first = float(m.group(1))
        second = float(m.group(2))
        if first <= 128 and second >= 32:
            _add(measures, "ram", first, "gb", "pair")
            _add(measures, "storage", second, "gb", "pair")

    if "/" in text or "+" in text:
        toks = _tokens(text.replace("/", " ").replace("+", " "))
        for i in range(len(toks) - 3):
            if (
                toks[i].isdigit()
                and toks[i + 1] in {"gb", "гб"}
                and toks[i + 2].isdigit()
                and toks[i + 3] in {"gb", "гб"}
            ):
                first = float(toks[i])
                second = float(toks[i + 2])
                if first <= 128 and second >= 32:
                    _add(measures, "ram", first, "gb", "token_pair")
                    _add(measures, "storage", second, "gb", "token_pair")

    for m in _MEMORY_PAIR_RX.finditer(text):
        first = float(m.group(1))
        second = _gb_value(_to_float(m.group(2)), m.group(3) or "gb")
        if first <= 128 and second >= 32:
            _add(measures, "ram", first, "gb", "pair")
            _add(measures, "storage", second, "gb", "pair")
        elif device_context and first >= 32 and second <= 128:
            _add(measures, "storage", first, "gb", "reversed_pair")
            _add(measures, "ram", second, "gb", "reversed_pair")

    if any(
        w in text
        for w in (
            "смартфон",
            "phone",
            "ноутбук",
            "планшет",
            "poco",
            "iphone",
            "galaxy",
            "redmi",
            "realme",
            "oneplus",
        )
    ):
        for m in _MEMORY_SPACED_RX.finditer(text):
            before = text[max(0, m.start() - 32) : m.start()]
            if _MEMORY_PHONE_PREFIX_RX.search(before):
                continue
            if False and _phone_model_before_storage(before):
                continue
            first = float(m.group(1))
            second = _gb_value(_to_float(m.group(2)), m.group(3))
            if int(first) in _RAM_VALUES:
                _add(measures, "ram", first, "gb", "pair")
                _add(measures, "storage", second, "gb", "pair")

    if any(
        w in text
        for w in (
            "смартфон",
            "phone",
            "iphone",
            "galaxy",
            "redmi",
            "realme",
            "oneplus",
            "poco",
            "honor",
            "tecno",
        )
    ):
        for m in _MEMORY_BARE_SPACED_RX.finditer(text):
            before = text[max(0, m.start() - 32) : m.start()]
            if _MEMORY_PHONE_PREFIX_RX.search(before):
                continue
            if False and _phone_model_before_storage(before):
                continue
            first = float(m.group(1))
            second = float(m.group(2))
            if int(first) in _RAM_VALUES:
                _add(measures, "ram", first, "gb", "bare_pair")
                _add(measures, "storage", second, "gb", "bare_pair")

    if any(
        w in text
        for w in (
            "смартфон",
            "phone",
            "iphone",
            "galaxy",
            "redmi",
            "realme",
            "oneplus",
            "poco",
            "honor",
            "tecno",
            "huawei",
        )
    ):
        for m in _MEMORY_BARE_PHONE_STORAGE_RX.finditer(text):
            before = text[max(0, m.start() - 36) : m.start()]
            after = text[m.end() : m.end() + 12]
            if _MEMORY_PHONE_STORAGE_PREFIX_RX.search(
                before
            ) and not _MEMORY_FREQUENCY_OR_LENGTH_SUFFIX_RX.match(after):
                _add(measures, "storage", float(m.group(1)), "gb", "bare_phone_storage")


_MEASURE_RANGE_RX = re.compile(
    rf"(?<![\w.,])({_NUM})\s*-\s*({_NUM})\s*(л|l|мл|ml|кг|kg|г|гр|см|cm|мм|mm|в|v|вт|w)(?![\w])",
    re.I,
)


_MEASURE_UNIT_RX = re.compile(
    rf"(?<![\w,])(?<!\d\.)({_NUM})\s*(tb|тб|gb|гб|гбайт|mb|мб|g\b|гб\b|кг|kg|гр|грамм|мг|mg|г\b|л\b|литр(?:ов|а)?|l\b|мл|ml|см|cm|мм|mm|m\b|м\b|метр(?:а|ов)?|дюйм(?:а|ов)?|inch|in\b|\"|квт|kw|вт|w\b|ватт|mah|мач|ма\*ч|ah|ач|а\s*ч|v\b|вольт(?:а|ов)?|в\b|hz|гц|mhz|мгц|ghz|ггц|den|%)(?![\w])",
    re.I,
)


_MEASURE_CONTEXT_PATTERNS = (
    ("ram", re.compile(r"\b(?:ram|озу|оператив\w*|ddr\s*[345]l?)\s*(\d{1,3})\b", re.I)),
    ("storage", re.compile(r"\b(?:ssd|hdd)\s+(\d{2,4})\b", re.I)),
    (
        "vram",
        re.compile(
            r"\b(?:rtx|geforce|radeon|rx)\s*\d{3,5}\s*(?:ti|xt)?\s*(\d{1,2})\s*(?:gb|гб|g)\b", re.I
        ),
    ),
)


def _is_tv_box(text: str) -> bool:
    return any(marker in text for marker in ("tv box", "mi box", "тв приставка", "тв-приставка"))


def _tv_box_generation(text: str) -> str:
    if not _is_tv_box(text):
        return ""
    match = re.search(r"\b([2-4])(?:st|nd|rd|th)?\s*gen\b", text)
    return match.group(1) if match else ""


# Necessary markers for the three groups below. Keep all groups enabled
# when the optional scanner cannot classify the text.
_measure_candidates = prefilter(
    [
        r"[/+]|(?:gb|гб)\s*[,;]|128|256|512|1024|1000|2048",
        r"[-/]",
        r"ram|озу|оператив|ddr|ssd|hdd|rtx|geforce|radeon|rx",
    ]
)


def _measure_ranges(text: str, measures: dict[str, list[Measure]]) -> None:
    for m in _MEASURE_RANGE_RX.finditer(text):
        unit = m.group(3).lower()
        synthetic = f"{m.group(1)} {unit} {m.group(2)} {unit}"
        nested = _extract_measures(re.sub(r"\s+", " ", synthetic))
        for kind, vals in nested.items():
            measures.setdefault(kind, []).extend(vals)
    for m in re.finditer(
        r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*(вт|w|в|v)\b", text, re.I
    ):
        unit = m.group(3).lower()
        kind = "power" if unit in ("вт", "w") else "voltage"
        _add(measures, kind, _to_float(m.group(1)), unit, "range")
        _add(measures, kind, _to_float(m.group(2)), unit, "range")
    for m in re.finditer(
        r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*(?:в|v)\b", text, re.I
    ):
        _add(measures, "voltage", _to_float(m.group(1)), "v", "range")
        _add(measures, "voltage", _to_float(m.group(2)), "v", "range")


def _extract_measures(text: str) -> dict[str, list[Measure]]:
    measures: dict[str, list[Measure]] = {}
    groups = _measure_candidates(text) if _measure_candidates else (0, 1, 2)
    if 0 in groups:
        _extract_memory_pairs(text, measures)
    if 1 in groups:
        _measure_ranges(text, measures)

    for m in _MEASURE_UNIT_RX.finditer(text):
        val = _to_float(m.group(1))
        unit = m.group(2).lower()
        start, end = m.span()
        if unit in ("tb", "тб", "gb", "гб", "гбайт", "mb", "мб", "g"):
            if unit in ("gb", "гб") and text[end : end + 1] == "/":
                continue
            if unit == "g" and not _near(
                text, start, end, ("rtx", "geforce", "видеокарт", "ssd", "hdd"), 28
            ):
                if not re.search(r"\s", text[start:end]):
                    continue
                _add(measures, "weight", val, "g")
                continue
            kind = _kind_context(text, start, end)
            if unit == "g" and kind == "vram":
                _add(measures, "vram", val, "gb", kind)
            else:
                _add(
                    measures,
                    kind or "memory",
                    _gb_value(val, "gb" if unit in ("гбайт", "g") else unit),
                    "gb",
                    kind,
                )
        elif unit in ("мг", "mg"):
            _add(measures, "dose_mg", val, "mg")
        elif unit in ("кг", "kg", "гр", "грамм", "г"):
            # Bare "г" in Russian product text is often grams, but it can also be a word fragment.
            if unit == "г" and _near(text, start, end, ("гб", "гц", "год", "ггц"), 4):
                continue
            _add(measures, "weight", val * 1000.0 if unit in ("кг", "kg") else val, "g")
        elif unit in ("л", "литр", "литра", "литров", "l", "мл", "ml"):
            _add(
                measures,
                "volume",
                val * 1000.0 if unit in ("л", "литр", "литра", "литров", "l") else val,
                "ml",
            )
        elif unit in (
            "см",
            "cm",
            "мм",
            "mm",
            "m",
            "м",
            "метр",
            "метра",
            "метров",
            "дюйм",
            "дюйма",
            "дюймов",
            "inch",
            "in",
            '"',
        ):
            if unit in ("дюйм", "дюйма", "дюймов", "inch", "in", '"'):
                kind = (
                    "diagonal"
                    if _near(
                        text,
                        start,
                        end,
                        ("телевизор", "монитор", "ноутбук", "планшет", "смартфон", "экран"),
                        42,
                    )
                    else "length"
                )
                _add(measures, kind, val * 25.4, "mm")
            elif unit in ("m", "м", "метр", "метра", "метров"):
                _add(measures, "length", val * 1000.0, "mm")
            elif unit in ("см", "cm"):
                kind = (
                    "diagonal"
                    if _near(text, start, end, ("телевизор", "диагонал"), 30) and val > 40
                    else "length"
                )
                _add(measures, kind, val * 10.0, "mm")
            else:
                _add(measures, "length", val, "mm")
        elif unit in ("квт", "kw", "вт", "w", "ватт"):
            _add(measures, "power", val * 1000.0 if unit in ("квт", "kw") else val, "w")
        elif unit in ("mah", "мач", "ма*ч"):
            _add(measures, "battery_mah", val, "mah")
        elif unit in ("ah", "ач", "а ч"):
            _add(measures, "battery_ah", val, "ah")
        elif unit in ("v", "в", "вольт", "вольта", "вольтов"):
            # A single Cyrillic "в" is only voltage in numeric contexts like 12В, not "в 1".
            if unit == "в" and not _near(
                text,
                start,
                end,
                (
                    "аккумулятор",
                    "батаре",
                    "li-ion",
                    "li ion",
                    "usb",
                    "dc",
                    "заряд",
                    "дрел",
                    "шуруп",
                    "редуктор",
                ),
                45,
            ):
                continue
            _add(measures, "voltage", val, "v")
        elif unit in ("hz", "гц", "mhz", "мгц", "ghz", "ггц"):
            mult = 1.0
            if unit in ("mhz", "мгц"):
                mult = 1_000_000.0
            elif unit in ("ghz", "ггц"):
                mult = 1_000_000_000.0
            _add(measures, "frequency", val * mult, "hz")
        elif unit == "den":
            _add(measures, "den", val, "den")
        elif unit == "%":
            _add(measures, "percent", val, "%")

    if any(
        w in text
        for w in ("аккумулятор", "батаре", "li-ion", "li ion", "дрел", "шуруп", "редуктор")
    ):
        for m in re.finditer(r"(?<![\d.,])(\d{1,2})\s*[вv](?=[a-zа-я])", text, re.I):
            _add(measures, "voltage", float(m.group(1)), "v", "attached")
        for m in re.finditer(
            r"(?<![\d.,])(\d{1,3})\s*(?:а|a)\s*[.\u00b7]?\s*(?:ч|h)(?![a-zа-я])", text, re.I
        ):
            _add(measures, "battery_ah", float(m.group(1)), "ah", "spaced")

    if any(
        w in text for w in ("armat", "автомат", "выключател", "компрессор", "предохранител", "ток")
    ):
        for m in re.finditer(r"(?<![\d.,])(\d{1,3})\s*(?:a|а)(?![a-zа-я])", text, re.I):
            _add(measures, "current", float(m.group(1)), "a")

    for m in re.finditer(r"(?<![\d.,])(\d{2,5})\s*об\.?\s*/?\s*мин", text, re.I):
        _add(measures, "rpm", float(m.group(1)), "rpm")

    for m in re.finditer(
        r"(?<![\d.,])(\d{1,3})\s*(?:г\s*/?\s*м\s*2|гм\s*2|g\s*/?\s*m\s*2)(?![\d.,])", text, re.I
    ):
        _add(measures, "density", float(m.group(1)), "g/m2")
    for m in re.finditer(r"\bплотност\w*\s*(\d{1,3})(?![\d.,])", text, re.I):
        _add(measures, "density", float(m.group(1)), "g/m2", "density_word")

    if 2 in groups:
        # Contextual memory written as "ram 16" or "ssd 512" without a unit.
        for kind, rx in _MEASURE_CONTEXT_PATTERNS:
            for m in rx.finditer(text):
                if kind == "vram" and re.match(r"\s*(?:ssd|hdd)\b", text[m.end() : m.end() + 8]):
                    continue
                _add(measures, kind, float(m.group(1)), "gb", "context")
        for m in re.finditer(r"\b(?:ssd|hdd)\s*(\d)\s*(?:tb|тб)\b", text, re.I):
            _add(measures, "storage", float(m.group(1)) * 1024.0, "gb", "context")

    # Common bare capacities in short category queries: "ssd 1 тб" is handled above,
    # "ssd 60gb" above; "масло моторное 10" should mean a 10 litre canister.
    if "масло" in text:
        oil_match = re.search(r"(?<![\w.,/-])(\d{1,2})\s*$", text)
        if oil_match and not re.search(r"[a-zа-я]\s*[-/]\s*$", text[: oil_match.start()], re.I):
            _add(measures, "volume", float(oil_match.group(1)) * 1000.0, "ml", "oil_tail")

    if any(w in text for w in ("palmolive", "lipton", "напиток", "чай lipton", "гель", "мыло")):
        for m in re.finditer(r"(?<![\d.,])(\d{3,4})(?![\d.,])", text):
            _add(measures, "volume", float(m.group(1)), "ml", "bare_liquid")
        for m in re.finditer(r"(?<![\d.,])0[.,](\d)(?![\d.,])", text):
            _add(measures, "volume", float("0." + m.group(1)) * 1000.0, "ml", "bare_liquid")

    for m in re.finditer(r"(?<![\d.,])(\d{1,2}[.,]\d)\s*(?:л|l)\s*x", text, re.I):
        _add(measures, "volume", _to_float(m.group(1)) * 1000.0, "ml", "pack_volume")

    if "молоко" in text:
        for m in re.finditer(r"(?<![\d.,])(\d{1,2})[.,](\d)(?![\d.,])", text):
            _add(measures, "percent", float(f"{m.group(1)}.{m.group(2)}"), "%", "bare_milk")

    if any(w in text for w in ("термос", "арктика")):
        for m in re.finditer(r"(?<![\d.,])([1-9])[.,](\d)(?![\d.,])", text):
            _add(
                measures,
                "volume",
                float(f"{m.group(1)}.{m.group(2)}") * 1000.0,
                "ml",
                "bare_thermos",
            )

    if re.search(r"\bкорм\b|сухой корм|корм для", text) and "кормуш" not in text:
        for m in re.finditer(r"(?<![\d.,])(\d{1,2})(?![\d.,])", text):
            if re.match(r"\s*(?:лет|год|мес)", text[m.end() : m.end() + 8], re.I):
                continue
            if re.match(r"\s*(?:шт|штук|уп|упак)", text[m.end() : m.end() + 8], re.I):
                continue
            if int(m.group(1)) > 20:
                continue
            _add(measures, "weight", float(m.group(1)) * 1000.0, "g", "bare_food")

    if "macbook" in text:
        for m in re.finditer(r"\bm\d\s+(128|256|512|1024)\b", text, re.I):
            _add(measures, "storage", float(m.group(1)), "gb", "bare_macbook_storage")

    return measures


def _scaled_dims(values: tuple[float, ...]) -> tuple[float, ...]:
    if not values:
        return values
    values = tuple(abs(v) for v in values)
    # 500x850 and 50x85 are the same product size written in mm vs cm.
    if max(values) > 300 and min(values) >= 40:
        return tuple(v / 10.0 for v in values)
    return values


_DIMENSION_X_RX = re.compile(
    rf"(?<![\dA-Za-zА-Яа-я])({_NUM})\s*(?:x|\*)\s*({_NUM})(?:\s*(?:x|\*)\s*({_NUM}))?\s*(см|cm|мм|mm|м\b|дюйм(?:а|ов)?|\"|inch)?",
    re.I,
)


_DIMENSION_NA_RX = re.compile(
    rf"(?<!\d)({_NUM})\s*(?:на)\s*({_NUM})(?:\s*(см|cm|мм|mm|м\b))?", re.I
)


_DIMENSION_UNIT_BETWEEN_RX = re.compile(
    rf"(?<!\d)({_NUM})\s*(см|cm|мм|mm)\s*[xх]\s*({_NUM})\s*(см|cm|мм|mm)?", re.I
)


_DIMENSION_SUFFIX_UNIT_RX = re.compile(
    f"(?<!\\d)({_NUM})\\s*[xх×]\\s*({_NUM})\\s*(cm|см|mm|мм|m|м)\\b",
    re.I,
)


def _extract_dimensions(text: str) -> list[tuple[float, ...]]:
    dims: list[tuple[float, ...]] = []
    for m in _DIMENSION_X_RX.finditer(text):
        vals = [_to_float(m.group(1)), _to_float(m.group(2))]
        if m.group(3):
            vals.append(_to_float(m.group(3)))
        raw_unit = m.group(4)
        unit = (raw_unit or "см").lower()
        if (
            raw_unit is None
            and any(w in text for w in ("тент", "полог", "баннер"))
            and max(vals) <= 10
        ):
            vals = [v * 100.0 for v in vals]
            dims.append(tuple(vals))
            continue
        if unit in ("мм", "mm"):
            vals = [v / 10.0 for v in vals]
        elif unit in ("м",):
            vals = [v * 100.0 for v in vals]
        elif unit in ('"', "inch", "дюйм", "дюйма", "дюймов"):
            vals = [v * 2.54 for v in vals]
        dims.append(tuple(vals))
    for m in _DIMENSION_NA_RX.finditer(text):
        if text[m.end(2) : m.end(2) + 4].strip().startswith(("гб", "gb", "мб", "mb")):
            continue
        vals = [_to_float(m.group(1)), _to_float(m.group(2))]
        unit = (m.group(3) or "см").lower()
        if unit in ("мм", "mm"):
            vals = [v / 10.0 for v in vals]
        elif unit == "м":
            vals = [v * 100.0 for v in vals]
        dims.append(tuple(vals))
    for m in _DIMENSION_UNIT_BETWEEN_RX.finditer(text):
        vals = [_to_float(m.group(1)), _to_float(m.group(3))]
        unit = (m.group(2) or m.group(4) or "см").lower()
        if unit in ("мм", "mm"):
            vals = [v / 10.0 for v in vals]
        dims.append(tuple(vals))
    for m in _DIMENSION_SUFFIX_UNIT_RX.finditer(text):
        vals = [_to_float(m.group(1)), _to_float(m.group(2))]
        unit = m.group(3).lower()
        if unit in ("mm", "мм"):
            vals = [v / 10.0 for v in vals]
        elif unit in ("m", "м"):
            vals = [v * 100.0 for v in vals]
        dims.append(tuple(vals))
    return dims


def _dims_close(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    aa = sorted(_scaled_dims(a))
    bb = sorted(_scaled_dims(b))
    if len(aa) != len(bb):
        small, large = (aa, bb) if len(aa) < len(bb) else (bb, aa)
        if len(small) < 2:
            return False
        for offset in range(len(large) - len(small) + 1):
            if _dims_close(tuple(small), tuple(large[offset : offset + len(small)])):
                return True
        return False
    if all(x > 0 for x in aa + bb):
        ratios = [max(x, y) / min(x, y) for x, y in zip(aa, bb, strict=False)]
        if all(abs(r - 10.0) <= 0.05 for r in ratios):
            return True
        if all(abs(r - 100.0) <= 0.5 for r in ratios):
            return True
    for x, y in zip(aa, bb, strict=False):
        tol = max(0.15, abs(x) * 0.015)
        if max(abs(x), abs(y)) <= 5:
            tol = max(tol, 0.5)
        if abs(x - y) > tol:
            return False
    return True


_TIRE_PATTERNS = (
    re.compile(r"(?<!\d)(\d{3})\s*/\s*(\d{2})\s*(?:r|\s*/\s*)\s*(\d{2})(?!\d)", re.I),
    re.compile(r"(?<!\d)(\d{3})\s+(\d{2})\s+r\s*(\d{2})(?!\d)", re.I),
    re.compile(r"(?<!\d)(\d{3})\s+(\d{2})\s+(\d{2})(?!\d)", re.I),
    re.compile(r"(?<!\d)(\d{2})\s+(\d{3})\s*/\s*(\d{2})(?!\d)", re.I),
    re.compile(r"(?<!\d)(\d{3})\s*/\s*(\d{2})(?!\d)", re.I),
)


def _extract_tires(text: str) -> set[tuple[int, int, int]]:
    tires: set[tuple[int, int, int]] = set()
    for rx in _TIRE_PATTERNS:
        for m in rx.finditer(text):
            if len(m.groups()) == 2:
                tires.add((int(m.group(1)), int(m.group(2)), 0))
            elif int(m.group(1)) < 100:
                rim = int(m.group(1))
                if rim <= 30:
                    tires.add((int(m.group(2)), int(m.group(3)), rim))
            else:
                rim = int(m.group(3))
                if rim <= 30:
                    tires.add((int(m.group(1)), int(m.group(2)), rim))
    return tires


def _extract_oils(text: str) -> set[str]:
    return {
        f"{a}w-{b}"
        for a, b in re.findall(r"(?<!\w)(\d{1,2})\s*w\s*[- ]\s*(\d{2})(?!\w)", text, re.I)
    }


_SIGNED_DIOPTER_RX = re.compile(r"(?:\+|(?<!\d)-)\s*\d+(?:[.,]\d+)?(?!\w|[.,]\d)")


def _extract_diopters(text: str) -> list[float]:
    if not any(
        w in text
        for w in (
            "очки",
            "линз",
            "диоптр",
            "vision",
            "purevision",
            "optix",
            "alcon",
            "acuvue",
            "oasys",
            "зрения",
            "чтения",
            "дали",
        )
    ):
        return []
    vals = []
    for m in _SIGNED_DIOPTER_RX.finditer(text):
        vals.append(_to_float(m.group(0).replace(" ", "")))
    for m in re.finditer(
        r"(?:vision|purevision|optix|линз\w*)\s*\d*\s*-\s*(\d+(?:[.,]\d+)?)", text
    ):
        vals.append(-_to_float(m.group(1)))
    return [value for value in vals if abs(value) <= 40]


_CODE_STOP = {
    "3g",
    "4g",
    "5g",
    "6g",
    "2k",
    "4k",
    "8k",
    "hd",
    "fhd",
    "uhd",
    "usb",
    "usb2",
    "usb3",
    "typec",
    "wifi",
    "wi-fi",
    "bt",
    "nfc",
    "oled",
    "amoled",
    "ip68",
    "ios",
    "android",
    "eac",
    "ru",
    "cn",
    "global",
    "m2",
    "m.2",
    "pd",
    "dc",
    "ac",
    "led",
    "qled",
    "dled",
    "xl",
    "xxl",
}


_CODE_CHUNK_RE = re.compile(r"[0-9a-zа-яё]+(?:[./-][0-9a-zа-яё]+)*", re.I)


# A quantity with a unit is not a bare numeric model code.
_CODE_MEASURE = r"(?:kw|квт|w|вт|ml|мл|l|л)"
_CODE_MEASURE_SUFFIX = re.compile(rf"^\s+{_CODE_MEASURE}\b", re.I)
_CODE_UNIT_RX = re.compile(rf"\d+(gb|гб|tb|тб|mah|мач|hz|гц|mm|мм|cm|см|{_CODE_MEASURE})", re.I)


_CODE_YEAR_RX = re.compile(r"\d{4}")


_CODE_NO_RX = re.compile(r"№\s*(\d{2,6})")


_CODE_PAIR_RE = re.compile(r"\b([a-zа-я]{1,5})\s+(\d{2,6}[a-zа-я]?)\b", re.I)


_CODE_TRIPLET_RE = re.compile(r"\b([a-zа-я]{1,4})\s+(\d{2,6}[a-zа-я]?)\s+([a-zа-я]{1,4})\b", re.I)


_CODE_QUAD_RE = re.compile(r"\b([a-z?-?]{1,4})\s+(\d{4,6})\s+([a-z?-?]{1,4})\s+(\d)\b", re.I)


_CODE_LB_TRIPLET_RE = re.compile(r"\b([a-zа-я]{1,4})\s+(\d{2,6})\s+(l[bp])(?=\d)", re.I)


_CODE_RAW_MEMORY_PAIR_RX = re.compile(r"\d{1,3}/\d{2,4}(?:gb|гб|tb|тб)?", re.I)


_CODE_UNDER_RX = re.compile(r"(?:до|under)\s*$", re.I)


_CODE_NON_ALNUM_RX = re.compile(r"[^0-9a-z]+")


_CODE_DIGITS_RX = re.compile(r"\d+")


_CODE_LATIN_RX = re.compile(r"[a-z]")


_CODE_ALLOWED_PREFIXES = frozenset(
    {
        "kt",
        "кт",
        "wr",
        "kp",
        "hg",
        "gc",
        "ep",
        "eov",
        "lb",
        "ps",
        "cf",
        "vt",
        "b",
        "a",
        "кн",
        "к",
        "пс",
        "or",
        "rx",
        "pc",
        "cl",
        "mag",
        "td",
        "ecam",
        "gsb",
        "s",
        "stn",
        "sts",
        "hs",
    }
)


def _code_norm(code: str) -> str:
    s = code.lower().replace("ё", "е").translate(_DASHES)
    s = s.translate(_CYR_TO_LAT_IN_CODES)
    s = _CODE_NON_ALNUM_RX.sub("", s)
    # Product codes frequently mix O/0; keep that ambiguity only in codes.
    if any(ch.isdigit() for ch in s):
        s = s.replace("o", "0")
    return s


def _make_code_scanner() -> Any:
    cls = getattr(_backend, "Codes", None)
    if cls is None:
        return None
    # The trailing digit cannot start another letter-led triplet. Consume
    # it outside the capture groups instead of using a lookahead in Rust.
    scanner = cls(
        set(_CODE_STOP),
        set(_CODE_ALLOWED_PREFIXES),
        {k: ord(v) for k, v in _CYR_TO_LAT_IN_CODES.items()},
        {
            "number": _CODE_NO_RX.pattern,
            "chunk": _CODE_CHUNK_RE.pattern,
            "memory": _CODE_RAW_MEMORY_PAIR_RX.pattern,
            "unit": _CODE_UNIT_RX.pattern,
            "under": _CODE_UNDER_RX.pattern,
            "measure": _CODE_MEASURE_SUFFIX.pattern,
            "pair": _CODE_PAIR_RE.pattern,
        },
        [
            _CODE_TRIPLET_RE.pattern,
            _CODE_LB_TRIPLET_RE.pattern.replace(r"(?=\d)", r"\d"),
            _CODE_QUAD_RE.pattern,
        ],
    )
    return scanner


_code_index = _make_code_scanner()
_code_scanner: Callable[[str], set[str] | None] | None = (
    _code_index.extract if _code_index is not None else None
)


def _extract_codes(text: str) -> set[str]:
    if _code_scanner is not None:
        try:
            result = _code_scanner(text)
        except UnicodeEncodeError:
            result = None
        if result is not None:
            return result
    if not any(ch.isdigit() for ch in text):
        return set()

    codes: set[str] = set()
    for m in _CODE_NO_RX.finditer(text):
        codes.add(m.group(1))

    for m in _CODE_CHUNK_RE.finditer(text):
        raw = m.group(0).strip(" -/.")
        if not raw or not any(ch.isdigit() for ch in raw):
            continue
        before = text[max(0, m.start() - 10) : m.start()]
        if _CODE_RAW_MEMORY_PAIR_RX.fullmatch(raw):
            continue
        norm = _code_norm(raw)
        if not norm or norm in _CODE_STOP:
            continue
        if norm.isdigit() and _CODE_UNDER_RX.search(before):
            continue
        if norm.isdigit() and (len(norm) < 4 or _CODE_MEASURE_SUFFIX.match(text[m.end() :])):
            continue
        if _CODE_YEAR_RX.fullmatch(norm) and 1990 <= int(norm) <= 2035:
            continue
        if _CODE_UNIT_RX.fullmatch(raw):
            continue
        if len(norm) >= 2:
            codes.add(norm)

    for m in _CODE_PAIR_RE.finditer(text):
        word = m.group(1)
        if word.lower() not in _CODE_ALLOWED_PREFIXES:
            continue
        norm = _code_norm(word + m.group(2))
        if norm and norm not in _CODE_STOP and not _CODE_DIGITS_RX.fullmatch(norm):
            codes.add(norm)
    for m in _CODE_TRIPLET_RE.finditer(text):
        raw = "".join(m.groups())
        norm = _code_norm(raw)
        if not norm or norm in _CODE_STOP:
            continue
        if _CODE_UNIT_RX.fullmatch(raw):
            continue
        if _CODE_LATIN_RX.search(norm) and _CODE_DIGITS_RX.search(norm):
            codes.add(norm)
    for m in _CODE_LB_TRIPLET_RE.finditer(text):
        raw = "".join(m.groups())
        norm = _code_norm(raw)
        if (
            norm
            and norm not in _CODE_STOP
            and not _CODE_UNIT_RX.fullmatch(raw)
            and _CODE_LATIN_RX.search(norm)
            and _CODE_DIGITS_RX.search(norm)
        ):
            codes.add(norm)
    for m in _CODE_QUAD_RE.finditer(text):
        raw = "".join(m.groups())
        norm = _code_norm(raw)
        if not norm or norm in _CODE_STOP:
            continue
        if _CODE_UNIT_RX.fullmatch(raw):
            continue
        if _CODE_LATIN_RX.search(norm) and _CODE_DIGITS_RX.search(norm):
            codes.add(norm)
    return codes


def _sim_kind(text: str) -> str:
    s = text
    if re.search(r"\be\s*-?\s*sim\s*\+\s*e\s*-?\s*sim\b", s, re.I):
        return "esim_only"
    has_esim = bool(re.search(r"\be\s*-?\s*sim\b|есим|еsim", s, re.I))
    has_nano = bool(re.search(r"\bnano\s*-?\s*sim\b|наносим|nano sim|\bnano\s*(?=\+)", s, re.I))
    has_dual = bool(
        re.search(
            r"\bdual\s*:?\s*(?:sim|nano)\b|\bdual\s+nano\b|\b2\s*nano\s*-?\s*sim\b|2\s*sim|двойн\w*\s+nano|sim\s*\+\s*sim|\bnano\s*\+\s*nano\b",
            s,
            re.I,
        )
    )
    if re.search(r"без\s+(?:физическ\w+\s+)?sim|только\s+виртуаль", s, re.I):
        return "esim_only"
    if re.search(r"без\s*esim|без\s*e-sim", s, re.I):
        return "physical_only"
    if has_esim and (
        has_nano
        or re.search(
            r"sim\s*\+\s*e\s*-?\s*sim|e\s*-?\s*sim\s*\+\s*sim|nano\s*\+\s*e\s*-?\s*sim", s, re.I
        )
    ):
        return "mixed"
    if has_dual and not has_esim:
        return "physical_dual"
    if has_esim:
        return "esim"
    if has_nano:
        return "physical"
    return "unknown"


def _parse(text: str) -> Parsed:
    norm = _norm_text(text)
    toks, compact = _tokenize(norm)
    measures = _extract_measures(norm)
    m_combo = re.search(r"(?<!\d)(\d+)\s*метр\w*\s*(\d+)\s*сантиметр", norm)
    if m_combo:
        _add(
            measures,
            "length",
            (float(m_combo.group(1)) * 100.0 + float(m_combo.group(2))) * 10.0,
            "mm",
            "composite",
        )
    if any(w in norm for w in ("елка", "ель")) and "length" not in measures:
        for m in re.finditer(r"(?<!\d)(1[0-9]{2}|2[0-9]{2})(?!\d)", norm):
            _add(measures, "length", float(m.group(1)) * 10.0, "mm", "bare_tree")
    if ("телевизор" in norm or "tv" in norm or "монитор" in norm) and not _is_tv_box(norm):
        for m in re.finditer(
            r"(?<![\d.,])([2-9]\d)(?![\d.,]|\s*(?:hz|гц|w|вт|watt|см|cm)\b)", norm
        ):
            val = float(m.group(1))
            if 20 <= val <= 98:
                _add(measures, "diagonal", val * 25.4, "mm", "bare_diagonal")
    if "macbook" in norm:
        for m in re.finditer(
            r"(?<!\d)(8|16|18|24|32|36|48|64|96|128)\s+(?=\d+(?:[.,]\d+)?\s*(?:tb|тб|gb|гб)\b)",
            norm,
        ):
            _add(measures, "ram", float(m.group(1)), "gb", "bare_ram_storage")
        for m in re.finditer(
            r"\bmacbook\s*(?:air|pro)?\s*(1[1-8](?:[.,]\d)?)(?!\s*(?:gb|гб|tb|тб))\b", norm
        ):
            _add(measures, "diagonal", _to_float(m.group(1)) * 25.4, "mm", "bare_macbook")
        if "diagonal" not in measures:
            diagonal_match = re.search(
                r"\bmacbook\b.{0,32}?\b(1[1-8](?:[.,]\d)?)(?!\s*(?:gb|гб|tb|тб))\b", norm
            )
            if diagonal_match:
                _add(
                    measures,
                    "diagonal",
                    _to_float(diagonal_match.group(1)) * 25.4,
                    "mm",
                    "bare_macbook",
                )
    if any(
        w in norm
        for w in (
            "восьмигран",
            "дворник",
            "стеклоочист",
            "зеркало",
            "простын",
            "телескоп",
            "шнек",
            "сверло",
            "катушка",
            "aerotwin",
        )
    ):
        for m in re.finditer(r"(?<![\d.,])(\d{2,4})(?![\d.,])", norm):
            val = float(m.group(1))
            if 20 <= val <= 3000:
                _add(measures, "length", val if val >= 300 else val * 10.0, "mm", "bare_context")
    if "сверло" in norm:
        for m in re.finditer(r"(?<![\d.,])(\d{1,2}[.,]\d)(?![\d.,])", norm):
            _add(measures, "length", _to_float(m.group(1)), "mm", "bare_drill")
    if any(w in norm for w in ("rtx", "geforce", "5060ti", "5070ti", "5080", "видеокарта")):
        for m in re.finditer(r"(?<!\d)([468]|1[026]|2[04])(?!\d)", norm):
            _add(measures, "vram", float(m.group(1)), "gb", "bare_vram")
    if any(w in norm for w in ("osram", "лампа", "светодиод")):
        for m in re.finditer(r"(?<!\d)([2-9]\d{3})\s*k\b", norm, re.I):
            _add(measures, "temperature", float(m.group(1)), "k", "color_temp")
    if (
        any(w in norm for w in ("synergetic", "средство для мытья", "для посуды"))
        and "volume" not in measures
    ):
        for m in re.finditer(r"(?<![\d.,])(\d+(?:[.,]\d+)?)(?![\d.,])", norm):
            val = _to_float(m.group(1))
            if 0.1 <= val <= 10:
                _add(measures, "volume", val * 1000.0, "ml", "bare_liquid")
    diopters = _extract_diopters(norm)
    code_text = norm
    if diopters:
        # Signed optical powers are measurements, not parts of product codes.
        code_text = _SIGNED_DIOPTER_RX.sub(
            lambda m: " " if abs(_to_float(m.group(0).replace(" ", ""))) <= 40 else m.group(0),
            norm,
        )
    return Parsed(
        raw=text,
        text=norm,
        compact=compact,
        tokens=toks,
        token_set=set(toks),
        measures=measures,
        dimensions=_extract_dimensions(norm),
        tires=_extract_tires(norm),
        oils=_extract_oils(norm),
        diopters=diopters,
        codes=_extract_codes(code_text),
        sim=_sim_kind(norm),
    )


@lru_cache(maxsize=_QUERY_PARSE_CACHE_SIZE)
def _parse_query_cache_entry(text: str) -> Parsed:
    return _parse(text)


@lru_cache(maxsize=_TITLE_PARSE_CACHE_SIZE)
def _parse_title_cache_entry(text: str) -> Parsed:
    return _parse(text)


def _parse_query_cached(text: str) -> Parsed:
    if _QUERY_PARSE_CACHE_SIZE == 0 or len(text) > _PARSE_CACHE_MAX_TEXT_LENGTH:
        return _parse(text)
    return _parse_query_cache_entry(text)


def _parse_title_cached(text: str) -> Parsed:
    if _TITLE_PARSE_CACHE_SIZE == 0 or len(text) > _PARSE_CACHE_MAX_TEXT_LENGTH:
        return _parse(text)
    return _parse_title_cache_entry(text)
