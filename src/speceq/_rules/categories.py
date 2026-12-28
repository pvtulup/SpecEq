import re

from .parsing import Parsed, _is_tv_box, _memoized_for_evaluation, _norm_text, _to_float
from .values import _values_close, _weight_compatible


def _count_conflict(q: Parsed, t: Parsed) -> bool:
    def counts(text: str, units: str) -> list[int]:
        return _memoized_for_evaluation(
            f"count_values:{units}",
            text,
            lambda value: [
                int(x)
                for x in re.findall(
                    rf"(?<!\d)(\d{{1,3}})\s*(?:{units})(?![а-яa-z])",
                    value,
                    re.I,
                )
            ],
        )

    q_in_one = [
        int(x)
        for x in re.findall(r"(?<!\d)(\d{1,2})\s*[-]?\s*(?:в|in)\s*[-]?\s*1(?!\d)", q.text, re.I)
    ]
    if q_in_one:
        t_in_one = [
            int(x)
            for x in re.findall(
                r"(?<!\d)(\d{1,2})\s*[-]?\s*(?:в|in)\s*[-]?\s*1(?!\d)", t.text, re.I
            )
        ]
        if t_in_one and set(q_in_one).isdisjoint(t_in_one):
            return True
    q_days = counts(q.text, r"(?:день|дня|дней|days?)")
    if q_days:
        t_days = counts(t.text, r"(?:день|дня|дней|days?)")
        if t_days and set(q_days).isdisjoint(t_days):
            return True
    if "smartbar" in q.text or "батончик" in q.text:
        qv, tv = counts(q.text, r"шт|штук"), counts(t.text, r"шт|штук")
        if qv and tv and set(qv).isdisjoint(tv):
            return True
    if "туалетн" in q.text and "бумаг" in q.text:
        roll_units = r"рулон(?:ов|а|ы)?|шт|штук(?:а|и)?"
        qv, tv = counts(q.text, roll_units), counts(t.text, roll_units)
        if qv and tv and set(qv).isdisjoint(tv):
            return True
    if "лезви" in q.text and "лезви" in t.text:

        def blade_counts(text: str) -> list[int]:
            vals = []
            for m in re.finditer(r"(?<!\d)(\d{1,2})\b(.{0,48}?лезви)", text, re.I):
                if "шт" not in m.group(2):
                    vals.append(int(m.group(1)))
            return vals

        qv = blade_counts(q.text)
        tv = blade_counts(t.text)
        if qv and tv and set(qv).isdisjoint(tv):
            return True
    if "ветмедин" in q.text:
        qv = counts(q.text, r"шт|штук|табл\w*|капсул\w*")
        tv = counts(t.text, r"шт|штук|табл\w*|капсул\w*")
        if qv and tv and set(qv).isdisjoint(tv):
            return True
    if "роликовый дезодорант" in q.text and re.search(r"\b\d+\s*x\s*\d+\s*мл", q.text):
        if not re.search(r"\b\d+\s*x\s*\d+\s*мл", t.text) and "набор" not in t.text:
            return True
    if re.search(r"\b\d+\s*[x*]\s*\d+\s*(?:мл|ml)?\b", q.text) and re.search(
        r"дезодорант|\bакс\b|\baxe\b", q.text
    ):
        if set(re.findall(r"\b\d+\s*[x*]\s*\d+\b", q.text)) & set(
            re.findall(r"\b\d+\s*[x*]\s*\d+\b", t.text)
        ):
            return False
        m = re.search(r"\b(\d+)\s*[x*]\s*(\d+)\b", q.text)
        if m:
            q_count = int(m.group(1))
            t_count = counts(t.text, r"шт|штук")
            if not t_count or q_count not in t_count:
                return True
    if (
        q.measures.get("weight")
        and counts(t.text, r"шт|штук")
        and any(w in q.text for w in ("чипс", "нори"))
    ):
        return True
    if (
        counts(q.text, r"шт|штук")
        and t.measures.get("weight")
        and any(w in q.text for w in ("чай", "пакет"))
        and not counts(t.text, r"пак\w*|шт|штук")
    ):
        return True
    folded = q.text.casefold()
    for stem in (
        "предм",
        "перс",
        "капсул",
        "лезви",
        "рулон",
        "табл",
        "ящик",
    ):
        if stem not in folded:
            continue
        unit = stem + r"\w*"
        qv = counts(q.text, unit)
        if unit == r"капсул\w*":
            qv = [
                int(match.group(1))
                for match in re.finditer(
                    r"(?<!\d)(\d{1,3})\s*(?:капсул\w*)(?![а-яa-z])", q.text, re.I
                )
                if not re.search(r"\b(?:омега|omega)\s*$", q.text[: match.start()])
            ]
        if qv:
            tv = counts(t.text, unit)
            if tv and set(qv).isdisjoint(tv):
                return True
    return False


def _context_dimension_conflict(q: Parsed, t: Parsed) -> bool:
    size_words = ("коврик", "ковер", "простын", "зеркало", "кофр", "телескоп")
    if not any(w in q.text for w in size_words):
        return False

    def length_vals(p: Parsed) -> list[float]:
        vals = [m.value for m in p.measures.get("length", [])]
        for dim in p.dimensions:
            vals.extend(v * 10.0 for v in dim)
        return vals

    q_vals = length_vals(q)
    t_vals = length_vals(t)
    if not q_vals or not t_vals:
        return False
    if (
        "кофр" in q.text
        and len(q.measures.get("length", [])) >= 3
        and len(t.measures.get("length", [])) >= 3
    ):
        q_vals = [m.value for m in q.measures["length"]]
        t_vals = [m.value for m in t.measures["length"]]
        if len(q_vals) >= 3 and len(t_vals) >= 3:
            qq = sorted(q_vals)[:3]
            tt = sorted(t_vals)[:3]
            return not all(_values_close("length", a, b) for a, b in zip(qq, tt, strict=False))
    q_need = [v for v in q_vals if 40 <= v <= 5000]
    t_have = [v for v in t_vals if 40 <= v <= 5000]
    if len(q_need) < 2 or len(t_have) < 2:
        return False
    if "телескоп" in q.text:
        return any(not any(_values_close("length", qv, tv) for tv in t_have) for qv in q_need)
    return any(not any(_values_close("length", qv, tv) for tv in t_have) for qv in q_need)


def _drill_bit_conflict(q: Parsed, t: Parsed) -> bool:
    if "сверло" not in q.text or "сверло" not in t.text:
        return False
    q_vals = [
        _to_float(x) for x in re.findall(r"(?<![\d.,])(\d{1,2}(?:[.,]\d)?)(?![\d.,])", q.text)
    ]
    if not q_vals:
        return False
    t_vals = [
        _to_float(x)
        for x in re.findall(r"(?<![\d.,])(\d{1,2}(?:[.,]\d)?)(?=\s*(?:мм|mm|[,/]|$))", t.text)
    ]
    if not t_vals:
        return False
    diameter_vals = [v for v in t_vals if 1 <= v <= 40]
    return bool(diameter_vals and all(abs(qv - tv) > 0.05 for qv in q_vals for tv in diameter_vals))


_WEAR_CONTEXT_STEMS = (
    "одеж",
    "обув",
    "рубаш",
    "сороч",
    "футбол",
    "майк",
    "худи",
    "толстов",
    "свитер",
    "джемпер",
    "кофт",
    "куртк",
    "пальто",
    "пухов",
    "жилет",
    "костюм",
    "брюк",
    "штан",
    "джинс",
    "шорт",
    "юбк",
    "плать",
    "пижам",
    "бель",
    "нос",
    "колгот",
    "леггинс",
    "комбинезон",
    "купальник",
    "перчат",
    "кроссов",
    "кед",
    "ботин",
    "сапог",
    "туфл",
    "сандал",
    "босонож",
    "тапоч",
    "шлеп",
    "лофер",
    "бутс",
    "сороконож",
    "коньк",
    "ролик",
)


_WEAR_ALPHA_SIZE_RX = r"(?:xxxs|xxs|xs|s|m|l|xl|xxl|xxxl|4xl|5xl|6xl)"


_WEAR_NUMERIC_SIZE_RX = r"(?:1\d{2}|[1-9]\d)(?:[.,]5)?"


_WEAR_SIZE_VALUE_RX = rf"(?:{_WEAR_ALPHA_SIZE_RX}|{_WEAR_NUMERIC_SIZE_RX})"


_WEAR_SIZE_RANGE_RX = rf"{_WEAR_NUMERIC_SIZE_RX}\s*[-–—/]\s*{_WEAR_NUMERIC_SIZE_RX}"


_CHILD_WEAR_STEMS = ("детск", "ребен", "малыш", "мальчик", "девоч", "подрост")


def _has_wear_context(text: str) -> bool:
    return any(stem in text for stem in _WEAR_CONTEXT_STEMS)


def _plausible_bare_wear_size(value: float, text: str) -> bool:
    if 15 <= value <= 72:
        return True
    return 56 <= value <= 188 and any(stem in text for stem in _CHILD_WEAR_STEMS)


def _wear_sizes(text: str, allow_bare_terminal: bool) -> tuple[set[float], set[str]]:
    numeric: set[float] = set()
    alpha: set[str] = set()

    def add_value(value: str) -> None:
        normalized = value.lower().replace(",", ".")
        if re.fullmatch(_WEAR_ALPHA_SIZE_RX, normalized, re.I):
            alpha.add(normalized)
        else:
            numeric.add(float(normalized))

    explicit_patterns = (
        rf"(?:размер\w*|р\.?(?!\w))\s*[:№#-]?\s*({_WEAR_SIZE_VALUE_RX})",
        rf"({_WEAR_SIZE_VALUE_RX})\s*(?:размер\w*|р\.?(?!\w))",
    )
    for pattern in explicit_patterns:
        for match in re.finditer(pattern, text, re.I):
            add_value(match.group(1))

    range_pattern = (
        rf"(?<![\w.,])({_WEAR_NUMERIC_SIZE_RX})\s*[-–—/]\s*({_WEAR_NUMERIC_SIZE_RX})(?![\w.,])"
    )
    for match in re.finditer(range_pattern, text, re.I):
        start = float(match.group(1).replace(",", "."))
        end = float(match.group(2).replace(",", "."))
        nearby = text[max(0, match.start() - 12) : match.end() + 12]
        explicitly_marked = bool(re.search(r"размер|(?:^|\s)р\.?(?!\w)", nearby, re.I))
        if not explicitly_marked and not (
            _plausible_bare_wear_size(start, text) and _plausible_bare_wear_size(end, text)
        ):
            continue
        if start <= end and end - start <= 100:
            step = 0.5 if not start.is_integer() or not end.is_integer() else 1.0
            value = start
            while value <= end + 1e-9:
                numeric.add(value)
                value += step

    if allow_bare_terminal:
        terminal = re.search(rf"(?<![\w.,])({_WEAR_NUMERIC_SIZE_RX})\s*$", text, re.I)
        if terminal:
            value = float(terminal.group(1).replace(",", "."))
            if _plausible_bare_wear_size(value, text):
                add_value(terminal.group(1))

    return numeric, alpha


def remove_wear_sizes_from_query(query: str) -> str:
    """Remove apparel/footwear sizes for semantic scoring only."""
    text = str(query)
    if not _has_wear_context(_norm_text(text)):
        return text

    marker_before = (
        rf"(?:размер\w*|р\.?(?!\w))\s*[:№#-]?\s*(?:{_WEAR_SIZE_RANGE_RX}|{_WEAR_SIZE_VALUE_RX})"
    )
    marker_after = rf"(?:{_WEAR_SIZE_RANGE_RX}|{_WEAR_SIZE_VALUE_RX})\s*(?:размер\w*|р\.?(?!\w))"
    result = re.sub(marker_before, " ", text, flags=re.I)
    result = re.sub(marker_after, " ", result, flags=re.I)
    terminal_range = re.search(
        rf"(?<![\w.,])({_WEAR_NUMERIC_SIZE_RX})\s*[-–—/]\s*({_WEAR_NUMERIC_SIZE_RX})\s*$",
        result,
        re.I,
    )
    if terminal_range:
        start = float(terminal_range.group(1).replace(",", "."))
        end = float(terminal_range.group(2).replace(",", "."))
        if _plausible_bare_wear_size(start, _norm_text(result)) and _plausible_bare_wear_size(
            end, _norm_text(result)
        ):
            result = result[: terminal_range.start()]
    terminal_value = re.search(rf"(?<![\w.,])({_WEAR_NUMERIC_SIZE_RX})\s*$", result, re.I)
    if terminal_value:
        value = float(terminal_value.group(1).replace(",", "."))
        if _plausible_bare_wear_size(value, _norm_text(result)):
            result = result[: terminal_value.start()]
    result = re.sub(r"\(\s*\)", " ", result)
    result = re.sub(r"\s+", " ", result).strip(" ,;:-")
    return result


def _size_conflict(q: Parsed, t: Parsed) -> bool:
    if not _has_wear_context(q.text):
        return False
    q_numeric, q_alpha = _wear_sizes(q.text, allow_bare_terminal=True)
    t_numeric, t_alpha = _wear_sizes(t.text, allow_bare_terminal=_has_wear_context(t.text))
    if q_numeric and t_numeric and q_numeric.isdisjoint(t_numeric):
        return True
    if q_alpha and t_alpha and q_alpha.isdisjoint(t_alpha):
        return True
    return False


def _thread_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(w in q.text for w in ("кран", "bugatti", "муфтов")):
        return False
    q_threads = set(re.findall(r"(?<!\d)(\d/\d|\d)\s*(?:\"|дюйм)?", q.text))
    t_threads = set(re.findall(r"(?<!\d)(\d/\d|\d)\s*(?:\"|дюйм)", t.text))
    return bool(q_threads and t_threads and q_threads.isdisjoint(t_threads))


def _bike_tire_conflict(q: Parsed, t: Parsed) -> bool:
    if "покрыш" not in q.text or "велосипед" not in q.text:
        return False
    qm = re.search(r"(?<!\d)(\d{2})x(\d(?:[.,]\d{1,2})?)(?!\d)", q.text)
    tm = re.search(r"(?<!\d)(\d{2})\s*\"?\s*-\s*(\d(?:[.,]\d{1,2})?)(?!\d)", t.text)
    if not qm or not tm:
        return False
    return qm.group(1) != tm.group(1) or abs(_to_float(qm.group(2)) - _to_float(tm.group(2))) > 0.03


def _diameter_conflict(q: Parsed, t: Parsed) -> bool:
    if "диаметр" not in q.text or "диаметр" not in t.text:
        return False
    qv = [m.value for m in q.measures.get("length", []) if m.context == ""]
    tv = [m.value for m in t.measures.get("length", []) if m.context == ""]
    return bool(qv and tv and all(abs(a - b) > 0.05 for a in qv for b in tv))


def _wiper_conflict(q: Parsed, t: Parsed) -> bool:
    if "aerotwin" not in q.text and "дворник" not in q.text and "стеклоочист" not in t.text:
        return False
    qv = sorted({m.value for m in q.measures.get("length", []) if 250 <= m.value <= 900})
    tv = sorted({m.value for m in t.measures.get("length", []) if 250 <= m.value <= 900})
    if len(qv) >= 2 and len(tv) >= 2:
        return any(not any(_values_close("length", a, b) for b in tv) for a in qv)
    return False


def _macbook_chip_conflict(q: Parsed, t: Parsed) -> bool:
    def apple_laptop_context(text: str) -> bool:
        return "macbook" in text or (
            "apple" in text and any(w in text for w in ("ноутбук", "laptop", "macos"))
        )

    if "macbook" not in q.text or not apple_laptop_context(t.text):
        return False

    def chips(text: str) -> list[tuple[str, str]]:
        return [
            (m.group(1), m.group(2) or "")
            for m in re.finditer(r"\bm([1-5])\s*(pro|max|ultra)?\b", text, re.I)
        ]

    q_chips = chips(q.text)
    t_chips = chips(t.text)
    if not q_chips or not t_chips:
        return False

    q_gens = {gen for gen, _ in q_chips}
    t_gens = {gen for gen, _ in t_chips}
    if q_gens and t_gens and q_gens.isdisjoint(t_gens):
        return True

    for gen in q_gens & t_gens:
        q_suffixes = {suffix for chip_gen, suffix in q_chips if chip_gen == gen}
        t_suffixes = {suffix for chip_gen, suffix in t_chips if chip_gen == gen}
        q_explicit = {suffix for suffix in q_suffixes if suffix}
        t_explicit = {suffix for suffix in t_suffixes if suffix}
        if not q_explicit:
            continue
        if q_explicit & t_explicit:
            continue
        if t_explicit and q_explicit.isdisjoint(t_explicit):
            return True
        if "" in t_suffixes:
            return True

    for label in ("cpu", "gpu"):
        qv = set(re.findall(rf"(\d{{1,2}})\s*c\s+{label}", q.text, re.I))
        tv = set(re.findall(rf"(\d{{1,2}})\s*c\s+{label}", t.text, re.I))
        if qv and tv and qv.isdisjoint(tv):
            return True
    return False


def _graphics_conflict(q: Parsed, t: Parsed) -> bool:
    q_gpu = set(re.findall(r"\brtx\s*(\d{4})", q.text, re.I))
    t_gpu = set(re.findall(r"\brtx\s*(\d{4})", t.text, re.I))
    t_gpu.update(re.findall(r"\bgt\s*(\d{4})", t.text, re.I))
    if q_gpu and t_gpu and q_gpu.isdisjoint(t_gpu):
        return True
    return False


def _extract_months(text: str) -> list[int]:
    vals = [
        int(x)
        for x in re.findall(
            r"(?<!\d)(\d{1,2})\s*(?:мес(?:яц(?:ев|а)?)?|month|months)\b", text, re.I
        )
    ]
    vals.extend(
        int(x) * 12
        for x in re.findall(r"(?<!\d)(\d{1,2})\s*(?:год|года|лет|year|years)\b", text, re.I)
    )
    if re.search(r"\bпол\s+года\b", text, re.I):
        vals.append(6)
    return vals


def _subscription_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(
        w in (q.text + " " + t.text) for w in ("подпис", "плюс", "сберпрайм", "premier", "окко")
    ):
        return False
    q_months = _extract_months(q.text)
    t_months = _extract_months(t.text)
    return bool(q_months and t_months and set(q_months).isdisjoint(t_months))


def _ram_kit_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(
        w in (q.text + " " + t.text)
        for w in ("оператив", "память", "ram", "ddr", "dimm", "kingston")
    ):
        return False

    def kits(text: str) -> list[tuple[int, int]]:
        vals = []
        for count, size in re.findall(r"(?<!\d)([2-8])\s*x\s*(\d{1,3})\s*(?:gb|гб)\b", text, re.I):
            vals.append((int(count), int(size)))
        return vals

    q_kits = kits(q.text)
    if not q_kits:
        return False
    t_kits = kits(t.text)
    t_single = [int(x) for x in re.findall(r"(?<!\d)(\d{1,3})\s*(?:gb|гб)\b", t.text, re.I)]
    for q_count, q_size in q_kits:
        if (q_count, q_size) in t_kits:
            return False
        if q_size in t_single and not t_kits:
            return True
    return False


def _explicit_weights_g_uncached(text: str) -> list[float]:
    vals = []
    for num, unit in re.findall(
        r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(кг|kg|килограмм(?:а|ов)?|г|гр|g)\b", text, re.I
    ):
        val = _to_float(num)
        vals.append(
            val * 1000.0
            if unit.lower() in ("кг", "kg", "килограмм", "килограмма", "килограммов")
            else val
        )
    return vals


def _explicit_weights_g(text: str) -> list[float]:
    return _memoized_for_evaluation("explicit_weights_g", text, _explicit_weights_g_uncached)


def _explicit_weight_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(
        w in q.text
        for w in ("киноа", "корм", "рис", "греч", "сахар", "мука", "чипс", "печенье", "воблер")
    ):
        return False
    q_vals = _explicit_weights_g(q.text)
    t_vals = _explicit_weights_g(t.text)
    if "воблер" in q.text:
        return bool(
            q_vals and t_vals and not any(abs(a - b) <= 0.2 for a in q_vals for b in t_vals)
        )
    return bool(q_vals and t_vals and not _weight_compatible(q, t, q_vals, t_vals))


def _current_values_uncached(text: str) -> list[float]:
    return [
        _to_float(x) for x in re.findall(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:a|а)\b", text, re.I)
    ]


def _current_values(text: str) -> list[float]:
    return _memoized_for_evaluation("current_values", text, _current_values_uncached)


def _current_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(w in (q.text + " " + t.text) for w in ("заряд", "аккумулятор", "volat", "ибп")):
        return False
    q_vals = _current_values(q.text)
    if not q_vals:
        return False
    t_vals = _current_values(t.text)
    return bool(t_vals and not any(_values_close("current", a, b) for a in q_vals for b in t_vals))


def _item_counts_uncached(text: str) -> list[int]:
    return [
        int(x)
        for x in re.findall(
            r"(?<!\d)(\d{1,3})\s*(?:шт|штук|штуки|уп|упак|порц\w*|линз\w*)\b", text, re.I
        )
    ]


def _item_counts(text: str) -> list[int]:
    return _memoized_for_evaluation("item_counts", text, _item_counts_uncached)


def _pack_count_conflict(q: Parsed, t: Parsed) -> bool:
    q_counts = _item_counts(q.text)
    q_mult = [
        int(x) for x in re.findall(r"(?<![a-zа-я])[xх]\s*(\d{1,3})\s*(?:шт|штук)?\b", q.text, re.I)
    ]
    if not q_counts and not q_mult:
        return False

    t_counts = _item_counts(t.text)
    if "салфет" in (q.text + " " + t.text) and q_counts:
        t_sheet_counts = {
            int(x) for x in re.findall(r"(?<!\d)(\d{1,3})\s*(?:лист(?:ов|а)?|л\b)", t.text, re.I)
        }
        t_plus_counts = {
            int(x) for x in re.findall(r"(?<!\d)(\d{1,3})\s*\+\s*\d{1,3}\s*шт", t.text, re.I)
        }
        if set(q_counts) & (t_sheet_counts | t_plus_counts):
            return False
    if q_counts and t_counts and set(q_counts).isdisjoint(t_counts):
        if any(
            w in (q.text + " " + t.text)
            for w in (
                "салфет",
                "полотен",
                "паста",
                "president",
                "таблет",
                "капсул",
                "ванил",
                "струч",
                "линз",
                "acuvue",
                "каша",
                "gipopo",
            )
        ):
            return max(t_counts) < max(q_counts)
        if any(w in (q.text + " " + t.text) for w in ("жеватель", "резинка", "dirol")):
            return True
        if any(
            w in (q.text + " " + t.text)
            for w in ("преобразователь", "конвертер", "dc-dc", "arduino")
        ) and not any(w in (q.text + " " + t.text) for w in ("аквафор", "картридж", "фильтр")):
            return True
    if q_counts and not t_counts and max(q_counts) > 1:
        if any(w in (q.text + " " + t.text) for w in ("жеватель", "резинка", "dirol")):
            return True
        if any(
            w in (q.text + " " + t.text)
            for w in ("преобразователь", "конвертер", "dc-dc", "arduino")
        ) and not any(w in (q.text + " " + t.text) for w in ("аквафор", "картридж", "фильтр")):
            return True
    if q_mult and not any(v in (t_counts or [1]) for v in q_mult):
        if any(w in q.text for w in ("паста", "president")):
            return True
    return False


def _same_pack_weight_product(q: Parsed, t: Parsed) -> bool:
    if not any(w in (q.text + " " + t.text) for w in ("чипс", "палоч", "bombbar")):
        return False
    q_counts = _item_counts(q.text)
    if not q_counts:
        return False
    q_weights = _explicit_weights_g(q.text)
    if not q_weights:
        return False
    t_counts = _item_counts(t.text)
    if not t_counts or set(q_counts).isdisjoint(t_counts):
        return False
    t_weights = _explicit_weights_g(t.text)
    return bool(
        t_weights and any(_values_close("weight", a, b) for a in q_weights for b in t_weights)
    )


def _size_token_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(
        w in (q.text + " " + t.text) for w in ("салфет", "полотен", "одеж", "перчат", "подгуз")
    ):
        return False
    order = {"xs": 1, "s": 2, "m": 3, "l": 4, "xl": 5, "xxl": 6, "xxxl": 7}
    q_sizes = {s.lower() for s in re.findall(r"\b(?:xs|s|m|l|xl|xxl|xxxl)\b", q.text, re.I)}
    t_sizes = {s.lower() for s in re.findall(r"\b(?:xs|s|m|l|xl|xxl|xxxl)\b", t.text, re.I)}
    return bool(
        q_sizes and t_sizes and {order[s] for s in q_sizes}.isdisjoint({order[s] for s in t_sizes})
    )


def _tv_values(text: str) -> list[int]:
    out = [int(x) for x in re.findall(r"(?<![\d.,])([2-9]\d)\s*(?:\"|дюйм)", text, re.I)]
    out.extend(
        int(x)
        for x in re.findall(
            r"(?:телевизор|tv|монитор).{0,24}?(?<![\d.,])([2-9]\d)(?!\d|[.,]\d|\s*(?:hz|гц|w|вт|watt|см|cm)\b)",
            text,
            re.I,
        )
    )
    return [v for v in out if 20 <= v <= 98]


def _explicit_tv_diagonal_conflict(q: Parsed, t: Parsed) -> bool:
    if _is_tv_box(q.text) or _is_tv_box(t.text):
        return False
    if not any(w in (q.text + " " + t.text) for w in ("телевизор", "tv", "монитор")):
        return False

    q_vals = _tv_values(q.text)
    t_vals = _tv_values(t.text)
    return bool(q_vals and t_vals and set(q_vals).isdisjoint(t_vals))


def _furniture_size_conflict(q: Parsed, t: Parsed) -> bool:
    if not any(w in (q.text + " " + t.text) for w in ("тумба", "шкаф", "стол", "полка")):
        return False
    q_lengths = [m.value for m in q.measures.get("length", []) if 100 <= m.value <= 4000]
    t_lengths = [m.value for m in t.measures.get("length", []) if 100 <= m.value <= 4000]
    for dim in t.dimensions:
        t_lengths.extend(v * 10.0 for v in dim)
    return bool(
        q_lengths
        and t_lengths
        and not any(_values_close("length", a, b) for a in q_lengths for b in t_lengths)
    )


def _category_requirement_conflict(q: Parsed, t: Parsed) -> bool:
    if re.search(r"\bрубанок\b", q.text) and "рубанок" not in t.text:
        return True
    if (
        "кольц" in q.text
        and not any(w in (q.text + " " + t.text) for w in ("попсокет", "ремешок"))
        and not ("кольц" in t.text or "ring" in t.text)
    ):
        return True
    if (
        re.search(r"\bкамера\b", q.text)
        and not any(w in q.text for w in ("смартфон", "phone"))
        and not any(w in t.text for w in ("камер", "camera", "webcam", "видеонаблюд"))
    ):
        return True
    return False


def _filter_cartridge_conflict(q: Parsed, t: Parsed) -> bool:
    if "аквафор" not in (q.text + " " + t.text):
        return False
    if any(w in q.text for w in ("кристалл", "crystal", "eco", "h pro")) and re.search(
        r"\b[вb]\s*15\b|\bb15\b", t.text, re.I
    ):
        return True
    return False


def _battery_range_compatible(q: Parsed, t: Parsed, kind: str) -> bool:
    if kind != "battery_ah":
        return False
    ranges = [
        (_to_float(a), _to_float(b))
        for a, b in re.findall(
            r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*(?:ah|ач)\b", q.text, re.I
        )
    ]
    if not ranges:
        return False
    vals = [m.value for m in t.measures.get(kind, [])]
    return any(lo <= val <= hi for lo, hi in ranges for val in vals)


_SEMANTIC_WEAR_WORDS = (
    "одеж",
    "обув",
    "жилет",
    "жилетка",
    "кроссов",
    "кеды",
    "толстов",
    "футбол",
    "шорт",
    "брюк",
    "джинс",
    "рубаш",
    "куртк",
    "пальто",
    "пухов",
    "ботин",
    "сапог",
    "носк",
    "трус",
    "майк",
    "свитер",
    "джемпер",
    "худи",
    "плать",
    "юбк",
    "костюм",
)
