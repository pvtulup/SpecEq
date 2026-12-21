"""Validate comparison options once per call or batch."""

from collections.abc import Iterable, Mapping
from decimal import Decimal

from ._attributes import _TERMS
from ._quantities import _UNITS

Tolerance = Mapping[str, int | float | Decimal]
_NUMERIC = {attr for attr, _, _ in _UNITS.values()} | {"count", "ram", "total_mass", "total_volume"}
_FIELDS = (
    _NUMERIC | (set(_TERMS) - {"accessory"}) | {"shoe_size", "tire", "dimensions", "viscosity"}
)


def _names(values: Iterable[str] | None) -> frozenset[str]:
    if values is None:
        return frozenset()
    if isinstance(values, str):
        values = [values]
    names = frozenset(values)
    for name in names:
        if name not in _FIELDS:
            raise ValueError(f"unsupported specification field: {name!r}")
    return names


class Policy:
    def __init__(
        self,
        ignore: Iterable[str] | None = None,
        tolerance: Tolerance | None = None,
        required: Iterable[str] | None = None,
    ) -> None:
        self.ignore = _names(ignore)
        self.required = _names(required)
        self.tolerance: dict[str, Decimal] = {}
        if tolerance is not None:
            if not isinstance(tolerance, Mapping):
                raise TypeError("tolerance must map numeric fields to absolute deviations")
            for name, value in tolerance.items():
                if name not in _NUMERIC:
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
