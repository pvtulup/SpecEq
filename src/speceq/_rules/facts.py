"""Per-title evidence shared by the ordered native predicates."""

import re

from .._native import _backend
from .brands import _extract_brands_from_parsed, _modelish_code
from .categories import (
    _SEMANTIC_WEAR_WORDS,
    _explicit_weights_g,
    _has_wear_context,
    _item_counts,
    _tv_values,
    _wear_sizes,
)
from .codes import _BRAND_GROUPS, _KNOWN_CODE_BRANDS, _MEANINGFUL_TOKEN_STOP
from .measurements import _graphics_vram_values
from .parsing import Parsed, _near, _to_float, _tv_box_generation
from .phones import _IMPLICIT_MODEL_VARIANTS, _phone_galaxy, _phone_iphone, _simple_phone_sig
from .series import _series_sig
from .variants import _paper_formats, _paper_layers, _paper_sheets, _ratio_values, _suffix_models


class Tables:
    variants = _IMPLICIT_MODEL_VARIANTS
    groups = list(_BRAND_GROUPS)
    wear_words = list(_SEMANTIC_WEAR_WORDS)
    known = _KNOWN_CODE_BRANDS
    stop = _MEANINGFUL_TOKEN_STOP


_factory = getattr(_backend, "Facts", None)
available = _factory is not None


def _wheel(pattern: str, text: str) -> tuple[str, float] | None:
    match = re.search(pattern, text)
    return (match[1], _to_float(match[2])) if match else None


# Only derive features a query can use. Upgrade a cached title when a
# later query needs more evidence, including reverse product comparisons.
_SERIES, _WEAR, _SIMPLE_PHONE = 1, 2, 4
_PHONE_MARKER = re.compile("pixel|iqoo|one|realme|poco|redmi|honor|vivo|cmf|nothing")
_WEAR_MARKER = re.compile(r"размер|р(?!\w)|[-–—/]")
_ALL = _SERIES | _WEAR | _SIMPLE_PHONE


def required_features(q: Parsed) -> int:
    return (
        (_SERIES if _series_sig(q.text) else 0)
        | (_WEAR if _has_wear_context(q.text) else 0)
        | (_SIMPLE_PHONE if _simple_phone_sig(q.text) else 0)
    )


def facts(p: Parsed, needs: int = _ALL) -> object:
    cached = p.native_facts
    if cached is not None:
        if needs & ~cached[0] == 0:
            return cached[1]
        needs |= cached[0]
    s = p.text
    # Reject isolated surrogates before PyO3 wraps the error as a field TypeError.
    if not p.raw.isascii():
        p.raw.encode("utf8")
    extra_diag = []
    if "телевизор" in s:
        for m in p.measures.get("length", []):
            if 450 <= m.value <= 2200:
                pos = s.find(str(int(round(m.value / 10))))
                if _near(s, pos, pos + 1, ("телевизор",), 80):
                    extra_diag.append(m.value)
    drill: tuple[list[float], list[float]] = ([], [])
    if "сверло" in s:
        drill = (
            [_to_float(v) for v in re.findall(r"(?<![\d.,])(\d{1,2}(?:[.,]\d)?)(?![\d.,])", s)],
            [
                _to_float(v)
                for v in re.findall(r"(?<![\d.,])(\d{1,2}(?:[.,]\d)?)(?=\s*(?:мм|mm|[,/]|$))", s)
                if 1 <= _to_float(v) <= 40
            ],
        )
    wear = bool(needs & _WEAR) and _has_wear_context(s)
    sizes = (
        _wear_sizes(s, wear)
        if needs & _WEAR and (wear or _WEAR_MARKER.search(s))
        else (set(), set())
    )
    assert _factory is not None
    brands = _extract_brands_from_parsed(p)
    result = _factory(
        p,
        dict(
            phones=[
                _phone_iphone(s),
                _phone_galaxy(s),
                _simple_phone_sig(s) if needs & _SIMPLE_PHONE and _PHONE_MARKER.search(s) else None,
            ],
            series=_series_sig(s) if needs & _SERIES else [],
            brands=brands,
            models={c for c in p.codes if _modelish_code(c)} if brands else set(),
            tv_gen=_tv_box_generation(s),
            ratios=list(_ratio_values(s)) if ":" in s else [],
            layers=list(_paper_layers(s)) if "сло" in s else [],
            suffix=[a for a, _ in _suffix_models(s)] if "se" in s else [],
            vram=_graphics_vram_values(s) if "vram" in p.measures else [],
            wear=(list(sizes[0]), list(sizes[1])),
            weights=_explicit_weights_g(s) if any(w in s for w in ("г", "g", "кило")) else [],
            counts=_item_counts(s) if any(w in s for w in ("шт", "уп", "порц", "линз")) else [],
            tv=_tv_values(s)
            if any(w in s for w in ('"', "дюйм", "телевизор", "tv", "монитор"))
            else [],
            extra_diag=extra_diag,
            drill=drill,
            slash=re.findall(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)", s) if "/" in s else [],
            ranges=[
                (int(a), int(b))
                for a, b in re.findall(r"(?<!\d)(\d{2,3})\s*[-–]\s*(\d{2,3})(?!\d)", s)
            ]
            if "-" in s or "–" in s
            else [],
            bike=_wheel(r"(?<!\d)(\d{2})x(\d(?:[.,]\d{1,2})?)(?!\d)", s) if "x" in s else None,
            rim=_wheel(r'(?<!\d)(\d{2})\s*"?\s*-\s*(\d(?:[.,]\d{1,2})?)(?!\d)', s)
            if "-" in s
            else None,
            formats=list(_paper_formats(s)) if "а" in s or "a" in s else [],
            sheets=list(_paper_sheets(s)) if "л" in s else [],
        ),
    )
    p.native_facts = (needs, result)
    return result
