"""Parse quantity predicates before the exact-quantity parser runs."""

import re
from collections.abc import Callable
from decimal import Decimal
from functools import lru_cache

from ._spec import Spec, Status

_NUM = r"\d{1,9}(?:[.,]\d{1,6})?"
_PREFIX = {
    "ge": r">=|≥|не менее|не меньше|от|at least|minimum|mindestens|ab\s|al menos|co najmniej|od",
    "le": r"<=|≤|не более|не больше|до|up to|at most|maximum|höchstens|bis zu|hasta|como máximo|como maximo|maksymalnie|do",
    "gt": r">|больше|более|more than|over|mehr als|más de|powyżej",
    "lt": r"<|меньше|менее|less than|under|weniger als|menos de|poniżej",
}
_ANY = r"или|or|oder|o|lub"
_RANGE = r"[-–—]|to|bis|a"
_START = r"(?<![\w.,+-])"


@lru_cache(maxsize=16)
def _expression(unit: str) -> re.Pattern[str]:
    prefix = "|".join(f"(?P<{key}>{pattern})" for key, pattern in _PREFIX.items())
    # "до" and "do" can also introduce a lone upper bound after a model
    # number. Require a range prefix or a unit on the first endpoint.
    until = r"(?(from)(?:до|do)|(?(first_unit)(?:до|do)|(?!)))"
    return re.compile(
        rf"{_START}(?:(?P<from>(?:от|from|von|de|od)\s+)?(?P<lower>{_NUM})\s*"
        rf"(?P<first_unit>{unit})?\s*(?:(?P<any>{_ANY})|{_RANGE}|{until})\s*|(?:{prefix})\s*)"
        rf"(?P<upper>{_NUM})\s*(?P<unit>{unit})(?!\w)",
        re.I,
    )


def extract_constraints(
    text: str,
    units: str,
    resolve: Callable[[str], tuple[str, str, int | Decimal]],
    scale: Callable[[str, int | Decimal], str],
) -> tuple[list[Spec], str]:
    specs: list[Spec] = []

    def consume(m: re.Match[str]) -> str:
        attr, unit, factor = resolve(m["unit"])
        first = resolve(m["first_unit"] or m["unit"])
        if first[0] != attr:
            return m[0]
        if attr == "storage" and (
            re.search(r"\b(?:ram|озу)\s*:?\s*$", text[: m.start()], re.I)
            or re.match(r"\s*(?:ram|озу)\b", text[m.end() :], re.I)
        ):
            attr = "ram"
        upper = scale(m["upper"], factor)
        if m["lower"]:
            low = scale(m["lower"], first[2])
            # A device model followed by a dash and capacity is common in
            # listings. Keep that text available to the model rules.
            if (
                attr in {"ram", "storage"}
                and not m["from"]
                and not m["first_unit"]
                and not m["any"]
                and Decimal(low) > Decimal(upper)
                and text[: m.start()].strip()
            ):
                return m[0]
            specs.extend(
                [
                    Spec(attr, low, unit, m[0], "any" if m["any"] else "ge"),
                    Spec(attr, upper, unit, m[0], "any" if m["any"] else "le"),
                ]
            )
        else:
            for op in ("ge", "le", "gt", "lt"):
                if m[op]:
                    specs.append(Spec(attr, upper, unit, m[0], op))
        return "#" * len(m[0])

    masked = _expression(units).sub(consume, text)
    return specs, masked


def constraint_status(expected: list[Spec], actual: list[Spec]) -> Status:
    if len({s.value for s in actual}) != 1 or any(s.operator != "eq" for s in actual):
        return "unknown"
    if any(s.operator == "ne" for s in expected):
        if len(expected) != 1:
            return "unknown"
        return "conflict" if expected[0].value == actual[0].value else "match"
    value = Decimal(actual[0].value)
    if any(s.operator == "any" for s in expected):
        if len(expected) != 2 or not all(s.operator == "any" for s in expected):
            return "unknown"
        return "match" if any(value == Decimal(s.value) for s in expected) else "conflict"
    lower = [Decimal(s.value) for s in expected if s.operator in ("ge", "gt")]
    upper = [Decimal(s.value) for s in expected if s.operator in ("le", "lt")]
    if lower and upper:
        start, end = max(lower), min(upper)
        if start > end or (
            start == end
            and any(s.operator in ("gt", "lt") and Decimal(s.value) == start for s in expected)
        ):
            return "unknown"
    for s in expected:
        bound = Decimal(s.value)
        if not {
            "ge": value >= bound,
            "gt": value > bound,
            "le": value <= bound,
            "lt": value < bound,
            "eq": value == bound,
        }[s.operator]:
            return "conflict"
    return "match"
