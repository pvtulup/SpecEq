"""Lazy bindings for native comparison of built-in requirements."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, NamedTuple

from . import _attributes as attrs
from . import _quantities as quantities
from ._colors import FAMILIES
from ._conditions import NO_WEAR, PACKAGING, STATUS
from ._constraints import _ANY, _PREFIX, _RANGE, _expression
from ._native import PatternFilter, _backend
from ._rules import categories as cat
from ._rules import parsing as p
from ._rules import product_type, series, variants
from ._rules.codes import _TOKEN_KNOWN_BRANDS

_title: Any = getattr(_backend, "Title", None)
available = _title is not None
Projection: Any = getattr(_backend, "Projection", None)


@lru_cache(maxsize=p._TITLE_PARSE_CACHE_SIZE)
def _cached(text: str) -> Any:
    return _title(text, True)


# Keep occasional descriptions out of the ordinary title LRU. An explicit
# length limit remains a hard ceiling, including when retention is disabled.
_LONG_LIMIT = 4_096 if "SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH" not in os.environ else 0
_LONG_SIZE = min(64, p._TITLE_PARSE_CACHE_SIZE // 16) if _LONG_LIMIT else 0


@lru_cache(maxsize=_LONG_SIZE)
def _long_cached(text: str) -> Any:
    return _title(text, True)


def title(text: str) -> Any:
    if len(text) <= p._PARSE_CACHE_MAX_TEXT_LENGTH:
        return _cached(text)
    if _LONG_SIZE and len(text) <= _LONG_LIMIT:
        return _long_cached(text)
    return _title(text)


def handles(block: list[str] | tuple[str, ...], start: int) -> list[Any]:
    """Admit at most one cache capacity per scan, preserving the prefix on repeats."""
    remaining = p._TITLE_PARSE_CACHE_SIZE - start
    if remaining >= len(block):
        # Let the LRU wrapper serve short titles without a Python call per hit.
        if max(map(len, block), default=0) <= p._PARSE_CACHE_MAX_TEXT_LENGTH:
            return list(map(_cached, block))
        return list(map(title, block))
    if remaining <= 0:
        return list(map(_title, block))
    items = list(map(title, block[:remaining]))
    items.extend(map(_title, block[remaining:]))
    return items


@lru_cache(maxsize=1)
def compiler() -> Any:
    """Compile the same pattern tables as the reference parser once."""
    q = quantities
    patterns = {
        "tire": q._TIRE,
        "oil": q._OIL,
        "size": q._SIZE,
        "thread_prefix": q._THREAD_PREFIX,
        "memory": q._MEMORY,
        "memory_prefix": q._MEMORY_PREFIX,
        "mobile_family": q._MOBILE_FAMILY,
        "amount": q.BUILTIN.amount,
        "count": q._COUNT,
        **attrs._DOMAIN_CONTEXT,
        "no_wear": NO_WEAR,
        "screen_hint": attrs._SCREEN_HINT,
        "screen_extra": attrs._SCREEN_EXTRA,
        "part_before": attrs._PART_BEFORE,
        "link_before": attrs._LINK_BEFORE,
        "part_after": attrs._PART_AFTER,
        "light_before": attrs._LIGHT_BEFORE,
        "light_after": attrs._LIGHT_AFTER,
        "surface": attrs._SURFACE,
        **attrs._TERM_CONTEXT,
        "food_exclusion": attrs._FOOD_EXCLUSION,
        "free_suffix": attrs._FREE_SUFFIX,
        "atx_version": attrs._ATX_VERSION,
        "coffee_context": attrs._COFFEE,
        "regular_coffee": attrs._REGULAR_COFFEE,
        "caffeine_free": attrs._CAFFEINE_FREE,
        "tire_context": attrs._TIRE_CONTEXT,
        "apparel_context": attrs._APPAREL,
        "screen_context": attrs._SCREEN,
        "size_prefix": attrs._SIZE_PREFIX,
        "version_suffix": attrs._VERSION_SUFFIX,
        "device": attrs._DEVICE,
        "unit": p._MEASURE_UNIT_RX,
        "range": p._MEASURE_RANGE_RX,
        "unit_pair": p._MEMORY_UNIT_PAIR_RX,
        "explicit_pair": p._MEMORY_EXPLICIT_UNIT_PAIR_RX,
        "comma_pair": p._MEMORY_COMMA_SSD_PAIR_RX,
        "pair": p._MEMORY_PAIR_RX,
        "spaced": p._MEMORY_SPACED_RX,
        "bare": p._MEMORY_BARE_SPACED_RX,
        "phone_storage": p._MEMORY_BARE_PHONE_STORAGE_RX,
        "dim_x": p._DIMENSION_X_RX,
        "dim_na": p._DIMENSION_NA_RX,
        "dim_between": p._DIMENSION_UNIT_BETWEEN_RX,
        "dim_suffix": p._DIMENSION_SUFFIX_UNIT_RX,
        "ratio": series._RATIO_RX,
        "sheets": variants._SHEETS,
        "layers": variants._PAPER_LAYER_NUMBER_RX,
        "layer_words": variants._PAPER_LAYER_WORD_RX,
        **dict(p._MEASURE_CONTEXT_PATTERNS),
        **{f"tire{i}": rx for i, rx in enumerate(p._TIRE_PATTERNS)},
    }
    sources = {key: rx.pattern for key, rx in patterns.items()}
    sources.update(
        {f"hint_{key}": hint for key, hint in (attrs._DOMAIN_HINTS | attrs._TERM_HINTS).items()}
    )
    # Native candidates use the same lowercase size guard as Python.
    sources["hint_shoe_size"] = attrs._SIZE.pattern.lower()
    sources["memory_suffix"] = "^" + q._MEMORY_SUFFIX.pattern
    # Every range, alternative or bound ends with an operator and a number.
    sources["constraint_hint"] = rf"(?:{'|'.join(_PREFIX.values())}|{_RANGE}|{_ANY}|до|do)\s*[0-9]"
    # fancy-regex spells a named capture condition (?(<name>)...).
    sources["constraint"] = (
        _expression(q.BUILTIN.constraint_units)
        .pattern.replace("(?(from)", "(?(<from>)")
        .replace("(?(first_unit)", "(?(<first_unit>)")
    )
    n = cat._WEAR_NUMERIC_SIZE_RX
    size = cat._WEAR_SIZE_VALUE_RX
    marker = r"(?:размер\w*|р\.?(?!\w))"
    sources.update(
        wear="|".join(cat._WEAR_CONTEXT_STEMS),
        child="|".join(cat._CHILD_WEAR_STEMS),
        marked=rf"{marker}\s*[:№#-]?\s*({size})",
        trailing=rf"({size})\s*{marker}",
        between=rf"(?<![\w.,])({n})\s*[-–—/]\s*({n})(?![\w.,])",
        terminal=rf"(?<![\w.,])({n})\s*$",
        signed=p._SIGNED_DIOPTER_RX.pattern,
    )
    sources.update(attrs._SHOE_CONTEXT)
    sources["packaging"] = "^" + PACKAGING.pattern
    sources["new_suffix"] = "^" + attrs._NEW_SUFFIX.pattern
    sources["light_context"] = attrs._LIGHT
    sources["bundle"] = product_type.BUNDLE.pattern
    patterns_by_series = series._series_patterns()
    index = series._series_filter()
    assert _backend is not None and isinstance(index, PatternFilter)
    return _backend.Batch(
        p._code_index,
        q._scanner,
        set(_TOKEN_KNOWN_BRANDS),
        (
            [(key, rx.pattern, list(attrs._TERMS.get(key, {}))) for key, rx in attrs._GROUPS],
            attrs._SHOE_CHARTS,
            FAMILIES,
            STATUS,
            [rx.pattern for rx in product_type.PATTERNS],
        ),
        sources,
        [(name, rx.pattern) for name, _, rx in patterns_by_series],
        index.index,
    )


class Options(NamedTuple):
    raw: str
    ignored: set[str]
    tolerance: set[str]
    attributes: set[str]
    memory: bool
    incompatible: tuple[product_type.Test, ...]
