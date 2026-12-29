"""Optional pair features. Never change the comparison or retain input titles."""

import re

from ._spec import Product
from ._validation import check_text
from .parsing import parse

_WORDS = re.compile(r"[^\W\d_]+")
_NUMBERS = re.compile(r"\d+(?:[.,]\d+)?")


def _grams(text: str, width: int) -> set[str]:
    if len(text) <= width:
        return {text} if text else set()
    return {text[i : i + width] for i in range(len(text) - width + 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    common = len(a & b)
    return common / (len(a) + len(b) - common) if common else 0.0


def _product(value: str | Product, name: str) -> Product:
    if isinstance(value, Product):
        return value
    check_text(value, name)
    return parse(value)


_PART = re.compile(r"[^\W_]+(?:[-_./][^\W_]+)*")


def _codes(text: str) -> set[str]:
    """Weak evidence only. Never promote free-text tokens to catalog IDs."""
    result = set()
    for match in _PART.finditer(text):
        token = match[0]
        if 4 <= len(token) <= 48 and not token.isalpha() and not token.isdecimal():
            code = "".join(c for c in token.casefold() if c.isalnum())
            if any(c.isalpha() for c in code) and sum(c.isdigit() for c in code) >= 2:
                result.add(code)
    return result


_CONTEXT = re.compile(r"(?<![^\W\d_])([^\W\d_]+)[\s_-]*(\d+(?:[.,]\d+)?)")


# Weak category hints for pair features only. Never change Product.category.
_HINTS = {
    token: group
    for group, tokens in {
        "memory": "ddr ddrs dimm sodimm dram озу",
        "flash": "microsd microsdhc microsdxc sdhc sdxc",
        "ink": "ink cartridge toner cartouche tintenpatrone tóner картридж тонер",
        "lens": "lens objectif objektiv objetivo объектив",
        "camera": "camera cámara kamera фотоаппарат",
        "watch": "watch smartwatch chronograph montre armbanduhr reloj часы",
        "router": "router routeur маршрутизатор роутер",
        "switch": "switch commutateur коммутатор",
        "mouse": "mouse souris maus ratón мышь",
        "keyboard": "keyboard clavier tastatur teclado клавиатура",
        "tire": "tire tyre pneu reifen neumático шина покрышка",
        "chain": "chain chaîne kette cadena цепь",
        "cassette": "cassette kassette кассета",
        "headphones": "headset earbuds kopfhörer гарнитура",
    }.items()
    for token in tokens.split()
}
_GROUPS = set(_HINTS.values()) | {
    "ssd",
    "hdd",
    "accessory",
    "desktop",
    "laptop",
    "processor",
    "graphics_card",
    "monitor",
    "television",
    "phone",
    "coffee",
    "tea",
}


def _category(product: Product, words: set[str]) -> str | None:
    if product.category:
        return product.category.casefold()
    hints = {_HINTS[w] for w in words if w in _HINTS}
    return next(iter(hints)) if len(hints) == 1 else None


def _categories(
    row: dict[str, float], a: Product, b: Product, words_a: set[str], words_b: set[str]
) -> None:
    left, right = _category(a, words_a), _category(b, words_b)
    row["category.available"] = int(bool(left and right))
    row["category.exact"] = int(bool(left and left == right))
    row["category.one_missing"] = int(bool(left) != bool(right))
    for group in (left, right):
        if group in _GROUPS and group:
            row["category.has." + group] = 1


def _detail(
    row: dict[str, float],
    x: str,
    y: str,
    lhs: set[str],
    rhs: set[str],
    words_a: set[str],
    words_b: set[str],
) -> None:
    """Symmetric numeric evidence for listing titles, independent of catalog size."""
    row["detail.word_containment"] = len(words_a & words_b) / max(
        1, min(len(words_a), len(words_b))
    )
    common = lhs & rhs
    row["detail.number_containment"] = len(common) / max(1, min(len(lhs), len(rhs)))
    row["detail.longest_shared"] = max(map(len, common), default=0)
    row["detail.longest_unshared"] = max(map(len, lhs ^ rhs), default=0)
    left, right = set(_CONTEXT.findall(x)), set(_CONTEXT.findall(y))
    shared = left & right
    row["detail.context_shared"] = len(shared)
    row["detail.context_jaccard"] = _jaccard(left, right)
    row["detail.context_conflicts"] = len(
        {k for k, _ in left - right} & {k for k, _ in right - left}
    )


def add_similarity(
    row: dict[str, float],
    left: str | Product,
    right: str | Product,
    *,
    symmetric: bool = False,
    descriptions: tuple[str, str] = ("", ""),
) -> None:
    a, b = _product(left, "left"), _product(right, "right")
    for field, x, y in (
        ("brand", a.brand, b.brand),
        ("model", a.model, b.model),
        ("sku", a.sku, b.sku),
    ):
        row[field + ".available"] = int(bool(x and y))
        exact = similarity = 0.0
        if x and y:
            x, y = x.casefold(), y.casefold()
            if x == y:
                exact = similarity = 1.0
            else:
                similarity = _jaccard(_grams(x, 2), _grams(y, 2))
        row[field + ".exact"] = exact
        row[field + ".similarity"] = similarity

    if symmetric:
        codes_a = _codes(a.original) | _codes(descriptions[0])
        codes_b = _codes(b.original) | _codes(descriptions[1])
        common = codes_a & codes_b
        row["codes.available"] = int(bool(codes_a and codes_b))
        row["codes.jaccard"] = _jaccard(codes_a, codes_b)
        row["codes.longest_shared"] = max(map(len, common), default=0)
        row["codes.longest_unshared"] = max(map(len, codes_a ^ codes_b), default=0)
    x, y = a.normalized.casefold(), b.normalized.casefold()
    row["text.trigrams"] = _jaccard(_grams(x, 3), _grams(y, 3))
    row["text.length_ratio"] = (
        min(len(x), len(y)) / max(1, len(x), len(y)) if symmetric else len(y) / max(1, len(x))
    )
    words_a, words_b = set(_WORDS.findall(x)), set(_WORDS.findall(y))
    nums_a, nums_b = set(_NUMBERS.findall(x)), set(_NUMBERS.findall(y))
    for name, lhs, rhs in (("words", words_a, words_b), ("numbers", nums_a, nums_b)):
        row[name + ".jaccard"] = _jaccard(lhs, rhs)
        row[name + ".coverage"] = len(lhs & rhs) / max(1, len(lhs), len(rhs) if symmetric else 0)
        row[name + ".count_gap"] = abs(len(lhs) - len(rhs))
    if symmetric:
        _categories(row, a, b, words_a, words_b)
        _detail(row, x, y, nums_a, nums_b, words_a, words_b)
