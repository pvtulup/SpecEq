from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from functools import _CacheInfo
import time
from collections.abc import Callable, Sequence

from .brands import _brand_conflict, _same_brand_model_conflict
from .categories import (
    _bike_tire_conflict,
    _category_requirement_conflict,
    _context_dimension_conflict,
    _count_conflict,
    _current_conflict,
    _diameter_conflict,
    _drill_bit_conflict,
    _explicit_tv_diagonal_conflict,
    _explicit_weight_conflict,
    _filter_cartridge_conflict,
    _furniture_size_conflict,
    _pack_count_conflict,
    _ram_kit_conflict,
    _same_pack_weight_product,
    _size_conflict,
    _size_token_conflict,
    _subscription_conflict,
    _thread_conflict,
    _wiper_conflict,
    remove_wear_sizes_from_query,
)
from .codes import _generic_code_conflict, _known_brand_code_conflict, _shared_context_code_conflict
from .measurements import (
    _dimension_conflict,
    _diopter_conflict,
    _measure_conflict,
    _oil_conflict,
    _tire_conflict,
)
from .parsing import (
    _EVALUATION_CACHE,
    _PARSE_CACHE_MAX_TEXT_LENGTH,
    _QUERY_PARSE_CACHE_SIZE,
    _TITLE_PARSE_CACHE_SIZE,
    Parsed,
    _parse_query_cache_entry,
    _parse_query_cached,
    _parse_title_cache_entry,
    _parse_title_cached,
)
from .phones import _phone_conflict, _phone_iphone
from .semantic import _semantic_conflict
from .series import _series_conflict
from .variants import (
    _ddr_conflict,
    _model_suffix_conflict,
    _paper_conflict,
    _ratio_conflict,
    _resolution_conflict,
    _slash_model_conflict,
    _tire_index_conflict,
)


def _sim_conflict(q: Parsed, t: Parsed) -> bool:
    if q.sim == "unknown" or t.sim == "unknown":
        return False
    if q.sim == t.sim:
        return False
    qi = _phone_iphone(q.text)
    ti = _phone_iphone(t.text)
    if (
        qi
        and ti
        and qi == ti
        and (qi == ("iphone", "14", ("plus",)) or qi == ("iphone", "16", ("e",)))
    ):
        return False
    if q.sim == "esim_only" and t.sim == "mixed":
        return True
    if q.sim in {"mixed", "physical_dual"}:
        return t.sim not in {"mixed", "physical_dual"} or q.sim != t.sim
    return False


_CONFLICT_CHECKS: tuple[Callable[[Parsed, Parsed], bool], ...] = (
    _semantic_conflict,
    _sim_conflict,
    _phone_conflict,
    _series_conflict,
    _ddr_conflict,
    _resolution_conflict,
    _ratio_conflict,
    _paper_conflict,
    _model_suffix_conflict,
    _slash_model_conflict,
    _tire_conflict,
    _tire_index_conflict,
    _oil_conflict,
    _diopter_conflict,
    _dimension_conflict,
    _measure_conflict,
    _context_dimension_conflict,
    _drill_bit_conflict,
    _size_conflict,
    _thread_conflict,
    _bike_tire_conflict,
    _diameter_conflict,
    _wiper_conflict,
    _subscription_conflict,
    _ram_kit_conflict,
    _explicit_weight_conflict,
    _current_conflict,
    _pack_count_conflict,
    _size_token_conflict,
    _explicit_tv_diagonal_conflict,
    _furniture_size_conflict,
    _category_requirement_conflict,
    _filter_cartridge_conflict,
    _count_conflict,
    _brand_conflict,
    _same_brand_model_conflict,
    _generic_code_conflict,
    _known_brand_code_conflict,
    _shared_context_code_conflict,
)


Diagnostics = dict[str, dict[str, float | int]]


def _evaluate(q: Parsed, t: Parsed, diagnostics: Diagnostics | None = None) -> str | None:
    """Preserve rule precedence. The pack exception precedes all conflict rules."""

    def run(check: Callable[[Parsed, Parsed], bool]) -> bool:
        if diagnostics is None:
            return check(q, t)
        started = time.perf_counter()
        matched = check(q, t)
        elapsed = time.perf_counter() - started
        stats = diagnostics.setdefault(check.__name__, {"calls": 0, "hits": 0, "seconds": 0.0})
        stats["calls"] += 1
        stats["hits"] += int(matched)
        stats["seconds"] += elapsed
        return matched

    if run(_same_pack_weight_product):
        return None
    for check in _CONFLICT_CHECKS:
        if run(check):
            return check.__name__.removeprefix("_").removesuffix("_conflict")
    return None


class ProductConflictDetector:
    """Detect conflicts between a shopping query and product titles using catalog rules."""

    @staticmethod
    def remove_wear_sizes_from_query(query: str) -> str:
        return remove_wear_sizes_from_query(query)

    @staticmethod
    def first_conflict_rule(query: str, title: str) -> str | None:
        """Return the first triggered rule name, or None."""
        if not query or not title:
            return None
        token = _EVALUATION_CACHE.set({})
        try:
            return _evaluate(_parse_query_cached(str(query)), _parse_title_cached(str(title)))
        finally:
            _EVALUATION_CACHE.reset(token)

    @classmethod
    def conflict_flag(cls, query: str, title: str) -> int:
        """Return 1 for a detected conflict or 0 for insufficient or consistent evidence."""
        return int(cls.first_conflict_rule(query, title) is not None)

    @staticmethod
    def _check_parsed(q: Parsed, t: Parsed) -> int:
        return int(_evaluate(q, t) is not None)

    @classmethod
    def _batch(
        cls, query: str, titles: Sequence[str], diagnostics: Diagnostics | None
    ) -> list[int]:
        if not query:
            return [0] * len(titles)
        token = _EVALUATION_CACHE.set({})
        try:
            q = _parse_query_cached(str(query))
            by_title: dict[str, int] = {"": 0}
            results = []
            for item in titles:
                title = str(item) if item else ""
                if title not in by_title:
                    parsed = _parse_title_cached(title)
                    by_title[title] = (
                        cls._check_parsed(q, parsed)
                        if diagnostics is None
                        else int(_evaluate(q, parsed, diagnostics) is not None)
                    )
                results.append(by_title[title])
            return results
        finally:
            _EVALUATION_CACHE.reset(token)

    @classmethod
    def conflict_flags(cls, query: str, titles: Sequence[str]) -> list[int]:
        """Return one 0/1 flag per title in input order, evaluating duplicates once."""
        return cls._batch(query, titles, None)

    @classmethod
    def conflict_flags_with_diagnostics(
        cls, query: str, titles: Sequence[str]
    ) -> tuple[list[int], Diagnostics]:
        """Return binary decisions and short-circuit rule statistics."""
        diagnostics: Diagnostics = {}
        return cls._batch(query, titles, diagnostics), diagnostics

    @classmethod
    def parse_cache_info(cls) -> _CacheInfo:
        """Backward-compatible alias for title cache information."""
        return _parse_title_cache_entry.cache_info()

    @classmethod
    def query_parse_cache_info(cls) -> _CacheInfo:
        return _parse_query_cache_entry.cache_info()

    @classmethod
    def title_parse_cache_info(cls) -> _CacheInfo:
        return _parse_title_cache_entry.cache_info()

    @classmethod
    def parse_cache_stats(cls) -> dict[str, dict[str, int | None]]:
        query_info = cls.query_parse_cache_info()
        title_info = cls.title_parse_cache_info()
        return {
            "query": query_info._asdict(),
            "title": title_info._asdict(),
        }

    @classmethod
    def parse_cache_config(cls) -> dict[str, int]:
        return {
            "max_size": _TITLE_PARSE_CACHE_SIZE,
            "query_max_size": _QUERY_PARSE_CACHE_SIZE,
            "title_max_size": _TITLE_PARSE_CACHE_SIZE,
            "max_text_length": _PARSE_CACHE_MAX_TEXT_LENGTH,
        }

    @classmethod
    def clear_parse_cache(cls) -> None:
        _parse_query_cache_entry.cache_clear()
        _parse_title_cache_entry.cache_clear()
