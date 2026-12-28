import re
from collections.abc import Mapping
from decimal import Context, Decimal, localcontext
from typing import Protocol

from ._constraints import _ANY, _PREFIX, _RANGE, extract_constraints
from ._native import Readings, _backend
from ._spec import Spec

_NUM = r"\d{1,9}(?:[.,]\d{1,6})?"
_X = r"\s*[xх×*]\s*"
_START = r"(?<![\w.,+-])"
_COUNT_UNITS = (
    "шт штука штуки штук pcs pieces stück stücke ud uds unidad unidades szt sztuka sztuki sztuk"
).split()
_COUNT_UNIT = "(?:" + "|".join(_COUNT_UNITS) + ")"
_UNITS = {
    'inches inch zoll pulgadas cali cale cala -calowy -calowa -calowe -calowym -inch -inches -zoll дюймов дюйма дюйм in. ′′ ″ ” "': (
        "diagonal",
        "in",
        1,
    ),
    "kg кг": ("mass", "g", 1000),
    "g г гр": ("mass", "g", 1),
    "ml мл": ("volume", "ml", 1),
    "l л litro litros liter liters litre litres литр литра литров litr litry litrów": (
        "volume",
        "ml",
        1000,
    ),
    "tb тб": ("storage", "GB", 1000),
    "gb гб": ("storage", "GB", 1),
    "mah мач": ("battery", "mAh", 1),
    "hz гц": ("frequency", "Hz", 1),
    "w вт": ("power", "W", 1),
    "lm лм lumen lumens люмен люмена люменов": ("luminous_flux", "lm", 1),
    "ports -port порта портов puertos porty portów": ("port_count", "ports", 1),
    "mbps mbit/s мбит/с": ("link_speed", "Mbps", 1),
    "gbps gbit/s гбит/с": ("link_speed", "Mbps", 1000),
    "kw квт": ("power", "W", 1000),
}
_LOOKUP = {u: info for aliases, info in _UNITS.items() for u in aliases.split()}
_POWER = {
    symbol: ("power", "W", Decimal(factor))
    for symbol, factor in (("mW", "0.001"), ("MW", "1000000"), ("мВт", "0.001"), ("МВт", "1000000"))
}


def _unit_pattern(symbol: str) -> str:
    # Preserve the distinction between bits (b) and bytes (B).
    if symbol in {"gbps", "mbps"}:
        return symbol[0] + "(?-i:b)ps"
    return re.escape(symbol)


class UnitTable:
    """Compiled once for each parser. Never mutate the built-in lookup."""

    def __init__(self, extra: Mapping[str, tuple[str, str, Decimal]]) -> None:
        self.fields = frozenset(entry[0] for entry in extra.values())
        self.lookup: dict[str, tuple[str, str, int | Decimal]] = {**_LOOKUP, **_POWER, **extra}
        # Keep legacy spellings flexible but preserve case for technical symbols.
        self.units = "|".join(
            _unit_pattern(k) if k in _LOOKUP else f"(?-i:{re.escape(k)})"
            for k in sorted(self.lookup, key=len, reverse=True)
        )
        # Exact counts use the separate pack grammar. Bounds and ranges
        # share the same operators as other quantities.
        self.constraint_units = self.units + "|" + _COUNT_UNIT
        self.lookup.update(dict.fromkeys(_COUNT_UNITS, ("count", "pcs", 1)))
        self.amount = re.compile(
            rf"{_START}(?:(?P<count>\d{{1,5}}){_X})?(?P<num>{_NUM})\s*"
            rf"(?P<unit>{self.units})(?:{_X}(?P<after>\d{{1,5}})(?:\s*{_COUNT_UNIT})?)?(?!\w)",
            re.I,
        )

    def resolve(self, symbol: str) -> tuple[str, str, int | Decimal]:
        return self.lookup.get(symbol) or self.lookup[symbol.lower()]


BUILTIN = UnitTable({})
_MEMORY = re.compile(rf"{_START}(\d{{1,3}})\s*/\s*(\d{{1,4}})\s*(gb|гб|tb|тб)(?!\w)", re.I)
# In "M8 x 1.25 x 30 mm", pitch and length belong to a single thread spec.
_THREAD_PREFIX = re.compile(rf"\b[mм]\s*\d{{1,3}}{_X}$", re.I)
_SIZE = re.compile(
    rf"{_START}({_NUM}){_X}({_NUM})(?:{_X}({_NUM}))?\s*(mm|мм|cm|см|m|м)(?!\w)", re.I
)
_TIRE = re.compile(
    rf"{_START}(\d{{3}})\s*/\s*(\d{{2}})\s*z?[rр](\d{{2}})(?!\d)"
    r"(?:\s+(\d{2,3}(?:/\d{2,3})?)\s*([lmnpqrstuhvwy])\b)?",
    re.I,
)
_OIL = re.compile(rf"{_START}(0|5|10|15|20|25)\s*w\s*[-–‑]?\s*(16|20|30|40|50|60)(?!\w)", re.I)
# Each capture identifies one family across languages. Uncaptured matches
# (RAM hints and computer terms) veto the portable-storage inference.
_MOBILE_FAMILY = re.compile(
    r"\b(?:(smartphone|smartfon|смартфон|мобильный телефон|mobile phone|tel[eé]fono m[oó]vil|"
    r"handy|iphone|айфон|galaxy s\d+|pixel \d+|redmi note \d+)|"
    r"(tablet|tableta|планшет|ipad|айпад|galaxy tab|matepad)|"
    r"(e[- ‑]?(?:book[- ‑]?)?reader|электронная книга|lector electr[oó]nico|"
    r"czytnik e[- ‑]?book[oó]w|kindle|kobo)|"
    r"(music player|mp3[- ]?player|аудиоплеер|mp3[- ]?плеер|musikplayer|"
    r"reproductor de m[uú]sica|odtwarzacz muzyczny|ipod|walkman)|"
    r"v?ram|озу|оперативн\w*|(?:lp|g)?ddr\w*|laptop|notebook|ноутбук|chromebook|desktop|pc)\b",
    re.I,
)


def mobile_family(text: str) -> int | None:
    family = None
    for hit in _MOBILE_FAMILY.finditer(text):
        if hit.lastindex is None or (family is not None and family != hit.lastindex):
            return None
        family = hit.lastindex
    return family


_RAM = r"(?:arbeitsspeicher|pamię(?:ć|ci)\s+ram|ram|озу|(?:lp[- ]?)?ddr[- ]?[2-5][xlt]?(?:-\d{4,5})?|(?:so[- ]?|lr|u|r)?dimm)"
_MEMORY_LABEL = rf"(?:({_RAM})|ssd|hdd|storage|накопитель)"
_MEMORY_PREFIX = re.compile(rf"\b{_MEMORY_LABEL}\s*:?\s*$", re.I)
_MEMORY_SUFFIX = re.compile(rf"\s*{_MEMORY_LABEL}\b", re.I)
_COUNT = re.compile(rf"{_START}(\d{{1,5}})\s*{_COUNT_UNIT}(?!\w)", re.I)


class _Scanner(Protocol):
    def scan(self, text: str) -> Readings | None: ...


def _make_scanner() -> _Scanner | None:
    scanner = getattr(_backend, "Quantities", None)
    if scanner is None:
        return None
    # Reserve constraints, packs, dimensions, tires, oil grades, memory
    # pairs and RAM context for the ordered Python parser.
    prefix = "|".join(_PREFIX.values())
    complex_form = (
        rf"(?:{prefix})\s*[0-9]"
        rf"|[0-9]\s*(?:(?:{BUILTIN.units})\s*)?(?:{_RANGE}|{_ANY}|до|do|[xх×*/])\s*[0-9]"
        rf"|[0-9]\s*(?:w\s*[-–‑]?\s*[0-9]|{_COUNT_UNIT})|{_RAM}"
    )
    number = _NUM.replace(r"\d", "[0-9]")
    amount = rf"(?P<num>{number})\s*(?P<unit>{BUILTIN.units})"
    units = {}
    for key, (attr, unit, factor) in BUILTIN.lookup.items():
        numerator, denominator = factor.as_integer_ratio()
        milli, remainder = divmod(numerator * 1000, denominator)
        if remainder:
            return None
        units[key] = (attr, unit, milli)
    scan: _Scanner = scanner(complex_form, amount, units)
    return scan


_scanner = _make_scanner()
_scan = _scanner.scan if _scanner is not None else None


def _scale(value: str, multiplier: int | Decimal) -> str:
    # Custom factors may have more significant digits than the input.
    precision = 28 if isinstance(multiplier, int) else 15 + len(multiplier.as_tuple().digits)
    with localcontext(Context(prec=precision)):
        number = Decimal(value.replace(",", ".")) * multiplier
        return format(number.normalize(), "f")


def phone_memory(text: str, model_end: int = -1) -> list[Spec]:
    """Read unitless RAM/storage pairs in a phone context."""
    specs = []
    for m in re.finditer(r"(?<![\w/])(\d{1,2})/(64|128|256|512|1024)(?![\w/])", text):
        if m.end(1) != model_end:
            if m[1] not in {"4", "6", "8", "12", "16", "24"}:
                continue
            specs.append(Spec("ram", m[1], "GB", m[0]))
        specs.append(Spec("storage", m[2], "GB", m[0]))
    return specs


def extract_quantities(text: str, table: UnitTable = BUILTIN) -> tuple[Spec, ...]:
    """Return recognized values, normalized units and exact matching substrings."""
    if not isinstance(text, str):
        raise TypeError("expected a string")
    if table is BUILTIN and _scan is not None:
        try:
            readings = _scan(text)
        except UnicodeEncodeError:
            readings = None
        if readings is not None:
            return tuple(Spec(*reading) for reading in readings)
    return _complex_quantities(text, table)


def _complex_quantities(text: str, table: UnitTable) -> tuple[Spec, ...]:
    if not re.search(r"\d", text):
        return ()
    specs: list[Spec] = []
    # Consume compound forms first, so 8/256 GB is never parsed as two drives.
    specs, remaining = extract_constraints(text, table.constraint_units, table.resolve, _scale)
    label_end = 0
    for pattern in (_TIRE, _OIL, _SIZE, _MEMORY, table.amount, _COUNT):
        spans = []
        for m in pattern.finditer(remaining):
            source = text[m.start() : m.end()]
            spans.append(m.span())
            if pattern is _TIRE:
                specs.append(Spec("tire", f"{m[1]}/{m[2]} R{m[3]}", "", text[m.start() : m.end(3)]))
                if m[4]:
                    rating = text[m.start(4) : m.end()]
                    specs.append(Spec("tire_load_index", m[4], "", rating))
                    specs.append(Spec("tire_speed_rating", m[5].upper(), "", rating))
            elif pattern is _OIL:
                specs.append(Spec("viscosity", f"{m[1]}W-{m[2]}", "", source))
            elif pattern is _SIZE:
                if _THREAD_PREFIX.search(text[: m.start()]):
                    continue
                mm = {"mm": 1, "мм": 1, "cm": 10, "см": 10, "m": 1000, "м": 1000}[m[4].lower()]
                dims = "x".join(_scale(s, mm) for s in m.groups()[:3] if s)
                specs.append(Spec("dimensions", dims, "mm", source))
            elif pattern is _MEMORY:
                specs.append(Spec("ram", _scale(m[1], 1), "GB", source))
                specs.append(Spec("storage", _scale(m[2], _LOOKUP[m[3].lower()][2]), "GB", source))
            elif pattern is _COUNT:
                specs.append(Spec("count", str(int(m[1])), "pcs", source))
            else:
                attr, unit, factor = table.resolve(m["unit"])
                if attr == "diagonal":
                    # A year followed by a comma and a screen size is not
                    # a four-digit diagonal. Ignore ambiguous split decimals.
                    if re.match(r"(?:19|20)\d{2},", source):
                        source = source.split(",", 1)[1]
                        specs.append(Spec(attr, _scale(m["num"].split(",")[1], 1), unit, source))
                        continue
                    if len(m["num"]) == 1 and re.search(r"\b\d{2}\s+$", text[: m.start()]):
                        continue
                count = m["count"] or m["after"]
                if attr == "storage":
                    # Bind a label once, on either side of its capacity.
                    # Both "SSD 1 TB RAM 16 GB" and "1 TB SSD 16 GB RAM" are common.
                    before = text[max(label_end, m.start() - 24) : m.start()]
                    label = _MEMORY_PREFIX.search(before)
                    if label is None:
                        label = _MEMORY_SUFFIX.match(text, m.end())
                        if label:
                            label_end = label.end()
                    if label and label[1]:
                        attr = "ram"
                value = _scale(m["num"], factor)
                specs.append(Spec(attr, value, unit, source))
                if count:
                    specs.append(Spec("count", str(int(count)), "pcs", source))
        if spans:
            chars = list(remaining)
            for start, end in spans:
                chars[start:end] = ["#"] * (end - start)
            remaining = "".join(chars)
    # A separate count can qualify a single amount, e.g. "500 ml, 6 pcs".
    counts = [s for s in specs if s.attribute == "count"]
    amounts = [s for s in specs if s.attribute in ("mass", "volume")]
    if len(counts) == len(amounts) == 1 and counts[0].operator == amounts[0].operator == "eq":
        amount, count_spec = amounts[0], counts[0]
        evidence = amount.source if count_spec.source == amount.source else text
        total = _scale(amount.value, int(count_spec.value))
        specs.append(Spec("total_" + amount.attribute, total, amount.unit, evidence))
    return tuple(specs)
