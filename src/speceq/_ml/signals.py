"""Symmetric title, code, rarity and description features."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Sequence
from math import fsum, log
from typing import Any

import numpy as np

Card = tuple[str, str]
Tokens = tuple[dict[str, float], float, frozenset[str]]
Codes = tuple[str, str, set[str], set[str]]
Parts = tuple[set[str], set[tuple[str, str]], set[str]]
TOKEN = re.compile(r"[^\W_]+")
DIGITS = re.compile(r"\d+")


def tokens(text: str) -> frozenset[str]:
    return frozenset(TOKEN.findall(text.casefold())) if text else frozenset()


def fit(cards: Sequence[str]) -> tuple[dict[str, float], float]:
    counts = Counter(t for title in cards for t in tokens(title))
    # Cap out-of-vocabulary terms at singleton weight.
    return {t: 1 + log((len(cards) + 1) / (df + 1)) for t, df in counts.items()}, 1 + log(
        (len(cards) + 1) / 2
    )


def prepare(card: Card, weight: Callable[[str], float], use_description: bool = True) -> Tokens:
    title, description = card
    ts = tokens(title)
    w = {t: weight(t) for t in ts}
    return w, fsum(w.values()), tokens(description) if use_description else frozenset()


def rarity(a: Tokens, b: Tokens) -> tuple[float, ...]:
    x, sx, _ = a
    y, sy, _ = b
    common = x.keys() & y.keys()
    shared = fsum(x[t] for t in common)
    biggest = max((x[t] for t in common), default=0.0)
    return (
        shared / max(1, sx + sy - shared),
        shared / max(1, min(sx, sy)),
        biggest,
        shared - biggest,
        min(sx, sy) - shared,
    )


def evidence(a: Tokens, b: Tokens) -> tuple[int, ...]:
    x, _, dx = a
    y, _, dy = b
    left = x.keys() - y.keys()
    right = y.keys() - x.keys()
    # Which title differences can the opposite description explain?
    supported_l = left & dy
    supported_r = right & dx
    left -= supported_l
    right -= supported_r

    def shapes(unmatched: set[str]) -> set[str]:
        return {DIGITS.sub("#", t) for t in unmatched if not t.isdecimal() and DIGITS.search(t)}

    return (
        len(supported_l) + len(supported_r),
        min(len(left), len(right)),
        len(shapes(left) & shapes(right)),
        min(max(map(len, left), default=0), max(map(len, right), default=0)),
        len(x.keys() & y.keys() & dx & dy),
    )


WORD = re.compile(r"[^\W_]+")
NUM = re.compile(r"\d+")
PART = re.compile(r"[^\W\d_]+|\d+")


def overlap(a: set[Any], b: set[Any]) -> tuple[float, float]:
    common = len(a & b)
    return common / max(1, min(len(a), len(b))), common / max(1, len(a) + len(b) - common)


def fragments(card: Card) -> Parts:
    seq = WORD.findall(card[0].casefold())
    text = "".join(seq)
    return (
        {text[i : i + 4] for i in range(len(text) - 3)},
        set(zip(seq, seq[1:], strict=False)),
        set(PART.findall(text)),
    )


def partial(a: Parts, b: Parts) -> list[float]:
    return [v for i in range(3) for v in overlap(a[i], b[i])]


def identifiers(card: Card) -> Codes:
    title, description = card
    title = title.casefold()
    compact = "".join(WORD.findall(title))
    # Joining a letter prefix and a number also covers 'RX 7800' and 'RX-7800'.
    parts = PART.findall(title)
    codes = {w for w in WORD.findall(title) if len(w) >= 4 and NUM.search(w) and not w.isdecimal()}
    codes.update(
        w + n
        for w, n in zip(parts, parts[1:], strict=False)
        if w.isalpha() and n.isdecimal() and len(n) >= 2 and len(w + n) >= 4
    )
    nums = {n for n in parts if n.isdecimal() and len(n) >= 2}
    return compact, "".join(WORD.findall((description or "").casefold())), codes, nums


def models(a: Codes, b: Codes) -> list[float]:
    def support(x: Codes, y: Codes) -> tuple[int, int, int]:
        return (
            max((len(c) for c in x[2] if c in y[0]), default=0),
            max((len(c) for c in x[2] if c in y[1]), default=0),
            max((len(c) for c in x[2] if c not in y[0] and c not in y[1]), default=0),
        )

    left, right = support(a, b), support(b, a)
    return [v for x, y in zip(left, right, strict=True) for v in (min(x, y), max(x, y))] + list(
        overlap(a[3], b[3])
    )


def blocks(
    pairs: list[tuple[Card, Card]],
    which: list[str],
    *,
    catalog: list[Card] | None = None,
    idf: tuple[dict[str, float], float] | None = None,
) -> Any:
    cards = dict.fromkeys(c for pair in pairs for c in pair)

    def block(build: Callable[[Card], Any], compare: Callable[[Any, Any], Sequence[float]]) -> Any:
        cache = {k: build(k) for k in cards}
        return np.asarray([compare(cache[a], cache[b]) for a, b in pairs], dtype=np.float32)

    result = []
    if "length" in which:
        result.append(
            block(
                lambda c: prepare(c, lambda t: min(len(t), 12)),
                lambda a, b: rarity(a, b) + evidence(a, b),
            )
        )
    if "parts" in which:
        result.append(block(fragments, partial))
    if "codes" in which:
        result.append(block(identifiers, models))
    if "catalog" in which:
        weights, unknown = (
            idf if idf is not None else fit([k[0] for k in (cards if catalog is None else catalog)])
        )
        result.append(block(lambda c: prepare(c, lambda t: weights.get(t, unknown), False), rarity))
    return np.column_stack(result)
