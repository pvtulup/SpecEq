import re
from dataclasses import dataclass
from typing import cast

from .categories import _SEMANTIC_WEAR_WORDS, _graphics_conflict, _macbook_chip_conflict
from .parsing import _EVALUATION_CACHE, Parsed, _to_float
from .values import _values_close


@dataclass(frozen=True, slots=True)
class _SemanticQueryContext:
    child_requested: bool
    adult_requested: bool
    genders: frozenset[str]
    layout_required: bool
    dog_sizes: frozenset[str]
    battery_sizes: frozenset[str]
    furniture_sides: frozenset[str]


def _semantic_query_context_uncached(q: Parsed) -> _SemanticQueryContext:
    genders = set()
    if re.search(r"\bмуж\w*\b|\bмальчик\w*\b", q.text):
        genders.add("male")
    if re.search(r"\bжен\w*\b|\bдевоч\w*\b", q.text) or "lady collection" in q.text:
        genders.add("female")
    if re.search(r"\bдетск\w*\b", q.text) or "для детей" in q.text or "kids" in q.text:
        genders.add("child")

    dog_sizes = set()
    if "мелких пород" in q.text:
        dog_sizes.add("small")
    if "средних пород" in q.text:
        dog_sizes.add("medium")
    if "крупных пород" in q.text:
        dog_sizes.add("large")

    battery_sizes = {
        value.replace("а", "a").lower()
        for value in re.findall(r"(?<![a-zа-я])(?:a{2,3}|а{2,3})(?![a-zа-я])", q.text, re.I)
    }

    furniture_sides = set()
    if re.search(r"\bлев\w*\b", q.text):
        furniture_sides.add("left")
    if re.search(r"\bправ\w*\b", q.text):
        furniture_sides.add("right")

    return _SemanticQueryContext(
        child_requested=bool(re.search(r"\bдетск\w*\b|\b(?:девоч|мальчик)\w*\b", q.text)),
        adult_requested=bool(re.search(r"\bвзросл\w*\b", q.text) or "для взрослых" in q.text),
        genders=frozenset(genders),
        layout_required=not (
            q.measures.get("ram") or q.measures.get("storage") or q.measures.get("diagonal")
        ),
        dog_sizes=frozenset(dog_sizes),
        battery_sizes=frozenset(battery_sizes),
        furniture_sides=frozenset(furniture_sides),
    )


def _semantic_query_context(q: Parsed) -> _SemanticQueryContext:
    cache = _EVALUATION_CACHE.get()
    if cache is None:
        return _semantic_query_context_uncached(q)

    key = ("semantic_query_context", q.text)
    if key not in cache:
        cache[key] = _semantic_query_context_uncached(q)
    return cast(_SemanticQueryContext, cache[key])


def _semantic_conflict(q: Parsed, t: Parsed) -> bool:
    context = _semantic_query_context(q)
    combined_text = q.text + " " + t.text
    if (
        re.search(r"\b(?:playstation|play\s*station|ps)\s*5\b", q.text)
        and "portal" not in q.text
        and "portal" in t.text
    ):
        return True
    if context.child_requested:
        child_signals = (
            re.search(r"\bдетск\w*\b", t.text)
            or re.search(r"\bдет\b\.?", t.text)
            or re.search(r"\bдетей\b", t.text)
            or "для детей" in t.text
            or "для малышей" in t.text
            or re.search(r"\bмалыш\w*\b", t.text)
            or re.search(r"\bтр[её]хколесн\w*\b", t.text)
            or "kids" in t.text
            or "0+" in t.text
            or re.search(r"\bс\s+\d+\s+мес", t.text)
            or re.search(r"\bс\s+\d+\s+месяц", t.text)
            or re.search(r"\bкашк\w*\b", t.text)
            or re.search(r"\bобруч\w*\b|\bдошкольн\w*\b", t.text)
            or re.search(r"\b(?:bamb[yi]|boy|girl)\b", t.text)
            or re.search(r"\bдевоч\w*\b", t.text)
            or re.search(r"\bмальчик\w*\b", t.text)
            or any(
                brand in t.text
                for brand in ("мамако", "фрутоняня", "gipopo", "малютка", "joonies", "caring star")
            )
        )
        if not child_signals:
            return True
    if context.adult_requested and (
        re.search(r"\bдетск\w*\b", t.text)
        or "для детей" in t.text
        or "kids" in t.text
        or re.search(r"\bподростков\w*\b|для подростков", t.text)
    ):
        return True
    if context.genders and any(w in combined_text for w in _SEMANTIC_WEAR_WORDS):
        t_gender = set()
        if re.search(r"\bмуж\w*\b|\bмальчик\w*\b", t.text):
            t_gender.add("male")
        if re.search(r"\bжен\w*\b|\bдевоч\w*\b", t.text) or "lady collection" in t.text:
            t_gender.add("female")
        if re.search(r"\bдетск\w*\b", t.text) or "для детей" in t.text or "kids" in t.text:
            t_gender.add("child")
        if t_gender and context.genders.isdisjoint(t_gender):
            return True
    if ("sber" in q.token_set or "сбер" in q.token_set) and not (
        "sber" in t.token_set or "сбер" in t.token_set
    ):
        return True
    if "автомобильный" in q.text and (
        "робот-пылесос" in t.text or "робот пылесос" in t.text or "напольный" in t.text
    ):
        return True
    if "настольный" in q.text and "напольный" in t.text:
        return True
    if "напольный" in q.text and "настольный" in t.text:
        return True
    if re.search(r"\bчопп?ер\w*\b", q.text) and not re.search(
        r"\b(?:чопп?ер\w*|измельчител\w*)\b", t.text
    ):
        return True
    if "ryzen" in q.text and "ryzen" in t.text:
        q_ryzen_tier = re.search(r"\bryzen\s+([3579])\b", q.text)
        t_ryzen_tier = re.search(r"\bryzen\s+([3579])\b", t.text)
        if q_ryzen_tier and t_ryzen_tier and q_ryzen_tier.group(1) != t_ryzen_tier.group(1):
            return True
    if any(w in combined_text for w in ("амортизатор", "стойка")):
        q_front = re.search(r"\bпередн\w*\b", q.text)
        q_rear = re.search(r"\bзадн\w*\b", q.text)
        t_front = re.search(r"\bпередн\w*\b", t.text)
        t_rear = re.search(r"\bзадн\w*\b", t.text)
        if (q_front and t_rear) or (q_rear and t_front):
            return True

    def layout_languages(text: str) -> set[str]:
        languages = set()
        if re.search(r"\bрусск\w*\s+(?:раскладк\w*|гравировк\w*)", text):
            languages.add("ru")
        if re.search(r"\bанглийск\w*\s+(?:раскладк\w*|гравировк\w*)", text):
            languages.add("en")
        return languages

    q_layout_languages = layout_languages(q.text)
    t_layout_languages = layout_languages(t.text)
    query_requires_engraving = bool(re.search(r"\b(?:русск|английск)\w*\s+гравировк\w*", q.text))
    if (
        q_layout_languages
        and t_layout_languages
        and q_layout_languages.isdisjoint(t_layout_languages)
        and (query_requires_engraving or context.layout_required)
    ):
        return True
    if context.dog_sizes and "для собак" in combined_text:
        t_dog_size = set()
        if "мелких пород" in t.text:
            t_dog_size.add("small")
        if "средних пород" in t.text:
            t_dog_size.add("medium")
        if "крупных пород" in t.text:
            t_dog_size.add("large")
        if t_dog_size and context.dog_sizes.isdisjoint(t_dog_size):
            return True
    if context.battery_sizes and "батар" in combined_text:
        t_battery_size = set(
            re.findall(r"(?<![a-zа-я])(?:a{2,3}|а{2,3})(?![a-zа-я])", t.text, re.I)
        )
        t_battery_size = {s.replace("а", "a").lower() for s in t_battery_size}
        if t_battery_size and context.battery_sizes.isdisjoint(t_battery_size):
            return True
    if "grand court" in q.text and "grand court" in t.text:
        q_grand = re.search(r"\bgrand\s+court\s+(\d+(?:[.,]\d+)?)\b", q.text)
        t_grand = re.search(r"\bgrand\s+court\s+(\d+(?:[.,]\d+)?)\b", t.text)
        if (
            q_grand
            and t_grand
            and abs(_to_float(q_grand.group(1)) - _to_float(t_grand.group(1))) > 0.01
        ):
            return True
    if "электрод" in q.text and "электрод" in t.text:
        q_electrodes = set(re.findall(r"\b(\d{1,2})\s*электрод", q.text))
        t_electrodes = set(re.findall(r"\b(\d{1,2})\s*электрод", t.text))
        if q_electrodes and t_electrodes and q_electrodes.isdisjoint(t_electrodes):
            return True
    if context.furniture_sides and any(w in combined_text for w in ("диван", "кровать", "углов")):
        t_side = set()
        if re.search(r"\bлев\w*\b", t.text):
            t_side.add("left")
        if re.search(r"\bправ\w*\b", t.text):
            t_side.add("right")
        if t_side and context.furniture_sides.isdisjoint(t_side):
            return True
    if "ресивер" in q.text and "ресивер" not in t.text:
        return True
    if "рюкзак" in q.text and "рюкзак" not in t.text:
        return True
    if (
        "держатель" in t.text
        and "держатель" not in q.text
        and (t.text.startswith("держатель") or "держатель для" in t.text)
        and not (any(w in q.text for w in ("подставка", "зарядк")) and "зарядк" in t.text)
        and "стойк" not in q.text
        and "третья рука" not in q.text
    ):
        return True
    cheese_word = r"\bсыр(?:ок|к(?:а|и|у|ов|ом|е|ам|ами|ах))\b"
    if "сыр" in q.text and re.search(cheese_word, q.text) and not re.search(cheese_word, t.text):
        return True
    if "купальник" in q.text and not ("купальник" in t.text or "купальный костюм" in t.text):
        return True
    if "бомбер" in q.text and "бомбер" not in t.text:
        return True
    if "миксер" in q.text and "миксер" not in t.text:
        return True
    if "грм" in q.text and "грм" in t.text:
        q_valves = set(re.findall(r"\b(\d{1,2})\s*кл\b", q.text))
        t_valves = set(re.findall(r"\b(\d{1,2})\s*кл\b", t.text))
        if q_valves and t_valves and q_valves.isdisjoint(t_valves):
            return True
    if "икра" in q.text and "икра" in t.text:
        if not re.search(r"\bимитац\w*|\bимитирован\w*", q.text) and re.search(
            r"\bимитац\w*|\bимитирован\w*", t.text
        ):
            return True
        if "красная" in q.text and "черная" in t.text:
            return True
        if "черная" in q.text and "красная" in t.text:
            return True
    if "холодильник" in q.text and "холодильник" in t.text:
        q_chambers = re.search(r"\b(одно|двух|трех|четырех)камерн\w*\b", q.text)
        t_chambers = re.search(r"\b(одно|двух|трех|четырех)камерн\w*\b", t.text)
        if q_chambers and t_chambers and q_chambers.group(1) != t_chambers.group(1):
            return True
    if (
        "салфет" in q.text
        and re.search(r"\b\d+\s*шт\b", q.text)
        and re.search(r"\b\d+\s*сло[яйев]\b", t.text)
    ):
        return True
    if "покрышк" in q.text and "велосипед" in q.text and re.search(r"\bкамер[аы]\b", t.text):
        return True
    if "постельное белье" in combined_text:
        q_bed = re.search(r"\b(\d+(?:[.,]\d+)?)\s*спальн\w*\b", q.text)
        t_bed = re.search(r"\b(\d+(?:[.,]\d+)?)\s*спальн\w*\b", t.text)
        if q_bed and t_bed and abs(_to_float(q_bed.group(1)) - _to_float(t_bed.group(1))) > 0.01:
            return True
    if "borcam" in q.text and "borcam" in t.text:
        q_borcam = re.search(r"\bborcam\s+(\d+(?:[.,]\d+)?)\b", q.text)
        if q_borcam and t.measures.get("volume"):
            q_volume_ml = _to_float(q_borcam.group(1)) * 1000.0
            if not any(
                _values_close("volume", q_volume_ml, tv.value) for tv in t.measures["volume"]
            ):
                return True
    if "deko" in q.token_set and "deko" in t.token_set:
        q_deko = {c for c in q.codes if re.fullmatch(r"[a-z]{2,8}\d{2}v", c)}
        t_deko = {c for c in t.codes if re.fullmatch(r"[a-z]{2,8}\d{2}v", c)}
        if q_deko and t_deko and q_deko.isdisjoint(t_deko):
            return True
    if "cybex" in q.text and "priam" in q.text and "cybex" in t.text and "priam" in t.text:
        q_pack = re.search(r"\b(\d)\s*(?:в|v|/)\s*1\b", q.text)
        t_pack = re.search(r"\b(\d)\s*(?:в|v|/)\s*1\b", t.text)
        if q_pack and (not t_pack or q_pack.group(1) != t_pack.group(1)):
            return True
    if "умное кольцо" in q.text and "кольц" not in t.text:
        return True
    if "амбушюр" in t.text and "амбушюр" not in q.text:
        if any(
            w in q.text for w in ("наушник", "airpods", "freebuds", "soundcore", "liberty", "anker")
        ):
            return True
    if (
        any(
            w in q.text
            for w in ("наушники", "наушник", "airpods", "freebuds", "soundcore", "liberty", "anker")
        )
        and "амбушюр" not in q.text
    ):
        if "амбушюр" in t.text or re.search(
            r"\b(?:левый|правый)\b.{0,40}\bнаушник\b|\bнаушник\b.{0,40}\b(?:левый|правый)\b", t.text
        ):
            return True
    if "шампун" in q.text and "автошампун" in t.text and "автошампун" not in q.text:
        return True
    if "куриные крыл" in q.text and any(w in t.text for w in ("искусствен", "пвх")):
        return True
    if "блок" in q.text and "заряд" in q.text and "кабель" in t.text and "зарядн" not in t.text:
        return True
    if "чехол" in q.text and "подушка" in q.text and "чехол" not in t.text:
        return True
    if (
        "global" in q.text
        and re.search(r"\bcn\b|китайск", t.text)
        and any(w in q.text for w in ("смартфон", "phone", "iqoo", "oneplus", "honor", "realme"))
    ):
        return True
    if (
        "freeclip" in q.text
        and not re.search(r"\bfreeclip\s*2\b", q.text)
        and re.search(r"\bfreeclip\s*2\b", t.text)
    ):
        return True
    if "earbuds x5" in q.text and re.search(r"earbuds x5(?:e| lite)", t.text):
        return True
    if re.search(r"\bfreebuds\s+6\b(?!i)", q.text) and "freebuds 6i" in t.text:
        return True
    if "tv box" in q.text and re.search(r"\b(?:2nd|2)\s+gen\b", t.text):
        return True
    if "всесезон" in q.text and "летние" in t.text and "шин" in combined_text:
        return True
    if "silk-expert" in q.text and ("silk-эпил" in t.text or "silk-epil" in t.text):
        return True
    if "наушники" in q.text and "амбушюр" in t.text and "амбушюр" not in q.text:
        return True
    if "airpods" in q.text and "airpods pro2" in t.text:
        return True
    if _macbook_chip_conflict(q, t):
        return True
    if (
        "картридж" in q.text
        and "аквафор" in q.text
        and "кувшин" in t.text
        and ("a5" in q.codes or "а5" in q.text)
    ):
        return True
    if "sacd" in q.text and "marantz" in t.text and any(w in t.text for w in ("nr", "cd6007")):
        return True
    if "кофевар" in q.text and "tuvio" in q.text and "kitfort" in t.text:
        return True
    if "jbl" in q.text and "ac15" in q.text and "prx415" in t.text:
        return True
    if (
        "watch" in q.text
        and "watch" in t.text
        and "m/l" in q.text
        and re.search(r"\bs\s+m\b", t.text)
    ):
        return True
    if "системный блок" in q.text and _graphics_conflict(q, t):
        return True
    if re.search(r"\bamd\s+r[3579]\b", q.text, re.I) and not re.search(
        r"\bamd\s+r[3579]\b|\br[3579]\s*[- ]?\s*\d{4}", t.text, re.I
    ):
        return True
    if "jbl" in q.text and "tune" in q.text and "buds" in t.text and "tune" in t.text:
        return True
    if "edifier" in q.text and "audio technica" in t.text:
        return True
    if "baseus" in q.text and "baseus" in t.text and "наушник" in combined_text:
        q_codes = {c for c in q.codes if len(c) >= 3}
        t_codes = {c for c in t.codes if len(c) >= 3}
        if q_codes and t_codes and q_codes.isdisjoint(t_codes):
            return True
    if "огнетушитель" in q.text and "огнетушитель" in t.text:
        q_type = re.search(r"\bо([уп])\s*-?\s*(\d+)", q.text)
        t_type = re.search(r"\bо([уп])\s*-?\s*(\d+)", t.text)
        if q_type and t_type and q_type.groups() != t_type.groups():
            return True
    if ("телевизор" in q.text or "телевизор" in t.text or "tcl" in q.text) and (
        {"tcl", "haier", "sber", "hisense"} & (q.token_set | t.token_set)
    ):
        q_tv = re.findall(r"\b(?:\d{2})?([a-z]\d[a-z0-9]{1,3})\b", q.text)
        t_tv = re.findall(r"\b(?:\d{2})?([a-z]\d[a-z0-9]{1,3})\b", t.text)
        if q_tv and t_tv and set(q_tv).isdisjoint(t_tv):
            return True
    return False
