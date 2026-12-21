import time
from collections.abc import Callable

from .._native import Plan, _backend
from .brands import _brand_conflict, _same_brand_model_conflict
from .categories import (
    _WEAR_CONTEXT_STEMS,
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
)
from .codes import _generic_code_conflict, _known_brand_code_conflict, _shared_context_code_conflict
from .facts import Tables, available, facts
from .measurements import (
    _dimension_conflict,
    _diopter_conflict,
    _measure_conflict,
    _oil_conflict,
    _tire_conflict,
)
from .parsing import (
    _EVALUATION_CACHE,
    Features,
    Parsed,
    _parse_query_cached,
    _parse_title_cached,
)
from .phones import _phone_conflict, _phone_iphone
from .semantic import _semantic_conflict
from .series import _DDR_GENERATION_RX, _series_conflict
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


_NAMES = tuple(
    check.__name__.removeprefix("_").removesuffix("_conflict") for check in _CONFLICT_CHECKS
)
_engine_type = getattr(_backend, "RuleEngine", None)
engine = (
    _engine_type(
        list(_NAMES),
        _DDR_GENERATION_RX.pattern,
        list(_WEAR_CONTEXT_STEMS),
        *([Tables] if available else []),
    )
    if _engine_type
    else None
)
Prepared = tuple[str, str, Plan]


def _evaluate(
    q: Parsed, t: Parsed, diagnostics: Diagnostics | None = None, prepared: Prepared | None = None
) -> str | None:
    """Preserve the pack exception and the first conflict in declaration order."""
    if diagnostics is None:
        plan: Plan | None = None
        if engine is not None:
            # Masks and context-sensitive normalization can change either input.
            if (
                prepared is not None
                and prepared[0] == (q.raw if available else q.text)
                and prepared[1] == (t.raw if available else t.text)
            ):
                plan = prepared[2]
            else:
                try:
                    plan = (
                        engine.evaluate(facts(q), facts(t))
                        if available
                        else engine.plan(q.text, t.text)
                    )
                except (ValueError, OverflowError):
                    pass
        if plan is not None and available and plan.complete:
            return _NAMES[plan.hit] if plan.hit is not None else None
        if _same_pack_weight_product(q, t):
            return None
        if plan is not None and not available:
            hit = plan.resolve(_CONFLICT_CHECKS, q, t)
            return _NAMES[hit] if hit is not None else None
        for i, check in enumerate(_CONFLICT_CHECKS):
            if check(q, t):
                return _NAMES[i]
        return None

    # Instrument the reference rules so timing and call counts stay meaningful.
    def run(check: Callable[[Parsed, Parsed], bool]) -> bool:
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
    for i, check in enumerate(_CONFLICT_CHECKS):
        if run(check):
            return _NAMES[i]
    return None


def first_conflict_rule(
    query: str,
    title: str,
    diagnostics: Diagnostics | None = None,
    *,
    products: bool = False,
    query_features: Features | None = None,
    prepared: Prepared | None = None,
) -> str | None:
    """Return the first triggered rule name, or None."""
    if not query or not title:
        return None
    if (
        available
        and engine is not None
        and diagnostics is None
        and prepared is not None
        and prepared[0] == query
        and prepared[1] == title
        and prepared[2].complete
    ):
        hit = prepared[2].hit
        return _NAMES[hit] if hit is not None else None
    if products:
        # Both inputs are catalog titles. The caller shares one evaluation
        # cache across the forward and reverse checks.
        return _evaluate(_parse_title_cached(query), _parse_title_cached(title), diagnostics)
    # Keep only features of the current normalized query across batch rows.
    # Masking (e.g. tolerance) can change the query between candidates.
    q = _parse_query_cached(str(query))
    features = query_features.copy() if query_features else {}
    token = _EVALUATION_CACHE.set(features)
    try:
        result = _evaluate(q, _parse_title_cached(str(title)), diagnostics, prepared)
        if query_features is not None:
            query_features.clear()
            query_features.update({k: v for k, v in features.items() if k[1] == q.text})
        return result
    finally:
        _EVALUATION_CACHE.reset(token)
