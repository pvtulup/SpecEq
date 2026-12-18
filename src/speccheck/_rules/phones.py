import re
from collections.abc import Callable

from .parsing import Parsed, _memoized_for_evaluation


def _phone_iphone_uncached(text: str) -> tuple[str, str, tuple[str, ...]] | None:
    if re.search(r"\biphone\s+duo\b", text, re.I):
        return ("iphone", "duo", ())
    m = re.search(r"\biphone\s*([0-9]{1,2})([eе])\b", text, re.I)
    attached_e = bool(m)
    if not m:
        compact_storage = re.search(
            r"\biphone\s*([0-9]{2})(?=(?:64|128|256|512|1024)\b)", text, re.I
        )
        if compact_storage:
            return ("iphone", compact_storage.group(1), ())
    if not m:
        m = re.search(
            r"\biphone\s*([0-9]{1,2})(?!\d)\s*(e|е|air|plus|pro|про|max|макс|мах)?\s*(max|макс|мах)?",
            text,
            re.I,
        )
    if not m:
        return None
    gen = m.group(1)
    suffixes: list[str] = []
    if attached_e:
        suffixes.insert(0, "e")
    else:
        for idx in (2, 3):
            suf = m.group(idx)
            if not suf:
                continue
            suffix_tail = text[m.end(idx) : m.end(idx) + 6]
            if suf in ("e", "е") and (
                re.match(r"\s*-?\s*sim\b", suffix_tail, re.I) or re.match(r"u\b", suffix_tail, re.I)
            ):
                continue
            if suf in ("е", "e"):
                suffixes.append("e")
            elif suf == "про":
                suffixes.append("pro")
            elif suf in ("макс", "мах"):
                suffixes.append("max")
            else:
                suffixes.append(suf)
    return ("iphone", gen, tuple(suffixes))


def _phone_iphone(text: str) -> tuple[str, str, tuple[str, ...]] | None:
    return _memoized_for_evaluation("phone_iphone", text, _phone_iphone_uncached)


def _phone_galaxy_uncached(text: str) -> tuple[str, str, tuple[str, ...]] | None:
    text = re.sub(r"\bsansuang\b", "samsung", text, flags=re.I)
    if "buds" in text or re.search(r"\btab\b", text):
        return None
    flip = re.search(r"\bgalaxy\b.{0,20}?\bz\s+f(?:li|il)p\s*(\d+)\s*(fe)?\b", text, re.I)
    if flip and ("galaxy" in text or "samsung" in text):
        return ("galaxy", f"zflip{flip.group(1)}", tuple(x for x in (flip.group(2),) if x))
    explicit = re.search(
        r"\bgalaxy\b.{0,18}?\b([asm]\s*-?\s*\d{2})(?:\s*(fe|ultra|plus|\+))?", text, re.I
    )
    if explicit and ("galaxy" in text or "samsung" in text):
        model = re.sub(r"[^a-z0-9]", "", explicit.group(1).lower())
        suffixes = []
        if explicit.group(2):
            suffixes.append(
                "plus" if explicit.group(2) in ("+", "plus") else explicit.group(2).lower()
            )
        return ("galaxy", model, tuple(sorted(set(suffixes))))
    combined = re.search(r"\b([asm]\d{2})(fe|ultra|plus)\b", text, re.I)
    if combined and ("galaxy" in text or "samsung" in text):
        return ("galaxy", combined.group(1).lower(), (combined.group(2).lower(),))
    m = re.search(r"\b(?:galaxy\s*)?([asm]\s*-?\s*\d{2})(?:\s*(fe|ultra|plus|\+))?", text, re.I)
    if not m or ("galaxy" not in text and "samsung" not in text):
        return None
    model = re.sub(r"[^a-z0-9]", "", m.group(1).lower())
    suffixes = []
    if m.group(2):
        suffixes.append("plus" if m.group(2) in ("+", "plus") else m.group(2).lower())
    return ("galaxy", model, tuple(sorted(set(suffixes))))


def _phone_galaxy(text: str) -> tuple[str, str, tuple[str, ...]] | None:
    return _memoized_for_evaluation("phone_galaxy", text, _phone_galaxy_uncached)


def _simple_phone_sig_uncached(text: str) -> tuple[str, str, tuple[str, ...]] | None:
    text = re.sub(r"\bone\s+plus(?=\s*\d)", "oneplus", text)
    text = re.sub(r"\b(poco|redmi)\s+(\d{1,2})([fmx])\b", r"\1 \3\2", text)
    if re.search(r"\bredmi\s*book\b|\bredmibook\b", text):
        return None
    if any(w in text for w in ("watch", "часы")) and not any(
        w in text for w in ("смартфон", "phone")
    ):
        return None
    if any(
        w in text for w in ("монитор", "display", "телевизор", "tv", "планшет", "pad")
    ) and not any(w in text for w in ("смартфон", "phone")):
        return None
    if "pixel" in text:
        m = re.search(r"\bpixel\s+(\d{1,2})(?:\s*(pro|xl|fold|a))?(?:\s*(xl))?\b", text)
        if m:
            pixel_suffixes = tuple(x for x in (m.group(2), m.group(3)) if x)
            return ("pixel", m.group(1), pixel_suffixes)
    if "iqoo" in text:
        m = re.search(
            r"\biqoo\b.{0,32}?\b(z\d+[a-z]?)(?:\s*(turbo|pro|plus|\+|lite|ultra|mini))?", text
        )
        if m:
            suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
            return ("iqoo", m.group(1), tuple(suffixes))
        m = re.search(
            r"\biqoo\b.{0,32}?\b(neo\s+)?(\d+[a-z]?)(?:\s*(turbo|pro|plus|\+|lite|ultra|mini))?",
            text,
        )
        if m:
            tail = text[m.end(2) : m.end(2) + 6].strip()
            if (digits := re.match(r"\d+", m.group(2))) and int(digits.group(0)) >= 128:
                return None
            if re.match(r"(?:gb|гб)", tail, re.I):
                return None
            return (
                "iqoo",
                (m.group(1) or "") + m.group(2),
                tuple(x.replace("+", "plus") for x in (m.group(3),) if x),
            )
    for brand in ("oneplus", "realme", "poco", "redmi", "honor", "vivo", "cmf", "nothing", "iqoo"):
        if brand not in text:
            continue
        if brand == "honor":

            def honor_magic_sig(match: re.Match[str]) -> tuple[str, str, tuple[str, ...]]:
                suffixes = []
                if match.group(2):
                    suffixes.append(match.group(2))
                tail = text[match.end() : match.end() + 16]
                for suffix in ("rsr", "pro", "air", "lite", "ultra", "max"):
                    if re.search(rf"\b{suffix}\b", tail) and suffix not in suffixes:
                        suffixes.append(suffix)
                return ("honor_magic", match.group(1), tuple(suffixes))

            m = re.search(r"\bhonor\s+(\d+)\s*(pro|lite)?", text)
            if m:
                return ("honor", m.group(1), tuple(x for x in (m.group(2),) if x))
            m = re.search(r"\bhonor\b.{0,24}?\bmagic\s*(\d+)\s*(rsr|pro|air|lite|ultra)?", text)
            if m:
                return honor_magic_sig(m)
            m = re.search(r"\bhonor\s+magic(\d+)(rsr|pro|air|lite|ultra)?", text)
            if m:
                return honor_magic_sig(m)
            m = re.search(r"\bhonor\s+magic\s*(\d+)\s*(rsr|pro|air|lite|ultra)?", text)
            if m:
                return honor_magic_sig(m)
            m = re.search(r"\bhonor\b(?:\s+(?:смартфон|phone)){0,2}\s+(\d+)\s*(pro|lite)?", text)
            if m:
                return ("honor", m.group(1), tuple(x for x in (m.group(2),) if x))
        elif brand in ("nothing", "cmf"):
            m = re.search(
                rf"\b{brand}\s+phone\s*\(?\s*(\d+)\s*([a-z])?\s*\)?\s*(?:\(\s*([a-z])\s*\))?\s*(pro|plus|\+|lite|ultra|mini)?",
                text,
            )
            if not m:
                m = re.search(
                    rf"\b{brand}\b(?:\s+\w+){{0,2}}\s+phone\s*\(?\s*(\d+)\s*([a-z])?\s*\)?\s*(?:\(\s*([a-z])\s*\))?\s*(pro|plus|\+|lite|ultra|mini)?",
                    text,
                )
            if m:
                model = m.group(1) + (m.group(2) or m.group(3) or "")
                suffixes = [m.group(4).replace("+", "plus")] if m.group(4) else []
                return (brand, model, tuple(suffixes))
        elif brand == "iqoo":
            m = re.search(r"\biqoo\s+(z\d+[a-z]?)(?:\s*(turbo|pro|plus|\+|lite|ultra|mini))?", text)
            if m:
                suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                return ("iqoo", m.group(1), tuple(suffixes))
            m = re.search(
                r"\biqoo\s+(neo\s+)?(\d+[a-z]?)(?:\s*(pro|plus|\+|lite|ultra|mini))?", text
            )
            if m:
                tail = text[m.end(2) : m.end(2) + 6].strip()
                if (digits := re.match(r"\d+", m.group(2))) and int(digits.group(0)) >= 128:
                    return None
                if re.match(r"(?:gb|\u0433\u0431)", tail, re.I):
                    return None
                return ("iqoo", (m.group(1) or "") + m.group(2), (m.group(3) or "",))
        elif brand == "vivo":
            m = re.search(
                r"\bvivo\b.{0,56}?\b([vs]\d{2,4})(?:\s*(fe|pro|plus|\+|lite|ultra|mini))?", text
            )
            if m:
                suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                if re.match(r"\s+mini\b", text[m.end() :]) and "mini" not in suffixes:
                    suffixes.append("mini")
                return ("vivo", m.group(1), tuple(suffixes))
            m = re.search(r"\bvivo\b.{0,56}?\b(x\d{2,4})(fe|pro|plus|lite|ultra|mini)\b", text)
            if m:
                return ("vivo", m.group(1), (m.group(2),))
            m = re.search(
                r"\bvivo\b.{0,56}?\b(x\d{2,4})(?:\s*(fe|pro|plus|\+|lite|ultra|mini))?", text
            )
            if m:
                suffixes = []
                if m.group(2):
                    suffixes.append(m.group(2).replace("+", "plus"))
                tail = text[m.end() : m.end() + 16]
                if "mini" in tail and "mini" not in suffixes:
                    suffixes.append("mini")
                return ("vivo", m.group(1), tuple(suffixes))
        else:
            if brand in {"redmi", "poco"} and re.search(rf"\b{brand}\s+pad\b", text):
                return None
            if brand == "oneplus":
                m = re.search(r"\boneplus\b.{0,40}?\bnord\s*(ce)?\s*(\d+[a-z]?)\b", text)
                if m:
                    return ("oneplus", f"nord{m.group(1) or ''}{m.group(2)}", ())
                m = re.search(r"\boneplus\b.{0,40}?\bturbo\s*(\d+[a-z]?)\b", text)
                if m:
                    return ("oneplus", f"turbo{m.group(1)}", ())
            if brand in {"poco", "redmi"}:
                m = re.search(rf"\b{brand}\s+m\s*(\d+)(?:\s*(pro|ultra|max|plus|\+))?", text)
                if m:
                    suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                    return (brand, f"m{m.group(1)}", tuple(suffixes))
                m = re.search(rf"\b{brand}\s+x\s*(\d+)(?:\s*(pro|ultra|max|plus|\+))?", text)
                if m:
                    suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                    tail = text[m.end() : m.end() + 12]
                    if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                        suffixes.append("max")
                    return (brand, f"x{m.group(1)}", tuple(suffixes))
                m = re.search(rf"\b{brand}\s+f\s*(\d+)(?:\s*(pro|ultra|max|plus|lite|\+))?", text)
                if m:
                    suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                    return (brand, f"f{m.group(1)}", tuple(suffixes))
            if brand == "redmi":
                m = re.search(
                    r"\bredmi\s+note\s+(\d{1,3})(?:\s*(pro|pr|plus|\+|lite|ultra|mini|air|max|ma))?",
                    text,
                )
                if m:
                    suffixes = (
                        [{"pr": "pro", "ma": "max", "+": "plus"}.get(m.group(2), m.group(2))]
                        if m.group(2)
                        else []
                    )
                    tail = text[m.end() : m.end() + 12]
                    if re.match(r"\s+(?:max|ma)\b", tail) and "max" not in suffixes:
                        suffixes.append("max")
                    return ("redmi", m.group(1), tuple(suffixes))
            if brand == "realme":
                m = re.search(
                    r"\brealme\b.{0,32}?\bgt\s*(neo)?\s*(\d+)\s*(pro|plus|\+|lite|ultra|mini|max)?\b",
                    text,
                )
                if m:
                    suffixes = [m.group(3).replace("+", "plus")] if m.group(3) else []
                    return ("realme_gt", f"{m.group(1) or ''}{m.group(2)}", tuple(suffixes))
            m = re.search(
                rf"\b{brand}\b(?:\s+\w+){{0,2}}\s+(\d{{1,3}})\s*(pro|plus|lite|ultra|mini|air|max|r|t)(?:\s*\+)?(?=\s|$)",
                text,
            )
            if m:
                suffixes = [m.group(2).replace("+", "plus")]
                matched = text[m.start() : m.end()]
                tail = text[m.end() : m.end() + 12]
                if re.match(r"[.,]\d", text[m.end(1) : m.end(1) + 3]):
                    pass
                if "+" in matched or re.match(r"\s*(?:\+|plus\b)", tail):
                    if "plus" not in suffixes:
                        suffixes.append("plus")
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
            if re.search(rf"\b{brand}\b\s+android\s+\d{{1,2}}\b", text):
                return None
            m = re.search(
                rf"\b{brand}\b(?:\s+(?:смартфон|phone|android)){{0,2}}\s+(\d{{1,3}})(?!\s*(?:gb|гб|tb|тб))\b",
                text,
            )
            if (
                m
                and int(m.group(1)) < 100
                and not re.match(r"[.,]\d", text[m.end(1) : m.end(1) + 3])
            ):
                return (brand, m.group(1), ())
            m = re.search(
                rf"\b{brand}\s+(\d{{1,3}})\s*(pro|plus|lite|ultra|mini|air|max|r|t)(?:\s*\+)?(?=\s|$)",
                text,
            )
            if m:
                suffixes = [m.group(2).replace("+", "plus")]
                tail = text[m.end() : m.end() + 12]
                matched = text[m.start() : m.end()]
                if "+" in matched or re.match(r"\s*(?:\+|plus\b)", tail):
                    if "plus" not in suffixes:
                        suffixes.append("plus")
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
            m = re.search(
                rf"\b{brand}\s+(\d{{1,3}})(pro|plus|lite|ultra|mini|air|max|r|t)(?:\+)?(?=\s|$)",
                text,
            )
            if m:
                suffixes = [m.group(2).replace("+", "plus")]
                matched = text[m.start() : m.end()]
                tail = text[m.end() : m.end() + 12]
                if "+" in matched or re.match(r"\s*(?:\+|plus\b)", tail):
                    suffixes.append("plus")
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
            m = re.search(
                rf"\b{brand}\s+([a-z]\d+[a-z]?)(?:\s*(pro|plus|\+|lite|ultra|mini|air|max|r|t))?",
                text,
            )
            if m:
                suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                tail = text[m.end() : m.end() + 12]
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
            m = re.search(
                rf"\b{brand}\b(?:\s+\w+){{0,2}}\s+([a-z]\d+[a-z]?)(?:\s*(pro|plus|\+|lite|ultra|mini|air|max|r|t))?",
                text,
            )
            if m:
                suffixes = [m.group(2).replace("+", "plus")] if m.group(2) else []
                tail = text[m.end() : m.end() + 12]
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
            m = re.search(rf"\b{brand}\b(?:\s+\w+){{0,2}}\s+(\d+[a-z])\b", text)
            if m:
                return (brand, m.group(1)[:-1], (m.group(1)[-1],))
            m = re.search(
                rf"\b{brand}\s*-?\s*(\d{{1,3}})(?:\s*(pro|plus|\+|lite|ultra|mini|air|r|t))?(?=[\s,;/)]|$)",
                text,
            )
            if m and not re.match(r"\s*(?:gb|гб|tb|тб)", text[m.end(1) : m.end(1) + 4]):
                if re.match(r"[.,]\d", text[m.end(1) : m.end(1) + 3]):
                    continue
                suffixes = []
                if m.group(2):
                    suffixes.append(m.group(2).replace("+", "plus"))
                tail = text[m.end() : m.end() + 12]
                if "mini" in tail and "mini" not in suffixes:
                    suffixes.append("mini")
                if (
                    re.search(r"\bplus\b", tail) or re.match(r"\s*\+", tail)
                ) and "plus" not in suffixes:
                    suffixes.append("plus")
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
            m = re.search(rf"\b{brand}\s*-?\s*(\d+[a-z])\b", text)
            if m:
                return (brand, m.group(1)[:-1], (m.group(1)[-1],))
            m = re.search(
                rf"\b{brand}\b(?:\s+\w+){{0,2}}\s+([a-z]?\d+[a-z]?)(?![.,])(?:\s*(pro|plus|\+|lite|ultra|mini|air|r))?",
                text,
            )
            if m:
                suffix = m.group(2) or ""
                tail = text[m.end() : m.end() + 12]
                if suffix and "mini" in tail and suffix != "mini":
                    return (brand, m.group(1), (suffix.replace("+", "plus"), "mini"))
                if (
                    suffix
                    and (re.search(r"\bplus\b", tail) or re.match(r"\s*\+(?!\s*\d)", tail))
                    and suffix not in ("+", "plus")
                ):
                    return (brand, m.group(1), (suffix.replace("+", "plus"), "plus"))
                suffixes = [suffix.replace("+", "plus")] if suffix else []
                if re.search(r"\bmax\b", tail) and "max" not in suffixes:
                    suffixes.append("max")
                return (brand, m.group(1), tuple(suffixes))
    return None


def _simple_phone_sig(text: str) -> tuple[str, str, tuple[str, ...]] | None:
    return _memoized_for_evaluation("simple_phone_sig", text, _simple_phone_sig_uncached)


# Explicit business aliases for families with an omitted model variant.
_IMPLICIT_MODEL_VARIANTS: dict[tuple[str, str, tuple[str, ...]], set[tuple[str, ...]]] = {
    ("poco", "f8", ()): {("pro",), ("ultra",)},
    ("poco", "f9", ()): {("pro",), ("ultra",)},
    ("poco", "x8", ()): {("pro",), ("ultra",), ("max",), ("pro", "max")},
    ("vivo", "s50", ("mini",)): {("pro", "mini")},
    ("iphone", "18", ()): {("pro",), ("pro", "max")},
    ("honor_magic", "9", ("pro",)): {("pro", "max")},
    ("samsung_tab", "12", ()): {("plus",), ("ultra",)},
}


def _phone_conflict(q: Parsed, t: Parsed) -> bool:
    if ("заряд" in q.text or "блок" in q.text) and "для iphone" in q.text:
        getters: tuple[Callable[[str], tuple[str, str, tuple[str, ...]] | None], ...] = (
            _phone_galaxy,
            _simple_phone_sig,
        )
    else:
        getters = (_phone_iphone, _phone_galaxy, _simple_phone_sig)
    for getter in getters:
        qs = getter(q.text)
        if not qs:
            continue
        ts = getter(t.text)
        if not ts or qs[0] != ts[0]:
            continue
        if qs[1] != ts[1]:
            if (
                qs[0] == "poco"
                and qs[1].isdigit()
                and ts[1] in {f"f{qs[1]}", f"m{qs[1]}", f"x{qs[1]}"}
                and qs[2] == ts[2]
            ):
                continue
            return True
        # Xiaomi 15T -> 15T Pro is intentionally treated as a compatible upper variant.
        if qs[0] in {
            "poco",
            "redmi",
            "realme",
            "realme_gt",
            "oneplus",
            "honor",
            "honor_magic",
            "vivo",
            "iqoo",
            "nothing",
            "cmf",
            "iphone",
            "galaxy",
            "pixel",
        }:
            if tuple(qs[2]) != tuple(ts[2]):
                if ts[2] in _IMPLICIT_MODEL_VARIANTS.get(qs, ()):
                    continue
                if (
                    qs[0] == "iphone"
                    and q.sim == "esim_only"
                    and t.sim in {"esim", "esim_only"}
                    and set(ts[2]) == set(qs[2]) | {"max"}
                ):
                    continue
                return True
    return False
