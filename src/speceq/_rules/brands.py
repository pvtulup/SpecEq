import re
from typing import cast

from .codes import (
    _A4TECH_BRAND_PATTERN,
    _BRAND_GROUPS,
    _KNOWN_BRAND_PATTERNS,
    _TOKEN_KNOWN_BRANDS,
    _code_parts,
    _common_prefix_len,
    _same_tenda_tem_model,
)
from .parsing import (
    _CODE_STOP,
    _CODE_UNIT_RX,
    _EVALUATION_CACHE,
    Parsed,
    _memoized_for_evaluation,
    _tv_box_generation,
)
from .series import _playstation_series_compatible, _series_sig
from .values import _has_compatible


def _extract_brands_uncached(text: str) -> set[str]:
    brands: set[str] = set()
    for brand, pattern in _KNOWN_BRAND_PATTERNS:
        if pattern.search(text):
            brands.add(brand)
    if "redmi book" in text:
        brands.add("redmibook")
    if "bambu lab" in text:
        brands.add("bambu")
    return brands


def _extract_brands(text: str) -> set[str]:
    return _memoized_for_evaluation("brands", text, _extract_brands_uncached)


def _extract_brands_from_parsed_uncached(parsed: Parsed) -> set[str]:
    brands = set(parsed.token_set & _TOKEN_KNOWN_BRANDS)
    if _A4TECH_BRAND_PATTERN.search(parsed.text):
        brands.add("a4tech")
    if "redmi book" in parsed.text:
        brands.add("redmibook")
    if "bambu lab" in parsed.text:
        brands.add("bambu")
    return brands


def _extract_brands_from_parsed(parsed: Parsed) -> set[str]:
    cache = _EVALUATION_CACHE.get()
    if cache is None:
        return _extract_brands_from_parsed_uncached(parsed)

    key = ("parsed_brands", parsed.text)
    if key not in cache:
        cache[key] = _extract_brands_from_parsed_uncached(parsed)
    return cast(set[str], cache[key])


def _brands_compatible(q_brands: set[str], t_brands: set[str]) -> bool:
    if not q_brands or not t_brands:
        return False
    if q_brands & t_brands:
        return True
    for group in _BRAND_GROUPS:
        if q_brands & group and t_brands & group:
            return True
    return False


def _modelish_code(code: str) -> bool:
    if code in _CODE_STOP or _CODE_UNIT_RX.fullmatch(code):
        return False
    if re.fullmatch(r"\d{4}", code) and 1990 <= int(code) <= 2035:
        return False
    if re.fullmatch(r"\d{1,3}", code):
        return False
    if code in {"3d", "4g", "5g", "6g"}:
        return False
    if re.fullmatch(r"(?:i[3579]|r[3579]|m[12345])", code):
        return False
    if len(code) > 16 or re.fullmatch(r"[a-f0-9]{16,}", code):
        return False
    if re.fullmatch(r"(?:lp)?ddr[345]\w*|sata\d|nvme|pcie\d|eu\d*|\d{2,3}eu", code):
        return False
    if re.fullmatch(r"(?:[1-8]x\d{1,3}|cl\d{1,2}|\d{4,5}m(?:t|ts|hz|гц)?)", code):
        return False
    if re.fullmatch(r"\d{4,5}[a-z]{1,4}", code):
        return False
    if re.fullmatch(r"[a-z]+\d{1,2}k", code):
        return False
    if re.fullmatch(r"\d{1,3}(?:gb|tb|гб|тб)", code):
        return False
    if re.fullmatch(r"\d{1,3}\d{2,4}", code) and any(
        code.startswith(str(ram)) and code[len(str(ram)) :] in {"128", "256", "512", "1024", "2048"}
        for ram in (4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128)
    ):
        return False
    return bool(re.search(r"[a-z]", code) and re.search(r"\d", code))


def _brand_conflict(q: Parsed, t: Parsed) -> bool:
    q_brands = _extract_brands_from_parsed(q)
    if not q_brands:
        return False
    t_brands = _extract_brands_from_parsed(t)
    if not t_brands:
        return False
    if _brands_compatible(q_brands, t_brands):
        return False
    if (
        "macbook" in q_brands
        and "apple" in t_brands
        and any(w in t.text for w in ("ноутбук", "laptop", "macos"))
    ):
        return False
    if (
        "apple" in q_brands
        and "macbook" in t_brands
        and any(w in q.text for w in ("m1", "m2", "m3", "m4", "m5", "ram"))
    ):
        return False
    if any(name == "buds" for name, _ in _series_sig(q.text)) and set(_series_sig(q.text)) & set(
        _series_sig(t.text)
    ):
        return False
    return bool(q.codes or t.codes or re.search(r"\d", q.text + t.text))


def _same_brand_model_conflict(q: Parsed, t: Parsed) -> bool:
    q_tv_box_generation = _tv_box_generation(q.text)
    if q_tv_box_generation and q_tv_box_generation == _tv_box_generation(t.text):
        return False
    if any(
        w in (q.text + " " + t.text)
        for w in (
            "смартфон",
            "phone",
            "iphone",
            "galaxy",
            "freebuds",
            "airpods",
            "buds",
            "redmi note",
            "realme",
            "oneplus",
            "vivo",
            "iqoo",
            "poco",
            "nothing",
        )
    ):
        return False
    q_brands = _extract_brands_from_parsed(q)
    if not q_brands:
        return False
    t_brands = _extract_brands_from_parsed(t)
    shared_raw_codes = q.codes & t.codes
    if _brands_compatible(q_brands, t_brands):
        for code in shared_raw_codes:
            has_model_digits = (
                len(re.findall(r"\d+", code)) >= 1 and len("".join(re.findall(r"\d+", code))) >= 2
            )
            has_longer_variant = any(
                other != code and other.startswith(code) for other in q.codes
            ) and any(other != code and other.startswith(code) for other in t.codes)
            if (
                len(code) >= 5
                and re.search(r"[a-z]", code)
                and has_model_digits
                and not _CODE_UNIT_RX.fullmatch(code)
                and not has_longer_variant
            ):
                return False
    if "наушник" in (q.text + " " + t.text):
        q_audio_codes = {c for c in q.codes if _modelish_code(c)}
        t_audio_codes = {c for c in t.codes if _modelish_code(c)}
        if not (_brands_compatible(q_brands, t_brands) and q_audio_codes and t_audio_codes):
            return False
    electronics_skip = {
        "apple",
        "samsung",
        "xiaomi",
        "redmi",
        "redmibook",
        "poco",
        "huawei",
        "honor",
        "realme",
        "oneplus",
        "vivo",
        "iqoo",
        "nothing",
        "cmf",
    }
    if (q_brands | t_brands) & electronics_skip and not any(
        w in (q.text + " " + t.text)
        for w in (
            "телевизор",
            "tv",
            "планшет",
            "оператив",
            "память",
            "материн",
            "printer",
            "принтер",
        )
    ):
        return False
    if not _brands_compatible(q_brands, t_brands):
        return False
    q_codes = {c for c in q.codes if _modelish_code(c)}
    t_codes = {c for c in t.codes if _modelish_code(c)}
    combined_text = q.text + " " + t.text
    for qc in q.codes:
        for tc in t.codes:
            for longer, shorter in ((qc, tc), (tc, qc)):
                if len(shorter) >= 4 and longer.endswith(shorter):
                    prefix = longer[: -len(shorter)]
                    if prefix.isalpha() and re.search(r"\d", shorter):
                        return False
                long_pref, long_nums = _code_parts(longer)
                short_pref, short_nums = _code_parts(shorter)
                if (
                    long_pref
                    and not short_pref
                    and long_nums == short_nums
                    and len(short_nums) >= 4
                ):
                    peer_codes = t.codes if shorter == tc else q.codes
                    conflicting_peer = False
                    for peer in peer_codes:
                        peer_pref, peer_nums = _code_parts(peer)
                        if (
                            peer != shorter
                            and peer_pref
                            and peer_nums == short_nums
                            and peer_pref != long_pref
                        ):
                            conflicting_peer = True
                            break
                    if conflicting_peer:
                        continue
                    return False
    if any(w in combined_text for w in ("телевизор", "tv")):
        for qc in q.codes:
            for tc in t.codes:
                for longer, shorter in ((qc, tc), (tc, qc)):
                    m = re.fullmatch(r"(?:[2-9]\d|1\d{2})([a-z]\d[a-z0-9]{1,3})", longer)
                    if m and m.group(1) == shorter:
                        return False
    if any(w in combined_text for w in ("видеокарта", "rtx", "geforce", "radeon")) and any(
        c.isdigit() and len(c) == 4 for c in (q.codes & t.codes)
    ):
        return False
    if _playstation_series_compatible(q, t):
        return False
    if any(w in combined_text for w in ("планшет", "ipad", "pad ")):
        storage_ok = (
            not q.measures.get("storage")
            or not t.measures.get("memory")
            or _has_compatible(q.measures["storage"], t.measures["memory"])
        )
        memory_ok = (
            not q.measures.get("memory")
            or not t.measures.get("memory")
            or _has_compatible(q.measures["memory"], t.measures["memory"])
        )
        diagonal_ok = (
            not q.measures.get("diagonal")
            or not t.measures.get("diagonal")
            or _has_compatible(q.measures["diagonal"], t.measures["diagonal"])
        )
        ipad_form_ok = bool(
            re.search(r"\bipad\s*\d{1,2}\b", q.text)
            and re.search(r"\bipad\b.{0,16}\b\d{1,2}\b", t.text)
        )
        if (
            storage_ok
            and memory_ok
            and diagonal_ok
            and ((q.codes & t.codes) or q.measures.get("storage") or ipad_form_ok)
        ):
            return False
    strict_model_brands = {
        "asus",
        "bambu",
        "boneco",
        "бирюса",
        "prology",
        "beurer",
        "a4tech",
        "kingston",
        "bosch",
        "haier",
        "indesit",
        "carver",
        "tcl",
        "delonghi",
        "profipower",
        "tefal",
    }
    strict_missing_model_brands = strict_model_brands - {"kingston"}
    if q_codes and not t_codes and (q_brands & t_brands & strict_missing_model_brands):
        return True
    if not q_codes or not t_codes:
        q_codes = set()
        t_codes = set()
    shared_codes = q_codes & t_codes
    if shared_codes and any(
        w in combined_text for w in ("планшет", "ipad", "pad ", "телевизор", "tv")
    ):
        return False
    if any(w in combined_text for w in ("видеокарта", "rtx", "geforce", "radeon")):
        shared_nums = {c for c in q_codes & t_codes if c.isdigit() and len(c) == 4}
        if shared_nums or any(
            c in tc or tc in c for c in q_codes for tc in t_codes if re.search(r"\d{4}", c + tc)
        ):
            return False
    if "mac mini" in combined_text and "m4" in q_codes and "m4" in t_codes:
        return False
    if shared_codes and (len(q_codes) > len(shared_codes) or len(t_codes) > len(shared_codes)):
        q_codes = q_codes - shared_codes
        t_codes = t_codes - shared_codes
    elif shared_codes:
        return False

    def compatible_model_code(qc: str, tc: str) -> bool:
        if qc == tc:
            return True
        if (
            re.fullmatch(r"[a-z]{1,5}\d{1,4}", qc)
            and tc.startswith(qc)
            and tc[len(qc) : len(qc) + 1].isalpha()
        ):
            return True
        # Tenda TEM switches use a trailing letter for a regional or revision variant.
        if _same_tenda_tem_model(q, t):
            return True
        # FB10 is the common family name for A4Tech FB10C and FB10CS variants.
        if q_brands & t_brands & {"a4tech"}:
            q_match = re.fullmatch(r"fb(\d+)(?:c|cs)?", qc)
            t_match = re.fullmatch(r"fb(\d+)(?:c|cs)?", tc)
            if q_match and t_match and q_match.group(1) == t_match.group(1):
                return True
        if qc.replace("c00ker", "c00k") == tc.replace("c00ker", "c00k"):
            return True
        known_suffixes = {"pro", "pr0", "plus", "max", "mini", "lite", "ultra"}
        if len(qc) >= 3 and tc.startswith(qc) and tc[len(qc) :] in known_suffixes:
            return True
        if len(tc) >= 3 and qc.startswith(tc) and qc[len(tc) :] in known_suffixes:
            return True
        for longer, shorter in ((qc, tc), (tc, qc)):
            m = re.fullmatch(r"(?:[2-9]\d|1\d{2})([a-z]\w{1,})", longer)
            if m and m.group(1) == shorter:
                return True
        tv_body = re.fullmatch(r"(?:[2-9]\d|1\d{2})([a-z]\d[a-z0-9]*)", tc)
        if tv_body and re.fullmatch(r"[a-z]\d+", qc):
            tail = tv_body.group(1)[len(qc) :]
            if tv_body.group(1).startswith(qc) and tail[:1].isalpha():
                return True
        if len(qc) >= 5 and tc.startswith(qc):
            suffix = tc[len(qc) :]
            return bool(suffix and not suffix.isdigit())
        if len(tc) >= 5 and qc.startswith(tc):
            suffix = qc[len(tc) :]
            return bool(suffix and not suffix.isdigit())
        if len(qc) >= 5 and tc.endswith(qc):
            prefix = tc[: -len(qc)]
            return bool(prefix and prefix.isalpha())
        if len(tc) >= 5 and qc.endswith(tc):
            prefix = qc[: -len(tc)]
            return bool(prefix and prefix.isalpha())
        return False

    if (
        q_codes
        and t_codes
        and any(compatible_model_code(qc, tc) for qc in q_codes for tc in t_codes)
    ):
        return False

    appliance_family_brands = {
        "haier",
        "indesit",
        "bosch",
        "gefest",
        "weissgauff",
        "comfee",
        "бирюса",
    }
    appliance_family_context = (
        "стиральн",
        "холодиль",
        "морозиль",
        "духов",
        "вароч",
        "микровол",
        "свч",
    )
    if (q_brands & t_brands & appliance_family_brands) and any(
        w in (q.text + " " + t.text) for w in appliance_family_context
    ):
        short_q = {c for c in q_codes if re.fullmatch(r"[a-z]{1,4}\d{2,4}", c)}
        short_t = {c for c in t_codes if re.fullmatch(r"[a-z]{1,4}\d{2,4}", c)}
        if any(
            tc.startswith(qc) and tc[len(qc) :] and tc[len(qc)].isalpha()
            for qc in short_q
            for tc in t_codes
        ):
            return False
        if any(
            qc.startswith(tc) and qc[len(tc) :] and qc[len(tc)].isalpha()
            for tc in short_t
            for qc in q_codes
        ):
            return False

    if q_codes and t_codes and (q_brands & t_brands & strict_model_brands):
        return True

    q_full = {c for c in q_codes if len(c) >= 6}
    t_full = {c for c in t_codes if len(c) >= 6}
    cmp_q_codes = q_full or q_codes
    cmp_t_codes = t_full or t_codes
    if len(cmp_q_codes) == len(cmp_t_codes) == 1:
        qc = next(iter(cmp_q_codes))
        tc = next(iter(cmp_t_codes))
        if qc.startswith(tc) or tc.startswith(qc):
            longer = qc if len(qc) > len(tc) else tc
            shorter = tc if len(qc) > len(tc) else qc
            suffix = longer[len(shorter) :]
            if suffix.isalpha() and len(suffix) <= 4:
                return False
            return True
        return len(qc) >= 5 and len(tc) >= 5
    for qc in cmp_q_codes:
        q_pref, q_nums = _code_parts(qc)
        for tc in cmp_t_codes:
            t_pref, t_nums = _code_parts(tc)
            if qc == tc:
                continue
            if (
                q_nums
                and t_nums
                and q_nums != t_nums
                and (q_pref == t_pref or _common_prefix_len(q_pref, t_pref) >= 1)
            ):
                return True
            if q_nums and t_nums and q_nums == t_nums and q_pref and t_pref and q_pref != t_pref:
                return True
            if qc.startswith(tc) or tc.startswith(qc):
                longer = qc if len(qc) > len(tc) else tc
                shorter = tc if len(qc) > len(tc) else qc
                suffix = longer[len(shorter) :]
                if suffix.isalpha() and len(suffix) <= 4:
                    continue
                return True
    appliance_only = not (
        q_brands
        & {
            "apple",
            "samsung",
            "xiaomi",
            "redmi",
            "redmibook",
            "huawei",
            "honor",
            "realme",
            "oneplus",
            "vivo",
            "iqoo",
            "nothing",
            "cmf",
        }
    )
    q_years = set(re.findall(r"(?<!\d)(\d{4})(?!\d)", q.text))
    t_years = set(re.findall(r"(?<!\d)(\d{4})(?!\d)", t.text))
    if appliance_only and len(q_years) == len(t_years) == 1 and q_years != t_years:
        return True
    return False
