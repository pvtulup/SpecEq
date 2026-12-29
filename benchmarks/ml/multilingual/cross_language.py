"""Lightweight cross-language signals. No locale metadata or corpus lexicon."""

import re
from unicodedata import normalize

_FOLD = str.maketrans(
    dict(
        zip(
            "абвгдеёжзийклмнопрстуфхцчшщъыьэюяł",
            "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya l".replace(
                "_", ""
            ).split(" "),
            strict=True,
        )
    )
)
_WORD = re.compile(r"[^\W\d_]+")
_CYR = re.compile("[а-яё]")


def signals(product):
    raw = product.normalized.casefold()
    text = normalize("NFKD", raw.translate(_FOLD))
    folded = "".join(ch for ch in text if not 0x300 <= ord(ch) <= 0x36F)
    words = set(_WORD.findall(folded))
    # Preserve scripts outside the transliteration table.
    prefixes = {w[:4] for w in words if len(w) >= 4}
    specs = {(s.attribute, s.operator, s.value, s.unit) for s in product.specs}
    if product.category:
        specs.add(("category", "eq", product.category, ""))
    return words, prefixes, specs, bool(_CYR.search(raw))


def cross_features(left, right):
    a, b = signals(left), signals(right)
    result = {"xl.script_change": int(a[3] != b[3])}
    for key, x, y in zip(("folded", "prefix", "spec"), a[:3], b[:3], strict=True):
        common = len(x & y)
        result["xl." + key + "_coverage"] = common / len(x) if x else 0.0
        result["xl." + key + "_missing"] = len(x) - common
        result["xl." + key + "_extra"] = len(y) - common
    return result
