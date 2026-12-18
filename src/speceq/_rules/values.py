import math
import re
from collections.abc import Iterable

from .parsing import Measure, Parsed


def _values_close(kind: str, a: float, b: float) -> bool:
    if kind in ("memory", "ram", "storage", "vram"):
        if min(abs(a), abs(b)) < 1:
            return abs(a - b) <= 0.01
        return abs(a - b) <= max(0.75, a * 0.035)
    if kind in ("weight", "volume"):
        return abs(a - b) <= max(2.0, a * 0.025)
    if kind == "diagonal":
        return abs(a - b) <= max(1.5, a * 0.015)
    if kind == "length":
        return abs(a - b) <= max(1.5, a * 0.02)
    if kind in (
        "power",
        "den",
        "percent",
        "battery_ah",
        "voltage",
        "current",
        "dose_mg",
        "rpm",
        "density",
        "temperature",
    ):
        return abs(a - b) <= max(0.05, a * 0.02)
    if kind == "battery_mah":
        return abs(a - b) <= max(25.0, a * 0.03)
    if kind == "frequency":
        return abs(a - b) <= max(1.0, a * 0.02)
    return math.isclose(a, b)


def _has_compatible(q_values: Iterable[Measure], t_values: Iterable[Measure]) -> bool:
    q_list = list(q_values)
    t_list = list(t_values)
    return any(_values_close(q.kind, q.value, t.value) for q in q_list for t in t_list)


def _weight_compatible(
    q: Parsed, t: Parsed, q_values: Iterable[float], t_values: Iterable[float]
) -> bool:
    q_weights = list(q_values)
    t_weights = list(t_values)
    if any(_values_close("weight", qv, tv) for qv in q_weights for tv in t_weights):
        return True
    if "корм" in q.text and any(
        qv >= 5000 and qv % 1000 == 0 and qv <= tv < qv + 1000
        for qv in q_weights
        for tv in t_weights
    ):
        return True
    generation_pack = re.search(r"(?<!\d)([1-6])\s+(\d{3})\s*(?:гр|г|g)\b", q.raw, re.I)
    return bool(
        generation_pack
        and generation_pack.group(2) != "000"
        and re.search(rf"(?<!\d){generation_pack.group(1)}(?!\d)", t.text)
        and any(_values_close("weight", float(generation_pack.group(2)), tv) for tv in t_weights)
    )
