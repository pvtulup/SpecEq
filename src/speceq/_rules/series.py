import re
from functools import lru_cache

from .parsing import _CYR_TO_LAT_IN_CODES, Parsed, _memoized_for_evaluation, _to_float
from .phones import _IMPLICIT_MODEL_VARIANTS


@lru_cache(maxsize=1)
def _series_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    patterns = [
        ("airpods", r"\bairpods\s*(pro|max)?\s*(\d+)?"),
        ("amazfit_gts", r"\bgts\s*(\d+)\s*(mini)?\b"),
        ("anta_kai", r"\bkai\s*(\d+)\b"),
        ("elitech_mshl", r"\bмшл\s*(\d+)\s*э?\b"),
        ("speedway", r"\bspeedway\s*(\d+)\b"),
        (
            "bambu_printer",
            r"\b(?:bambu[\s-]*lab|bambulab)\b.{0,48}?\b(x1\s*carbon|x1e|[aа]1|p1s|p2s|h2d|h2s)\b(?:.{0,24}?\b(mini)\b)?(?:.{0,24}?\b(combo)\b)?",
        ),
        ("bambu_h", r"\b(?:bambu\s*lab|bambulab)\s+h\s*(\d+)\s*([a-z])\b"),
        ("roborock", r"\broborock\b.{0,32}?\b([a-z]\d{1,3})\s*(combo|lt|pro|plus|max|ultra)?\b"),
        ("lg_ga", r"\blg\b.{0,48}?\bga[-\s]*b?\s*(\d{3})\s*([a-z]{2,5})?\b"),
        ("oppo_find_x", r"\boppo\s+find\s+x\s*(\d+)([a-z])?\s*(pro|plus|\+|lite|ultra|mini)?\b"),
        ("watch", r"\bwatch\s*(?:series\s*)?(se)?\s*(ultra)?\s*(\d+)?"),
        ("watch_reordered", r"\bwatch\s*(\d+)\s*(se)\b"),
        ("redmi_watch", r"\bredmi\b.{0,32}?\bwatch\s*(\d+)\s*(lite|active)?\b"),
        ("casio_edifice", r"\bedifice\b(?:\s+[a-z]{2,4})?\s*-?\s*(\d{3})"),
        ("ral", r"\bral\s*-?\s*(\d{4})\b"),
        ("planta_model", r"\bplanta\b.{0,48}?\b(ems|mfc|mf)[-\s]*(\d{1,4})\b"),
        (
            "new_york_perfume",
            r"\bnew\s+york\b(?:\s+perfume)?\s+(one|two|three|four|five|six|seven|eight|nine|ten|eleven)\b",
        ),
        ("pms", r"\b(?:пмс|pms)\s*-?\s*(\d+(?:\s+\d{3})*)\b"),
        ("revyline_rl", r"\b(?:revyline|ревилайн)\b.{0,32}?\brl\s*(\d{2,4})\b"),
        ("nikon_z", r"\bnikon\s+z\s*(\d+)\s*(i{1,3}|iv|v)?\b"),
        ("borcam", r"\bborcam\s*(\d+(?:[.,]\d+)?)\b"),
        (
            "yandex_station",
            r"\b(?:(?:яндекс|yandex)\s+)?(?:умная\s+колонка\s+)?[сc]танция\s*(лайт|мини|миди|макс)?\s*(\d+)?\s*(про)?",
        ),
        (
            "yandex_station",
            r"\b[сc]танция\s+(?:яндекс|yandex)\s*(лайт|мини|миди|макс)?\s*(\d+)?\s*(про)?",
        ),
        ("yandex_station", r"\b(?:яндекс|yandex)\s+(лайт|мини|миди|макс)\s*(\d+)?\s*(про)?"),
        ("yandex_station", r"\bалиса\s+(лайт|мини|миди|макс)\s*(\d+)?\s*(про)?"),
        ("yandex_station", r"\byandex\.station\s*(lite|mini|midi|max)?\s*(\d+)?\s*(pro)?"),
        (
            "playstation",
            r"\b(?:play\s*station|playstation|ps)\s*-?\s*(\d+)(?:\s+(pro|про|slim))?\b",
        ),
        ("playstation", r"\bпс\s*-?\s*(\d+)(?:\s+(pro|про|slim))?\b"),
        ("cybex_priam", r"\bcybex\s+priam\s*(\d+|iv|v)\b"),
        ("cybex_pack", r"\b(\d)\s*(?:в|v|/)\s*1\b"),
        ("unipump_mini_eco", r"\bmini\s+eco\s*(\d+)(?:-\d+)?\b"),
        ("macbook", r"\bmacbook\s+(air|pro)?\s*(1[1-8](?:[.,]\d)?)?(?=\s*(?:\"|дюйм|m\d|$|,))"),
        ("ipad", r"\bipad\s*(pro|air)?\s*m(\d+)"),
        ("ipad", r"\bipad\s*(pro|air)?.{0,16}?\bm(\d+)"),
        ("booster", r"\bbooster\b.*?\bm(\d+)"),
        ("rtx", r"\b(?:rtx|geforce\s+rtx)\s*(\d{4})\s*(ti|ти)?"),
        ("rtx", r"\bgeforce\s*(\d{4})\s*(ti|ти)?"),
        ("rtx", r"\bвидеокарта\s*(\d{4})\s*(ti|ти)?"),
        ("rtx", r"\b(\d{4})\s*(ti|ти)?\s*rtx\b"),
        ("rtx", r"\b(\d{4})\s*(ti|ти)?\b(?=.{0,32}\b(?:видеокарт|rtx|geforce))"),
        ("radeon", r"\b(?:radeon\s+)?rx\s*(\d{4})\s*(xt)?"),
        ("ryzen", r"\bryzen\s*(?:\d\s*)?(\d{4}[a-z]*)"),
        ("ryzen", r"\bryzen\s*\d\s+pro\s+(\d{4}[a-z]*)"),
        ("intel_core", r"\bcore\s+i([3579])\s*-?\s*(\d{4,5}[a-z]*)"),
        ("intel_core", r"\bcore\s+i([3579])\b.{0,24}?\b(\d{4,5}[a-z]*)"),
        ("jbl_tune", r"\bjbl\s+(?:наушники\s+)?(?:tune\s+)?([a-z]*\d{3}[a-z]*)"),
        ("jbl_tune", r"\btune\s+(\d{3}\s*(?:bt|nc)?)\b"),
        ("jbl_boombox", r"\bboombox\s*(\d+)"),
        ("jbl_xtreme", r"\bxtreme\s*(\d+)"),
        (
            "soundcore",
            r"\b(?:anker\s+)?soundcore\b.{0,28}?\b(liberty|sport|r)\s*([a-z]?\d+[a-z]?|\d+)\s*(pro|nc)?\b",
        ),
        (
            "soundcore",
            r"\b(liberty|sport|r)\s*([a-z]?\d+[a-z]?|\d+)\s*(pro|nc)?\b.{0,28}?\bsoundcore\b",
        ),
        ("buds", r"\b(?:galaxy\s+)?buds\s*(\d+)?\s*(pro)?"),
        ("freebuds", r"\bfreebuds\s*(\d+)(i)?\b"),
        ("freebuds_se", r"\bfreebuds\s+se\s*(\d+)"),
        ("honor_xbook", r"\bhonor\s+(?:magicbook\s+)?x\s*(\d{2})\s*(plus)?"),
        ("samsung_tab", r"\b(?:samsung\s+)?(?:galaxy\s+)?tab\s+s\s*(\d+)\s*(ultra|plus|\+)?"),
        ("oneplus_pad", r"\boneplus\b.{0,32}?\bpad\s*(\d+)\s*(pro|go|lite)?\b"),
        ("matepad", r"\bmatepad\s*2025\s*(\d+(?:[.,]\d)?)\s*([a-z])?\b"),
        ("matepad", r"\bmatepad\s*(\d+(?:[.,]\d)?)\s*\"?\s*([a-z])\b"),
        ("matepad", r"\bmatepad\s*(\d+)x\d+"),
        ("matepad", r"\bmatepad\s*(\d+)x\b"),
        ("matepad", r"\bmatepad\s*(\d+)\s+(\d)\b"),
        ("matepad", r"\bmatepad\s*(\d+(?:[.,]\d)?)\s*([a-z])?\b"),
        ("marshall_major", r"\bmajor\s*(iv|v|vi|4|5|6)\b"),
        ("baseus_gan", r"\bgan\s*(\d+)\s*(pro)?"),
        ("ecam", r"\becam\s*([0-9]{3})[.\s-]?([0-9]{2})"),
        ("polaris_pacm", r"\bpacm\s*(\d{4})"),
        ("yamaha_rx", r"\brx[-\s]*([av])\s*(\d+[a-z])"),
        ("matebook_ultra", r"\b(?:matebook\b.{0,20}?\bultra|core\s+ultra)\s*(\d+)"),
        ("yoga", r"\byoga\s+(air|slim)\s*(\d+[a-z]?)"),
        ("redmibook", r"\bredmi\s*book\s*(\d{2})\s*(pro)?"),
        ("redmibook", r"\bredmi\s*book\s*pro\s*(\d{2})"),
        ("redmibook", r"\bredmibook\s*(\d{2})\s*(pro)?"),
        ("redmibook", r"\bredmibook\s*pro\s*(\d{2})"),
        ("kenwood_kv", r"\bkenwood\b.{0,32}?\b(kv[cl])\s*(\d{2})[.\s-]?(\d{3})\s*([a-z]{2})\b"),
        ("quest", r"\bquest\s*(\d+)(s)?"),
        ("lg_speaker", r"\blg\s+s(\d{2}[a-z]+)"),
        ("sber_sd", r"\bsber\s+sd([a-z]+)[-\s]*(\d+)"),
        ("camon", r"\b(?:tecno\s+)?camon\s*(\d+)\s*(ultra|pro|plus|\+|lite)?"),
        ("redmond_ag", r"\b(?:redmond\s+)?r?ag[-\s]*(\d{3,4})"),
        ("kugoo_v", r"\bkugo+о?\s+v(\d+)|\bkugoo\s+v(\d+)"),
        ("rog_strix", r"\brog\s+strix\s+g(\d{2})"),
        ("intel_short", r"\bi([3579])\b"),
        ("marantz", r"\b(?:marantz\s+)?(sacd|nr|cd)\s*-?(\d{2,4})?"),
        ("mechrevo", r"\bmech(?:er|re)vo\b.*?\b(\d{2,3})\b"),
    ]
    return tuple((name, re.compile(pattern, re.I)) for name, pattern in patterns)


@lru_cache(maxsize=1)
def _any_series() -> re.Pattern[str]:
    # Most titles match none of the series. Scan once before collecting all
    # matches (including overlaps) in the original rule order.
    return re.compile("|".join(f"(?:{rx.pattern})" for _, rx in _series_patterns()), re.I)


def _series_sig_uncached(text: str) -> list[tuple[str, tuple[str, ...]]]:
    if not _any_series().search(text):
        return []
    sigs: list[tuple[str, tuple[str, ...]]] = []
    for name, pattern in _series_patterns():
        for m in pattern.finditer(text):
            vals = tuple(g or "" for g in m.groups())
            if name == "bambu_printer":
                model = re.sub(r"\s+", "", vals[0].lower().translate(_CYR_TO_LAT_IN_CODES))
                modifiers = tuple(sorted({v.lower() for v in vals[1:] if v}))
                vals = (model,) + modifiers
            if name == "cybex_priam":
                roman = {"iv": "4", "v": "5"}
                vals = (roman.get(vals[0].lower(), vals[0].lower()),)
            if name == "playstation":
                vals = (vals[0], "pro" if vals[1] == "про" else vals[1])
            if name == "samsung_tab":
                vals = (vals[0], "plus" if vals[1] == "+" else vals[1])
            if name == "pms":
                vals = (re.sub(r"\s+", "", vals[0]),)
            if name == "jbl_tune":
                vals = (re.sub(r"\s+", "", vals[0].lower()),)
            if name == "watch_reordered":
                name = "watch"
                vals = (vals[1], "", vals[0])
            if name == "watch" and vals[:1] == ("se",) and len(vals) > 2 and not vals[2]:
                tail = text[m.end() : m.end() + 48]
                gen = re.search(r"\b(?:gen(?:eration)?\s*)?([234])\b", tail, re.I)
                if gen:
                    vals = (vals[0], vals[1], gen.group(1))
            if name == "airpods" and vals[:1] == ("pro",) and len(vals) > 1 and not vals[1]:
                tail = text[m.end() : m.end() + 80]
                gen = re.search(
                    r"\b([234])(?:st|nd|rd|th|(?:\s*-\s*го))?\s*(?:gen|generation|покол)", tail
                )
                if gen:
                    vals = ("pro", gen.group(1))
            if any(vals):
                sigs.append((name, vals))
    matepad_letter_suffixes = {
        vals[0].replace(",", ".")
        for name, vals in sigs
        if name == "matepad" and len(vals) > 1 and vals[1].isalpha()
    }
    if matepad_letter_suffixes:
        sigs = [
            (name, vals)
            for name, vals in sigs
            if not (
                name == "matepad"
                and len(vals) > 1
                and not vals[1]
                and vals[0].replace(",", ".") in matepad_letter_suffixes
            )
        ]
    watch_specific_generations = {
        vals[2] for name, vals in sigs if name == "watch" and len(vals) > 2 and vals[0] and vals[2]
    }
    if watch_specific_generations:
        sigs = [
            (name, vals)
            for name, vals in sigs
            if not (
                name == "watch"
                and len(vals) > 2
                and not vals[0]
                and not vals[1]
                and vals[2] in watch_specific_generations
            )
        ]
    playstation_specific = {vals[0] for name, vals in sigs if name == "playstation" and vals[1]}
    if playstation_specific:
        sigs = [
            (name, vals)
            for name, vals in sigs
            if not (name == "playstation" and vals[0] in playstation_specific and not vals[1])
        ]
    return sigs


def _series_sig(text: str) -> list[tuple[str, tuple[str, ...]]]:
    return _memoized_for_evaluation("series_sig", text, _series_sig_uncached)


def _playstation_series_compatible(q: Parsed, t: Parsed) -> bool:
    marker = r"\b(?:play\s*station|playstation|ps|пс)\s*-?\s*\d"
    if not re.search(marker, q.text) or not re.search(marker, t.text):
        return False
    query = [vals for name, vals in _series_sig(q.text) if name == "playstation"]
    title = [vals for name, vals in _series_sig(t.text) if name == "playstation"]
    return any(
        q_gen == t_gen and (q_variant == t_variant or not q_variant and t_variant == "slim")
        for q_gen, q_variant in query
        for t_gen, t_variant in title
    )


def _series_conflict(q: Parsed, t: Parsed) -> bool:
    qs = _series_sig(q.text)
    if not qs:
        return False
    ts = _series_sig(t.text)

    def matepad_parts(vals: tuple[str, ...]) -> tuple[str, str]:
        main = vals[0].replace(",", ".")
        suffix = ""
        if len(vals) > 1 and vals[1] and vals[1] != "x":
            if vals[1].isdigit() and "." not in main:
                main = f"{main}.{vals[1]}"
            elif vals[1].isalpha():
                suffix = vals[1]
        return main, suffix

    for q_name, q_vals in qs:
        same_name = [vals for t_name, vals in ts if t_name == q_name]
        if not same_name:
            continue
        if q_name == "matepad":
            q_main, q_suffix = matepad_parts(q_vals)
            same_main = [
                matepad_parts(vals) for vals in same_name if matepad_parts(vals)[0] == q_main
            ]
            if same_main:
                if any(t_suffix == q_suffix for _, t_suffix in same_main):
                    continue
                return True
            return True
        if q_vals in same_name:
            continue
        for t_vals in same_name:
            q_model = (q_name, q_vals[0], tuple(value for value in q_vals[1:] if value))
            if (
                tuple(value for value in t_vals[1:] if value)
                in _IMPLICIT_MODEL_VARIANTS.get(q_model, ())
                and q_vals[0] == t_vals[0]
            ):
                continue
            # Desktop Ryzen 9000 processors are sold with the X suffix only.
            if (
                q_name == "ryzen"
                and q_vals[0].isdigit()
                and q_vals[0].startswith("9")
                and t_vals[0] == f"{q_vals[0]}x"
            ):
                continue
            if (
                q_name == "radeon"
                and q_vals[0] == t_vals[0]
                and (not q_vals[1] or q_vals[1] == t_vals[1])
            ):
                continue
            if (
                q_name == "playstation"
                and q_vals[0] == t_vals[0]
                and not q_vals[1]
                and t_vals[1] == "slim"
            ):
                continue
            if q_name == "lg_ga" and q_vals[0] == t_vals[0] and not q_vals[1]:
                continue
            if (
                q_name == "watch"
                and q_vals[0] == t_vals[0] == "se"
                and {q_vals[2], t_vals[2]} <= {"", "2", "2024"}
            ):
                continue
            if q_name == "matepad":
                q_main, q_suffix = matepad_parts(q_vals)
                t_main, t_suffix = matepad_parts(t_vals)
                if q_main == t_main:
                    if q_suffix != t_suffix:
                        return True
                    continue
                return True
            if (
                q_name == "macbook"
                and (not q_vals[1] or not t_vals[1])
                and (not q_vals[0] or not t_vals[0] or q_vals[0] == t_vals[0])
            ):
                continue
            if (
                q_name == "macbook"
                and q_vals[1]
                and t_vals[1]
                and (not q_vals[0] or not t_vals[0] or q_vals[0] == t_vals[0])
                and abs(_to_float(q_vals[1]) - _to_float(t_vals[1])) <= 0.75
            ):
                continue
            if q_name == "macbook" and q_vals[0] == t_vals[0] and not q_vals[1]:
                continue
            if (
                q_name == "macbook"
                and q_vals[0] == t_vals[0]
                and q_vals[1]
                and t_vals[1]
                and abs(_to_float(q_vals[1]) - _to_float(t_vals[1])) <= 0.75
            ):
                continue
            return True
    return False


_DDR_GENERATION_RX = re.compile(
    r"\bddr\s*([345])\s*l?\b|\bddr([345])l\b|\bx\s*ddr\s*([345])\b|\b\d+xddr([345])\b", re.I
)


_RATIO_RX = re.compile(r"(?<!\d)(\d{1,2})\s*:\s*(\d{1,3})(?!\d)")
