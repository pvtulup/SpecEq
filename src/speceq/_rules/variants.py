import re

from .parsing import Parsed, _code_norm, _is_tv_box, _memoized_for_evaluation
from .series import _DDR_GENERATION_RX, _RATIO_RX


def _ddr_generations_uncached(text: str) -> set[str]:
    return {a or b or c or d for a, b, c, d in _DDR_GENERATION_RX.findall(text)}


def _ddr_generations(text: str) -> set[str]:
    return _memoized_for_evaluation("ddr_generations", text, _ddr_generations_uncached)


def _ddr_conflict(q: Parsed, t: Parsed) -> bool:
    q_gen = _ddr_generations(q.text)
    if not q_gen:
        return False
    t_gen = _ddr_generations(t.text)
    return bool(t_gen and q_gen.isdisjoint(t_gen))


_PIXELS = re.compile(r"\b([1-9]\d{3})\s*[xх×]\s*([1-9]\d{2,3})(?:px)?\b(?!\s*(?:mm|cm|мм|см)\b)")


def _resolution_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(w in q.text + " " + t.text for w in ("телевизор", "монитор", "monitor", "tv")):
        return False
    pixels = set(_PIXELS.findall(q.text))
    if pixels:
        offered = _PIXELS.findall(t.text)
        if offered and pixels.isdisjoint(offered):
            return True
    q_res = set(re.findall(r"(?<!\d)([248])\s*k(?![a-zа-я])", q.text, re.I))
    if not q_res:
        return False
    t_res = set(re.findall(r"(?<!\d)([248])\s*k(?![a-zа-я])", t.text, re.I))
    return bool(t_res and q_res.isdisjoint(t_res))


def _tire_index_conflict(q: Parsed, t: Parsed) -> bool:
    if not q.tires or not t.tires:
        return False
    qi = set(re.findall(r"(?<!\d)(\d{2,3})([a-z])\b", q.text, re.I))
    ti = set(re.findall(r"(?<!\d)(\d{2,3})([a-z])\b", t.text, re.I))
    if qi and ti and qi.isdisjoint(ti):
        return True
    return False


def _ratio_values_uncached(text: str) -> set[tuple[str, str]]:
    return set(_RATIO_RX.findall(text))


def _ratio_values(text: str) -> set[tuple[str, str]]:
    return _memoized_for_evaluation("ratio_values", text, _ratio_values_uncached)


def _ratio_conflict(q: Parsed, t: Parsed) -> bool:
    q_ratios = _ratio_values(q.text)
    if not q_ratios:
        return False
    t_ratios = _ratio_values(t.text)
    return bool(t_ratios and q_ratios.isdisjoint(t_ratios))


_PAPER_LAYER_NUMBER_RX = re.compile(
    r"(?<![\w.,])(\d{1,2})\s*(?:-?\s*[хx]\s*-?\s*|-\s*)?сло(?:йн\w*|й|я|ев)\b"
)


_PAPER_LAYER_WORD_RX = re.compile(
    r"\b(одно|двух|дву|трех|четырех|пяти|шести|семи|восьми)\s*-?\s*слойн\w*\b"
)


_PAPER_LAYER_WORDS = {
    "одно": 1,
    "двух": 2,
    "дву": 2,
    "трех": 3,
    "четырех": 4,
    "пяти": 5,
    "шести": 6,
    "семи": 7,
    "восьми": 8,
}


def _paper_layers_uncached(text: str) -> set[int]:
    layers = {int(value) for value in _PAPER_LAYER_NUMBER_RX.findall(text)}
    layers.update(_PAPER_LAYER_WORDS[word] for word in _PAPER_LAYER_WORD_RX.findall(text))
    return layers


def _paper_layers(text: str) -> set[int]:
    return _memoized_for_evaluation("paper_layers", text, _paper_layers_uncached)


def _paper_formats(text: str) -> set[str]:
    return {
        m.group(1)
        for m in re.finditer(r"(?<![a-zа-я0-9])[aа]\s*([0-6])(?![a-zа-я0-9])", text, re.I)
    }


_SHEETS = re.compile(
    r"(?<!\d)(?:(\d{1,4})\s*(?:пач(?:ка|ки|ек)|упаков(?:ка|ки|ок))\s+по\s+)?"
    r"(\d{2,4})\s*(?:лист(?:ов|а)?\b|л\b(?!\s*/))",
    re.I,
)


def _paper_sheets(text: str) -> set[int]:
    return {int(n or 1) * int(sheets) for n, sheets in _SHEETS.findall(text)}


def _paper_conflict(q: Parsed, t: Parsed) -> bool:
    if "туалетн" in q.text and "бумаг" in q.text:
        q_layers = _paper_layers(q.text)
        if q_layers and q_layers.isdisjoint(_paper_layers(t.text)):
            return True
    if not any(w in (q.text + " " + t.text) for w in ("бумага", "лист", "принтер", "cartblank")):
        return False

    q_formats = _paper_formats(q.text)
    t_formats = _paper_formats(t.text)
    if q_formats and t_formats and q_formats.isdisjoint(t_formats):
        return True
    q_sheets = _paper_sheets(q.text)
    t_sheets = _paper_sheets(t.text)
    return bool(q_sheets and t_sheets and q_sheets.isdisjoint(t_sheets))


def _suffix_models(text: str) -> set[tuple[str, str]]:
    vals = set()
    for m in re.finditer(r"\b([a-zа-я]*\d{2,5}[a-zа-я]*)\s+(se)\b", text, re.I):
        vals.add((_code_norm(m.group(1)), m.group(2).lower()))
    return vals


def _model_suffix_conflict(q: Parsed, t: Parsed) -> bool:

    q_models = _suffix_models(q.text)
    if not q_models:
        return False
    t_models = _suffix_models(t.text)
    for code, suffix in q_models:
        if (code, suffix) in t_models:
            continue
        if any(qc.endswith(code + suffix) for qc in q.codes | t.codes):
            continue
        if code + suffix in t.compact:
            continue
        if code in t.codes or code in t.compact:
            return True
    return False


def _slash_model_conflict(q: Parsed, t: Parsed) -> bool:
    if _is_tv_box(q.text) and _is_tv_box(t.text):
        return False
    shared = {tok for tok in (q.token_set & t.token_set) if len(tok) >= 4 and not tok.isdigit()}
    if not shared:
        return False
    q_vals = set(re.findall(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)", q.text))
    t_vals = set(re.findall(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)", t.text))
    return bool(q_vals and t_vals and q_vals.isdisjoint(t_vals))
