"""Validate comparison options once per call or batch."""

from collections.abc import Iterable, Mapping
from decimal import Decimal

from ._attributes import _DOMAINS, _TERMS, _VERSIONS
from ._quantities import _COUNT_UNITS, _UNITS, BUILTIN, UnitTable
from .normalization import _LONG_UNITS

Tolerance = Mapping[str, int | float | Decimal]
_NUMERIC = {attr for attr, _, _ in _UNITS.values()} | {"count", "ram", "total_mass", "total_volume"}
_FIELDS = (
    _NUMERIC
    | set(_VERSIONS)
    | set(_DOMAINS)
    | {"thread_pitch", "fastener_length", "inseam", "tire_load_index", "tire_speed_rating"}
    | (set(_TERMS) - {"accessory"})
    | {"shoe_size", "tire", "dimensions", "viscosity"}
)


_RESERVED = (
    _FIELDS
    | set(_TERMS)
    | {
        "brand",
        "category",
        "model",
        "series",
        "sku",
        "device",
        "bundle",
        "identity",
        "series_model",
        "drive_model",
        "cpu",
        "gpu",
        "vram",
        "resolution",
        "compatible_with",
        "original",
        "normalized",
        "specs",
    }
)
_RESERVED_UNITS = set(BUILTIN.lookup) | set(_LONG_UNITS) | set(_COUNT_UNITS)


def build_units(attributes: Mapping[str, Mapping[str, object]] | None) -> UnitTable:
    if attributes is None:
        return BUILTIN
    if not isinstance(attributes, Mapping):
        raise TypeError("attributes must map field names to unit definitions")
    extra: dict[str, tuple[str, str, Decimal]] = {}
    for field, definition in attributes.items():
        if not isinstance(field, str) or not field.isidentifier() or field.lower() in _RESERVED:
            raise ValueError(f"invalid or reserved attribute name: {field!r}")
        if not isinstance(definition, Mapping) or set(definition) - {"unit", "units"}:
            raise ValueError(f"{field}: expected a definition with unit and optional units")
        base, aliases = definition.get("unit"), definition.get("units", {})
        if not isinstance(base, str) or not base.strip():
            raise ValueError(f"{field}: expected a non-empty base unit")
        if not isinstance(aliases, Mapping):
            raise TypeError(f"{field}: units must map unit symbols to factors")
        for symbol, factor in ((base, 1), *aliases.items()):
            if not isinstance(symbol, str) or not symbol.strip() or symbol.strip() != symbol:
                raise ValueError(f"{field}: invalid unit {symbol!r}")
            if isinstance(factor, bool) or not isinstance(factor, (int, float, Decimal)):
                raise TypeError(f"{field}: expected a numeric factor for {symbol!r}")
            value = Decimal(str(factor))
            if not value.is_finite() or value <= 0:
                raise ValueError(f"{field}: expected a positive finite factor for {symbol!r}")
            entry = (field, base, value)
            if (
                symbol in _RESERVED_UNITS
                or symbol.lower() in _RESERVED_UNITS
                or extra.setdefault(symbol, entry) != entry
            ):
                raise ValueError(f"{field}: conflicting unit {symbol!r}")
    return UnitTable(extra) if extra else BUILTIN


def _names(values: Iterable[str] | None, table: UnitTable) -> frozenset[str]:
    if values is None:
        return frozenset()
    if isinstance(values, str):
        values = [values]
    names = frozenset(values)
    for name in names:
        if name not in _FIELDS and name not in table.fields:
            raise ValueError(f"unsupported specification field: {name!r}")
    return names


class Policy:
    def __init__(
        self,
        ignore: Iterable[str] | None = None,
        tolerance: Tolerance | None = None,
        required: Iterable[str] | None = None,
        table: UnitTable = BUILTIN,
    ) -> None:
        self.table = table
        self.ignore = _names(ignore, table)
        self.required = _names(required, table)
        self.tolerance: dict[str, Decimal] = {}
        if tolerance is not None:
            if not isinstance(tolerance, Mapping):
                raise TypeError("tolerance must map numeric fields to absolute deviations")
            for name, value in tolerance.items():
                if name not in _NUMERIC and name not in table.fields:
                    raise ValueError(f"unsupported tolerance field: {name!r}")
                if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
                    raise TypeError(f"tolerance for {name} must be a number")
                amount = Decimal(str(value))
                if not amount.is_finite() or amount < 0:
                    raise ValueError(f"tolerance for {name} must be finite and nonnegative")
                self.tolerance[name] = amount
        overlap = self.ignore & (self.required | self.tolerance.keys())
        if overlap:
            raise ValueError(f"ignored field also required or given tolerance: {sorted(overlap)}")
        self.memory = bool(
            {"ram", "storage"} & (self.required | self.ignore | self.tolerance.keys())
        )
