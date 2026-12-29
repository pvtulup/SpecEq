"""Card quality checks share one conservative extraction and merge path."""

import re
from collections.abc import Iterable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import islice
from math import isfinite, sqrt
from random import Random

from ._cards import _KEYS, _attribute, _text
from ._identifiers import _gtin, identifiers
from ._native import NATIVE_BLOCK_SIZE, _backend
from ._policy import _FIELDS
from ._validation import check_collection, check_text
from .normalization import _normalizer
from .parsing import Parser, _default, _product_parser, _resolve_parser
from .products import _key

Card = str | Mapping[str, object]
Value = tuple[str, str]
Fields = dict[str, Value | None]
_META = ("brand", "category", "model", "sku", "gtin", "mpn")
_SPECS = _FIELDS | {"vram", "resolution", "cpu", "gpu"}
_POSITIVE = {"storage", "ram", "vram", "mass", "volume", "diagonal", "count", "battery"}


_ALLOWED = _SPECS | _default._table.fields
_COMPAT = re.compile(r"\bcompatible (?:with|con|avec)\b", re.I)
_CLAUSE = re.compile(r"[\n;]+|[.!?]\s+|,\s+")
_SECONDARY = re.compile(
    r"\b(?:also available (?:in|with)|optional(?:ly)?|replacement for|compatible (?:with|con|avec)|"
    r"supports? up to|expandable (?:up )?to|erweiterbar (?:auf|bis)|"
    r"расширяем\w* до|поддерживает до|также доступ\w*|ampliable hasta|"
    r"(?:box )?includes? (?=.{0,48}\b(?:cable|case|card|charger|adapter|stand)\b)|"
    r"incluye (?=.{0,48}\b(?:funda|cable|cargador)\b))\b",
    re.I,
)
_COMPONENT = re.compile(
    r"^(?:(?:intel|amd) (?:processor|cpu)|(?:black|white|silver|gray) (?:stand|base)|"
    r"(?:карта памяти|чехол|кабель).{0,48}в подарок)$",
    re.I,
)


def _primary_description(text: str) -> str:
    # Preserve separate clauses about the product on either side of a bundle or option.
    return " ".join(
        _SECONDARY.split(part, maxsplit=1)[0].strip()
        for part in _CLAUSE.split(text)
        if not _COMPONENT.fullmatch(part.strip())
    ).strip()


def _extract(parser: Parser, texts: list[str]) -> dict[str, Fields]:
    native = _product_parser() if parser._builtin and type(parser) is Parser else None
    rows: list[Fields | None]
    if native is not None and hasattr(native, "quality_fields"):
        try:
            rows = native.quality_fields(_normalizer, texts)
        except UnicodeEncodeError:
            rows = [None] * len(texts)
    else:
        rows = [None] * len(texts)
    result = {}
    for text, fields in zip(texts, rows, strict=True):
        if fields is None:
            p = parser.parse(text)
            fields = {}
            for s in p.specs:
                v = (s.value, s.unit) if s.operator == "eq" else None
                fields[s.attribute] = v if fields.get(s.attribute, v) == v else None
            # An inferred model code is not a seller SKU. Use labeled IDs only.
            for key in ("brand", "category", "model"):
                if label := getattr(p, key):
                    fields[key] = (label, "")
        result[text] = fields
    return result


def _display(value: Value) -> str:
    return " ".join(value).strip()


@dataclass(slots=True)
class _Row:
    original: Mapping[str, object]
    explicit: dict[str, str]
    valid: dict[str, Value]
    conflicts: dict[str, dict[str, str]]
    invalid: set[str]
    ambiguous: set[str]


def _read_value(parser: Parser, key: str, raw: str) -> Value | None:
    if parser is _default and len(raw) <= 64:
        return _builtin_value(key, raw)
    return _value(parser, key, raw)


@lru_cache(maxsize=1024)
def _builtin_value(key: str, raw: str) -> Value | None:
    return _value(_default, key, raw)


def _value(parser: Parser, key: str, raw: str) -> Value | None:
    try:
        spec = _attribute(parser, key, raw)
    except ValueError:
        return None
    return spec.value, spec.unit


def _merge(
    parser: Parser,
    allowed: set[str],
    data: Mapping[str, object],
    title: str,
    description: str,
    ids: dict[str, set[str]],
    explicit: dict[str, str],
    parsed: dict[str, Fields],
) -> _Row:
    valid: dict[str, Value] = {}
    invalid: set[str] = set()
    ambiguous: set[str] = set()
    different = set()
    supplied: Fields = {}
    for key, raw in explicit.items():
        if not raw:
            continue
        if key in _META:
            if key == "gtin":
                if not (code := _gtin(raw, key)):
                    invalid.add(key)
                    continue
                raw = code
            elif key == "brand":
                raw = parser._brands.names.get(raw.casefold(), raw)
            elif key == "category":
                raw = parser._categories.names.get(raw.casefold(), raw)
            supplied[key] = (raw, "")
        else:
            value = _read_value(parser, key, raw)
            if value is None:
                invalid.add(key)
            else:
                supplied[key] = value
    title_fields = parsed.get(title, {})
    if ids:
        title_fields = title_fields.copy()
        for kind, codes in ids.items():
            title_fields[kind.lower()] = (next(iter(codes)), "") if len(codes) == 1 else None
    sources = (
        ("title", title_fields),
        ("description", parsed.get(description, {})),
        ("card", supplied),
    )
    for _, fields in sources:
        for key, value in fields.items():
            if key not in allowed and key not in _META:
                continue
            if value is None:
                ambiguous.add(key)
                continue
            if key in _POSITIVE and value[0] == "0":
                invalid.add(key)
                continue
            old = valid.get(key)
            if old is not None and old != value:
                if key not in _META or key == "sku" or _key(old[0]) != _key(value[0]):
                    different.add(key)
            if old is None:
                valid[key] = value
    conflicts = {
        key: {origin: _display(v) for origin, source in sources if (v := source.get(key))}
        for key in sorted(different)
    }
    if invalid or ambiguous or different:
        for key in invalid | ambiguous | different:
            valid.pop(key, None)
    return _Row(data, explicit, valid, conflicts, invalid, ambiguous)


_Prepared = tuple[Mapping[str, object], str, str, dict[str, set[str]], dict[str, str]]


def _prepare(item: Card, allowed: set[str]) -> _Prepared:
    data: Mapping[str, object] = {"title": item} if isinstance(item, str) else item
    if type(data) is not dict and not isinstance(data, Mapping):
        raise TypeError("expected a title or a card mapping")
    for key in data:
        if key not in _KEYS:
            raise ValueError(f"unsupported card field: {key!r}")
    title, ids = identifiers(_text(data.get("title"), "title"))
    description = _text(data.get("description"), "description")
    if description and " " in description:
        description = _primary_description(description)
    if "compatible " in title.lower():
        title = _COMPAT.split(title, maxsplit=1)[0].strip()
    attrs = data.get("attributes", {})
    if type(attrs) is not dict and not isinstance(attrs, Mapping):
        raise TypeError("attributes must be a mapping")
    explicit = {k: _text(data[k], k) for k in _META if k in data}
    for k, raw in attrs.items():
        check_text(k, "attribute")
        if k not in allowed:
            raise ValueError(f"unsupported attribute: {k!r}")
        if v := _text(raw, k):
            explicit[k] = v
    return data, title, description, ids, explicit


@lru_cache(maxsize=256)
def _description_fields(text: str) -> Fields:
    # _merge only reads these values. Never expose the cached dictionary to callers.
    return _extract(_default, [text])[text]


def _single(card: Card, parser: Parser) -> _Row:
    # Avoid constructing the streaming block and title index for a single card.
    allowed = _ALLOWED if parser is _default else _SPECS | parser._table.fields
    prepared = _prepare(card, allowed)
    _, title, description, _, _ = prepared
    texts = [title] if title else []
    if description and description != title:
        if parser is _default and len(description) <= 128:
            parsed = _extract(parser, texts)
            parsed[description] = _description_fields(description)
            return _merge(parser, allowed, *prepared, parsed)
        texts.append(description)
    return _merge(parser, allowed, *prepared, _extract(parser, texts))


def _rows(cards: Iterable[Card], parser: Parser) -> Iterator[_Row]:
    source = iter(cards)
    allowed = _SPECS | parser._table.fields
    while block := list(islice(source, NATIVE_BLOCK_SIZE)):
        pending = []
        texts: dict[str, None] = {}
        for item in block:
            data, title, description, ids, explicit = _prepare(item, allowed)
            if title:
                texts[title] = None
            if description:
                texts[description] = None
            pending.append((data, title, description, ids, explicit))
        parsed = _extract(parser, list(texts))
        for data, title, description, ids, explicit in pending:
            yield _merge(parser, allowed, data, title, description, ids, explicit, parsed)


def _suggestions(row: _Row, parser: Parser, outliers: list[str]) -> dict[str, str]:
    result = {}
    for key, value in sorted(row.valid.items()):
        if row.explicit.get(key) or key in outliers:
            continue
        text = _display(value)
        # Some catalog concepts only parse in context. Never write a
        # standalone value the structured-card reader cannot consume.
        if key in _META or _read_value(parser, key, text) == value:
            result[key] = text
    return result


def _number(value: Value) -> float | None:
    if not value[1]:
        return None
    try:
        n = float(value[0])
    except ValueError:
        return None
    return n if isfinite(n) else None


def _category(row: _Row) -> str:
    return row.valid.get("category", ("", ""))[0].casefold()


def _reference(row: _Row, reference: Mapping[str, object] | None) -> Mapping[str, object]:
    if reference is None:
        return {}
    if not isinstance(reference, Mapping):
        raise TypeError("reference must be a profile mapping")
    category = _category(row)
    if not category or category not in reference:
        return {}
    group = reference[category]
    if not isinstance(group, Mapping) or not isinstance(group.get("fields"), Mapping):
        raise ValueError("expected a profile with category fields")
    return group


def _outliers(row: _Row, group: Mapping[str, object]) -> list[str]:
    if not group:
        return []
    fields = group["fields"]
    assert isinstance(fields, Mapping)
    result = []
    for key, value in row.valid.items():
        if not value[1]:
            continue
        n = _number(value)
        if n is None:
            continue
        try:
            stats = fields.get(key, {})
            limits = stats.get("bounds", {}).get(value[1])
            if limits is None:
                limits = stats.get("ranges", {}).get(value[1])
            if limits is None:
                continue
            low, high = limits
            if not (isfinite(low) and isfinite(high) and low <= high):
                raise ValueError
            if not low <= n <= high:
                result.append(key)
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"invalid reference range for {_category(row)}.{key}") from exc
    return sorted(result)


def validate(
    card: Card,
    *,
    required: Iterable[str] | None = None,
    reference: Mapping[str, object] | None = None,
    parser: Parser | None = None,
) -> dict[str, object]:
    """Report source conflicts, invalid values and missing structured fields."""
    engine = _resolve_parser(parser)
    row = _single(card, engine)
    group = _reference(row, reference)
    if required is None:
        inferred = group.get("required", ())
        if not isinstance(inferred, (list, tuple)):
            raise ValueError("expected a list of required fields in reference")
        required = inferred
    check_collection(required, "required")
    names = set()
    for key in required:
        check_text(key, "required field")
        if key not in _KEYS and key not in _SPECS and key not in engine._table.fields:
            raise ValueError(f"unsupported required field: {key!r}")
        if key == "attributes":
            raise ValueError("require individual attributes")
        names.add(key)
    missing = {k for k in names if not row.explicit.get(k)}
    for k in ("title", "description"):
        if k in names and _text(row.original.get(k), k):
            missing.discard(k)
    bad = missing | row.invalid | row.ambiguous | row.conflicts.keys()
    total = len(names | row.valid.keys() | bad)
    outliers = _outliers(row, group)
    return {
        "quality_score": (total - len(bad)) / total if total else None,
        "missing": sorted(missing),
        "outliers": outliers,
        "invalid": sorted(row.invalid),
        "ambiguous": sorted(row.ambiguous),
        "conflicts": row.conflicts,
        "suggestions": _suggestions(row, engine, outliers),
    }


def enrich(
    card: Card, *, reference: Mapping[str, object] | None = None, parser: Parser | None = None
) -> dict[str, object]:
    """Copy the card and fill only empty fields with unambiguous exact values."""
    engine = _resolve_parser(parser)
    row = _single(card, engine)
    result = dict(row.original)
    original = result.get("attributes", {})
    assert isinstance(original, Mapping)
    attrs = dict(original)
    for k, value in _suggestions(row, engine, _outliers(row, _reference(row, reference))).items():
        if k in _META:
            result[k] = value
        else:
            attrs[k] = value
    if attrs or "attributes" in result:
        result["attributes"] = attrs
    return result


_CAPACITY = 2048
_Bounds = dict[str, tuple[float, float]]
_Samples = dict[str, list[float]]


@dataclass(slots=True)
class _Measure:
    low: float
    high: float
    sample: list[float] = field(default_factory=list)
    seen: int = 0
    rng: Random | None = None

    def add(self, n: float) -> None:
        if n < self.low:
            self.low = n
        elif n > self.high:
            self.high = n
        self.seen += 1
        if self.seen <= _CAPACITY:
            self.sample.append(n)
            return
        # Reservoir sampling gives late observations the same chance as early ones.
        if self.rng is None:
            self.rng = Random(0)
        index = int(self.rng.random() * self.seen)
        if index < _CAPACITY:
            self.sample[index] = n


def _quartile(data: list[float], k: int) -> float:
    # Linear interpolation with the same operation order as Rust.
    i, remainder = divmod((len(data) - 1) * k, 4)
    return data[i] + (data[i + 1] - data[i]) * (remainder / 4)


def _summary_python(
    fields: list[tuple[int, _Samples]], size: int, threshold: float
) -> list[tuple[bool, _Bounds]]:
    result = []
    for count, samples in fields:
        bounds = {}
        for unit, values in samples.items():
            ordered = sorted(values)
            a, b = _quartile(ordered, 1), _quartile(ordered, 3)
            if a > 0:
                # Log-scale Tukey fences, without taking logs or rounding measurements.
                ratio = b / a
                factor = 2.0 if a == b else ratio * sqrt(ratio)
                lo, hi = a / factor, b * factor
            else:
                margin = 1.5 * (b - a)
                lo, hi = a - margin, b + margin
            if isfinite(lo) and isfinite(hi):
                bounds[unit] = (lo, hi)
        result.append((count / size >= threshold, bounds))
    return result


_summary = getattr(_backend, "quality_summary", _summary_python)


@dataclass(slots=True)
class _Stats:
    count: int = 0
    filled: int = 0
    conflicts: int = 0
    invalid: int = 0
    ambiguous: int = 0
    measures: dict[str, _Measure] = field(default_factory=dict)

    def update(self, row: _Row, key: str) -> None:
        self.filled += bool(row.explicit.get(key))
        value = row.valid.get(key)
        if value is None:
            self.conflicts += key in row.conflicts
            self.invalid += key in row.invalid
            self.ambiguous += key in row.ambiguous
            return
        self.count += 1
        if not value[1]:
            return
        n = _number(value)
        if n is not None:
            unit = value[1]
            if unit not in self.measures:
                self.measures[unit] = _Measure(n, n)
            self.measures[unit].add(n)

    def summary(self, size: int, bounds: _Bounds) -> dict[str, object]:
        return {
            **({"bounds": {u: list(v) for u, v in sorted(bounds.items())}} if bounds else {}),
            "count": self.count,
            "coverage": self.count / size,
            "filled": self.filled,
            "conflicts": self.conflicts,
            "invalid": self.invalid,
            "ambiguous": self.ambiguous,
            "ranges": {u: [m.low, m.high] for u, m in sorted(self.measures.items())},
        }


def profile(
    cards: Iterable[Card],
    *,
    min_samples: int = 30,
    required_coverage: float = 0.9,
    parser: Parser | None = None,
) -> dict[str, object]:
    """Summarize usable values per category in bounded blocks."""
    if type(min_samples) is not int:
        raise TypeError("min_samples must be an integer")
    if min_samples < 4:
        raise ValueError("min_samples must be at least 4")
    if isinstance(required_coverage, bool) or not isinstance(required_coverage, (int, float)):
        raise TypeError("required_coverage must be a number")
    if not 0 < required_coverage <= 1:
        raise ValueError("required_coverage must be in (0, 1]")
    check_collection(cards, "cards")
    if isinstance(cards, Mapping):
        raise TypeError("cards must be an iterable of cards")
    counts: dict[str, int] = {}
    groups: dict[str, dict[str, _Stats]] = {}
    for row in _rows(cards, _resolve_parser(parser)):
        category = _category(row)
        counts[category] = counts.get(category, 0) + 1
        fields = groups.setdefault(category, {})
        keys: AbstractSet[str] = row.valid.keys()
        if row.invalid or row.ambiguous or row.conflicts:
            keys = keys | row.invalid | row.ambiguous | row.conflicts.keys()
        for key in keys:
            if key not in fields:
                fields[key] = _Stats()
            fields[key].update(row, key)
    result: dict[str, object] = {}
    for category, size in sorted(counts.items()):
        entries = sorted(groups[category].items())
        samples = [
            (stats.count, {u: m.sample for u, m in stats.measures.items() if m.seen >= min_samples})
            for _, stats in entries
        ]
        estimates = (
            _summary(samples, size, required_coverage)
            if category and size >= min_samples
            else [(False, {})] * len(entries)
        )
        required = []
        summaries = {}
        for (key, stats), (common, bounds) in zip(entries, estimates, strict=True):
            if common and key not in {"category", "sku", "gtin", "mpn"}:
                required.append(key)
            summaries[key] = stats.summary(size, bounds)
        result[category] = {"count": size, "required": required, "fields": summaries}
    return result
