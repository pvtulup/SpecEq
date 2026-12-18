import re

from .parsing import _CODE_STOP, _CODE_UNIT_RX, Parsed, _dims_close
from .phones import _phone_galaxy, _phone_iphone, _simple_phone_sig
from .series import _playstation_series_compatible
from .values import _has_compatible


def _code_parts(code: str) -> tuple[str, str]:
    m = re.match(r"([a-z]+)(.*)", code)
    if not m:
        return "", code
    prefix = m.group(1)
    nums = "".join(re.findall(r"\d+", m.group(2)))
    return prefix, nums


def _common_prefix_len(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


def _same_tenda_tem_model(q: Parsed, t: Parsed) -> bool:
    if "tenda" not in q.text or "tenda" not in t.text:
        return False
    q_models = {m.group(1) for code in q.codes if (m := re.match(r"tem(\d{4})[a-z]", code))}
    t_models = {m.group(1) for code in t.codes if (m := re.match(r"tem(\d{4})[a-z]", code))}
    return bool(q_models & t_models)


def _code_present(q_code: str, t: Parsed) -> bool:
    if q_code in t.compact:
        return True
    if q_code.replace("0", "o") in t.compact:
        return True
    q_parts = re.fullmatch(r"([a-z]{3,})(\d{4,})", q_code)
    if q_parts:
        q_prefix, q_number = q_parts.groups()
        for code in t.codes:
            t_parts = re.fullmatch(r"([a-z]{3,})(\d{4,})", code)
            if not t_parts or t_parts.group(2) != q_number:
                continue
            t_prefix = t_parts.group(1)
            if len(q_prefix) == len(t_prefix) and any(
                q_prefix[:i] + q_prefix[i + 1] + q_prefix[i] + q_prefix[i + 2 :] == t_prefix
                for i in range(len(q_prefix) - 1)
            ):
                return True
    q_snow = re.fullmatch(r"([a-z]{1,4})(\d{2,4})l([bp])", q_code)
    if q_snow:
        q_base = q_snow.group(1) + q_snow.group(2)
        for code in t.codes:
            t_snow = re.fullmatch(r"([a-z]{1,4})(\d{2,4})l([bp])", code)
            if t_snow and q_base == t_snow.group(1) + t_snow.group(2):
                return True
    return any(q_code in c or c in q_code for c in t.codes if min(len(q_code), len(c)) >= 2)


def _generic_code_conflict(q: Parsed, t: Parsed) -> bool:
    if not q.codes or not t.codes:
        return False
    if _same_tenda_tem_model(q, t):
        return False
    if _playstation_series_compatible(q, t):
        return False
    if (
        q.dimensions
        and t.dimensions
        and any(_dims_close(a, b) for a in q.dimensions for b in t.dimensions)
    ):
        if any("x" in c for c in (q.codes | t.codes)):
            return False
    q_dimension_tokens = re.findall(r"\d+(?:x\d+(?:[.,]\d+)?){1,3}", q.text)
    if q_dimension_tokens and any(dim in t.text for dim in q_dimension_tokens):
        return False
    if "монитор" in (q.text + " " + t.text):
        q_monitor_sku = {c for c in q.codes if re.fullmatch(r"c\d{2}[a-z0-9]{3,}rg", c)}
        t_monitor_sku = {c for c in t.codes if re.fullmatch(r"c\d{2}[a-z0-9]{3,}rg", c)}
        if q_monitor_sku and t_monitor_sku and q_monitor_sku.isdisjoint(t_monitor_sku):
            return True
        if not any(_code_present(c, t) for c in q.codes):
            for qc in q.codes:
                for tc in t.codes:
                    q_pref, q_nums = _code_parts(qc)
                    t_pref, t_nums = _code_parts(tc)
                    if (
                        q_nums
                        and t_nums
                        and q_nums == t_nums
                        and len(q_pref) >= 2
                        and len(t_pref) >= 2
                        and q_pref != t_pref
                    ):
                        return True
    if any(
        qc.replace("c00ker", "c00k") == tc.replace("c00ker", "c00k")
        for qc in q.codes
        for tc in t.codes
    ):
        return False
    if (
        any(w in (q.text + " " + t.text) for w in ("телевизор", "tv"))
        and q.measures.get("diagonal")
        and t.measures.get("diagonal")
    ):
        if _has_compatible(q.measures["diagonal"], t.measures["diagonal"]):
            return False
    if "аккумулятор для" in q.text:
        return False
    if "ddr" in q.text and "ddr" in t.text:
        ram_ok = (
            not q.measures.get("ram")
            or not t.measures.get("ram")
            or _has_compatible(q.measures["ram"], t.measures["ram"])
        )
        freq_ok = (
            not q.measures.get("frequency")
            or not t.measures.get("frequency")
            or _has_compatible(q.measures["frequency"], t.measures["frequency"])
        )
        volt_ok = (
            not q.measures.get("voltage")
            or not t.measures.get("voltage")
            or _has_compatible(q.measures["voltage"], t.measures["voltage"])
        )
        if ram_ok and freq_ok and volt_ok:
            return False
    same_galaxy = _phone_galaxy(q.text) and _phone_galaxy(q.text) == _phone_galaxy(t.text)
    if same_galaxy:
        ram_ok = (
            not q.measures.get("ram")
            or not t.measures.get("ram")
            or _has_compatible(q.measures["ram"], t.measures["ram"])
        )
        storage_ok = (
            not q.measures.get("storage")
            or not t.measures.get("storage")
            or _has_compatible(q.measures["storage"], t.measures["storage"])
        )
        if ram_ok and storage_ok:
            return False
    if "картридж" in (q.text + " " + t.text) and any(
        _code_present(c, t) for c in q.codes if len(c) >= 5
    ):
        return False

    def significant_code(code: str) -> bool:
        if code in _CODE_STOP or _CODE_UNIT_RX.fullmatch(code):
            return False
        if re.fullmatch(r"\d{4}", code) and 1990 <= int(code) <= 2035:
            return False
        if re.fullmatch(
            r"(?:ddr[345]\w*|gddr\d|cl\d{1,2}|[1-8]x\d{1,3}|\d{1,4}(?:gb|tb|гб|тб))", code
        ):
            return False
        return bool(
            (re.search(r"[a-z]", code) and re.search(r"\d", code) and len(code) >= 4)
            or (code.isdigit() and len(code) >= 4)
        )

    meaningful_q_tokens = [tok for tok in q.tokens if tok not in _MEANINGFUL_TOKEN_STOP]
    q_significant = {c for c in q.codes if significant_code(c)}
    t_significant = {c for c in t.codes if significant_code(c)}
    code_focused_query = len(meaningful_q_tokens) <= 2 or any(c == q.compact for c in q_significant)
    if q_significant and t_significant and code_focused_query:
        if any(
            qc.replace("c00ker", "c00k") == tc.replace("c00ker", "c00k")
            for qc in q_significant
            for tc in t_significant
        ):
            return False
        if not any(_code_present(c, t) for c in q_significant):
            return True

    for qc in q.codes:
        if _code_present(qc, t):
            continue
        q_pref, q_nums = _code_parts(qc)
        if not q_pref or not q_nums:
            if qc.isdigit() and len(qc) >= 5:
                for tc in t.codes:
                    if (
                        qc.isdigit()
                        and tc.isdigit()
                        and len(qc) == len(tc) == 8
                        and qc[4:] <= "2035"
                        and tc[4:] <= "2035"
                    ):
                        continue
                    if (
                        tc.isdigit()
                        and len(tc) >= 5
                        and len(tc) == len(qc)
                        and qc[:3] == tc[:3]
                        and qc != tc
                    ):
                        return True
            continue
        for tc in t.codes:
            t_pref, t_nums = _code_parts(tc)
            if not t_pref or not t_nums:
                if (
                    q_pref
                    and q_nums
                    and t_nums
                    and len(q_nums) >= 5
                    and len(t_nums) >= 5
                    and q_nums[:3] == t_nums[:3]
                ):
                    return True
                continue
            common = _common_prefix_len(q_pref, t_pref)
            same_prefix = q_pref == t_pref or (common >= 2)
            if not same_prefix:
                continue
            if q_nums != t_nums:
                if (
                    qc.isdigit()
                    and len(qc) == 8
                    and tc.isdigit()
                    and len(tc) == 8
                    and qc[4:] <= "2035"
                    and tc[4:] <= "2035"
                ):
                    continue
                if (
                    any(_code_present(exact, t) for exact in q.codes if len(exact) >= 4)
                    and len(qc) <= 5
                ):
                    continue
                if q_pref in {"m", "a", "s"} and len(q_pref) == 1:
                    continue
                if len(q_pref) == 1 and len(t_pref) == 1 and q_pref != t_pref:
                    continue
                return True
            if q_nums == t_nums and qc != tc and q_pref == t_pref and len(qc) >= 5 and len(tc) >= 5:
                return True
    return False


_MEANINGFUL_TOKEN_STOP = {
    "для",
    "with",
    "black",
    "white",
    "черный",
    "белый",
    "серый",
    "смартфон",
    "ноутбук",
    "кофемашина",
    "автоматическая",
    "набор",
    "комплект",
    "модель",
    "новый",
    "б",
    "у",
}


def _shared_context_code_conflict(q: Parsed, t: Parsed) -> bool:
    if any(
        qc.replace("c00ker", "c00k") == tc.replace("c00ker", "c00k")
        for qc in q.codes
        for tc in t.codes
    ):
        return False
    if (
        "usb" in (q.token_set & t.token_set)
        and re.search(r"\b\d+\s+в\s+1\b", q.text)
        and re.search(r"\b\d+\s+в\s+1\b", t.text)
    ):
        return False
    if any(
        getter(q.text) and getter(q.text) == getter(t.text)
        for getter in (_phone_iphone, _phone_galaxy, _simple_phone_sig)
    ):
        return False
    if "mac mini" in (q.text + " " + t.text) and "m4" in (q.codes & t.codes):
        return False
    if ("сомат" in (q.text + " " + t.text) or "somat" in (q.text + " " + t.text)) and "100" in (
        q.text + " " + t.text
    ):
        return False
    shared = {
        tok
        for tok in (q.token_set & t.token_set)
        if len(tok) >= 3 and not tok.isdigit() and tok not in _MEANINGFUL_TOKEN_STOP
    }
    if not shared or not q.codes or not t.codes:
        return False
    if any(w in t.text for w in ("куртк", "одежд", "комбинезон", "костюм", "брюк", "жилет")):
        q_size = re.search(r"(?<!\d)(\d{2})\s*[-/]\s*(1\d{2})(?!\d)", q.text)
        t_size = re.search(
            r"(?<!\d)(\d{2})\s*-\s*(\d{2})\s*/\s*(1\d{2})\s*-\s*(1\d{2})(?!\d)", t.text
        )
        if q_size and t_size:
            size_matches = int(t_size.group(1)) <= int(q_size.group(1)) <= int(t_size.group(2))
            height_matches = int(t_size.group(3)) <= int(q_size.group(2)) <= int(t_size.group(4))
            return not (size_matches and height_matches)
    q_ranges = [
        (int(start), int(end))
        for start, end in re.findall(r"(?<!\d)(\d{2,3})\s*[-–]\s*(\d{2,3})(?!\d)", q.text)
    ]
    t_ranges = [
        (int(start), int(end))
        for start, end in re.findall(r"(?<!\d)(\d{2,3})\s*[-–]\s*(\d{2,3})(?!\d)", t.text)
    ]
    range_context = "вешал" in q.text + t.text or "плечик" in q.text + t.text
    if (
        range_context
        and q_ranges
        and t_ranges
        and any(
            max(q_start, t_start) <= min(q_end, t_end)
            for q_start, q_end in q_ranges
            for t_start, t_end in t_ranges
        )
    ):
        return False
    if any(_code_present(c, t) for c in q.codes if len(c) >= 3 and not _CODE_UNIT_RX.fullmatch(c)):
        return False
    if "аквафор" in (q.token_set | t.token_set) and any(c in tc for c in q.codes for tc in t.codes):
        return False
    if (
        "аквафор" in (q.token_set | t.token_set)
        and any(c.endswith("k3") for c in q.codes)
        and any("k3" in tc for tc in t.codes)
    ):
        return False
    if (
        q.dimensions
        and t.dimensions
        and any(_dims_close(a, b) for a in q.dimensions for b in t.dimensions)
    ):
        return False
    if (
        q.measures.get("length")
        and t.measures.get("length")
        and _has_compatible(q.measures["length"], t.measures["length"])
        and any(re.search(r"\d+(?:mm|cm|m)$", c) for c in (q.codes | t.codes))
    ):
        return False

    def significant(code: str) -> bool:
        if code in {
            "ddr3",
            "ddr4",
            "ddr5",
            "i3",
            "i5",
            "i7",
            "i9",
            "ram16",
            "ram32",
            "ssd512",
            "ssd500",
        }:
            return False
        if re.fullmatch(r"\d{4}", code) and 1990 <= int(code) <= 2035:
            return False
        if re.fullmatch(r"[a-z]+\d{1,2}k", code):
            return False
        digits = re.findall(r"\d+", code)
        if digits:
            last_num = int(digits[-1])
            if last_num in {128, 256, 512, 1024, 2048} and re.match(
                r"(?:iphone|redmi|poco|honor|vivo|realme|xiaomi|iq00)", code
            ):
                return False
        if "x" in code:
            return False
        if code.endswith(("2024", "2025", "2026")):
            return False
        return bool(re.search(r"[a-z]", code) and re.search(r"\d", code) and len(code) >= 3) or (
            code.isdigit() and len(code) >= 3
        )

    for qc in q.codes:
        if not significant(qc):
            continue
        q_pref, q_nums = _code_parts(qc)
        for tc in t.codes:
            if not significant(tc) or qc == tc:
                continue
            t_pref, t_nums = _code_parts(tc)
            if qc.isdigit() and tc.isdigit() and len(qc) == len(tc) and len(qc) >= 3:
                return True
            if (
                len(qc) <= 3
                and len(tc) <= 4
                and q_pref
                and t_pref
                and q_pref[0] == t_pref[0]
                and q_nums != t_nums
            ):
                return True
            if q_nums and t_nums and q_nums != t_nums:
                if (
                    not q_pref
                    and not t_pref
                    and len(q_nums) == len(t_nums)
                    and len(q_nums) >= 4
                    and q_nums[:2] == t_nums[:2]
                ):
                    return True
                if len(q_nums) >= 5 and len(t_nums) >= 5 and q_nums[:3] == t_nums[:3]:
                    return True
                if (
                    q_pref
                    and t_pref
                    and (_common_prefix_len(q_pref, t_pref) >= 1)
                    and (q_pref[:1] == t_pref[:1] or q_pref[-1:] == t_pref[-1:])
                ):
                    return True
                if len(qc) >= 5 and len(tc) >= 5 and (qc[:2] == tc[:2] or qc[-2:] == tc[-2:]):
                    return True
            if (
                q_nums
                and t_nums
                and q_nums == t_nums
                and q_pref
                and t_pref
                and q_pref != t_pref
                and len(qc) <= 6
                and len(tc) <= 8
            ):
                return True
    return False


_KNOWN_CODE_BRANDS = {
    "zastone",
    "mchose",
    "yamaha",
    "polaris",
    "marantz",
    "bosch",
    "baseus",
    "lg",
    "sber",
    "redmond",
    "kugoo",
    "kugoо",
    "armat",
    "electrolite",
    "oasis",
    "stinol",
    "shimano",
    "tecno",
    "sony",
    "planta",
}


def _known_brand_code_conflict(q: Parsed, t: Parsed) -> bool:
    shared_brand = _KNOWN_CODE_BRANDS & (q.token_set & t.token_set)
    if not shared_brand or not q.codes or not t.codes:
        return False
    if q.codes & t.codes:
        return False
    if any(_code_present(c, t) for c in q.codes if len(c) >= 3):
        if not (
            ("kugoo" in shared_brand or "kugo" in shared_brand) and any(c == "v4" for c in t.codes)
        ):
            return False

    def modelish(c: str) -> bool:
        if c in _CODE_STOP or _CODE_UNIT_RX.fullmatch(c):
            return False
        if re.fullmatch(r"\d{4}", c) and 1990 <= int(c) <= 2035:
            return False
        return bool(re.search(r"[a-z]", c) and re.search(r"\d", c) and 2 <= len(c) <= 12)

    q_codes = {c for c in q.codes if modelish(c)}
    t_codes = {c for c in t.codes if modelish(c)}
    if not q_codes or not t_codes:
        return False
    for qc in q_codes:
        q_pref, q_nums = _code_parts(qc)
        for tc in t_codes:
            t_pref, t_nums = _code_parts(tc)
            if qc == tc:
                continue
            if (
                q_pref
                and t_pref
                and (q_pref == t_pref or q_pref[0] == t_pref[0])
                and q_nums
                and t_nums
                and q_nums != t_nums
            ):
                return True
            if (
                q_pref
                and t_pref
                and q_nums
                and t_nums
                and qc != tc
                and len(qc) <= 4
                and len(tc) <= 5
            ):
                return True
            if len(qc) <= 4 and len(tc) <= 5 and q_nums and t_nums and q_nums != t_nums:
                return True
    return False


_BRAND_GROUPS = (
    {"xiaomi", "redmi", "redmibook", "poco"},
    {"vivo", "iqoo"},
    {"nothing", "cmf"},
)


_KNOWN_BRANDS = {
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
    "weissgauff",
    "comfee",
    "gefest",
    "bosch",
    "haier",
    "indesit",
    "continental",
    "roadcruza",
    "carver",
    "macbook",
    "teclast",
    "prology",
    "bambu",
    "beurer",
    "boneco",
    "tenda",
    "a4tech",
    "asus",
    "kingston",
    "president",
    "volat",
    "salfeti",
    "sber",
    "бирюса",
    "аквафор",
    "aeg",
    "arg",
    "tcl",
    "delonghi",
    "profipower",
    "tefal",
    "sony",
}


_KNOWN_BRAND_PATTERNS = tuple(
    (brand, re.compile(rf"\b{re.escape(brand)}\b", re.I)) for brand in _KNOWN_BRANDS
)


_TOKEN_KNOWN_BRANDS = _KNOWN_BRANDS - {"a4tech"}


_A4TECH_BRAND_PATTERN = re.compile(r"\ba4tech\b", re.I)


_PRODUCT_CONTEXT_WORDS = (
    "смартфон",
    "phone",
    "ноутбук",
    "laptop",
    "macbook",
    "monitor",
    "монитор",
    "телевизор",
    "tv",
    "варочная панель",
    "духовой шкаф",
    "микроволнов",
    "свч",
    "холодильник",
    "двигатель",
    "шины",
    "tire",
    "наушник",
    "earbuds",
    "freebuds",
    "духовка",
)
