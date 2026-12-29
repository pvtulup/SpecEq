"""Catalog evidence for the two frozen CatBoost ensembles."""

from __future__ import annotations

from itertools import islice
from typing import Any

import numpy as np

from .context import CatalogContext
from .graph import ProductGraph
from .signals import Card, blocks

Row = dict[str, str]
Edge = tuple[int, int]


def extra_edges(cards: list[Row], index: CatalogContext) -> set[Edge]:
    from collections import defaultdict
    from itertools import combinations

    posting: dict[tuple[str, str], list[int]] = defaultdict(list)
    extra = set()
    for i, words in enumerate(index.words):
        for word in words:
            if (
                len(word) >= 5
                and any(c.isdigit() for c in word)
                and (not word.isdigit() or len(word) >= 8)
            ):
                posting[("code", word)].append(i)
        desc = cards[i]["description"].strip().casefold()
        if len(desc) >= 40:
            posting[("desc", desc)].append(i)
        for j, sim in list(index.top[i].items())[5:10]:
            if sim >= 0.65:
                extra.add((min(i, j), max(i, j)))
    for bucket in posting.values():
        if 2 <= len(bucket) <= 6:
            extra.update(combinations(bucket, 2))
    return extra


def candidates(
    cards: list[Row], index: CatalogContext, *, expand: bool = False
) -> tuple[list[Edge], int]:
    base = {(min(i, j), max(i, j)) for i, row in enumerate(index.top) for j in islice(row, 5)}
    pairs = sorted(base)
    start = len(pairs)
    if expand:
        pairs.extend(sorted(extra_edges(cards, index) - base))
    return pairs, start


def augment(
    x: Any,
    cards: list[Card],
    ids: list[Edge],
    index: CatalogContext,
    *,
    graph: ProductGraph | None = None,
    idf: tuple[dict[str, float], float] | None = None,
) -> Any:
    pairs = [(cards[i], cards[j]) for i, j in ids]
    extra = blocks(pairs, ["length", "parts", "codes", "catalog"], catalog=cards, idf=idf)
    if graph is None:
        graph = ProductGraph(index)
    context = []
    for i, j in ids:
        signals = index.features(i, j)
        context.append(
            [v for k, v in signals.items() if not k.startswith("local.")]
            + list(graph.features(i, j).values())
        )
    return np.column_stack([x, extra, np.array(context, dtype=np.float32)])


def logits(p: Any) -> Any:
    p = np.clip(p, 1e-7, 1 - 1e-7)
    return np.log(p / (1 - p))


def card_evidence(n: int, ids: Any, p: Any) -> Any:
    # Top two distinct edges per endpoint, counting ties as two candidates.
    nodes = ids.ravel()
    values = np.repeat(p, 2)
    order = np.lexsort((-values, nodes))
    sorted_nodes = nodes[order]
    first = (
        np.flatnonzero(np.r_[True, sorted_nodes[1:] != sorted_nodes[:-1]])
        if len(order)
        else np.array([], dtype=int)
    )
    top = np.zeros((n, 2))
    top[sorted_nodes[first], 0] = values[order[first]]
    second = first[np.diff(np.r_[first, len(order)]) >= 2] + 1
    top[sorted_nodes[second], 1] = values[order[second]]
    return np.column_stack([logits(top[:, 0]), top[:, 1], top[:, 0] - top[:, 1]])


def penalize_rivals(n: int, ids: Any, s: Any) -> Any:
    best = np.zeros(n)
    np.maximum.at(best, ids.ravel(), np.repeat(s, 2))
    rival = best[ids].max(axis=1)
    return s * (1 - 0.25 * np.clip((rival - s - 0.1) / 0.4, 0.0, 1.0))


def residual(n: int, ids: Any, x: Any, p: Any, cols: list[str]) -> Any:
    # Preserve the frozen training order: logit, probability, competitors and degrees.
    card = card_evidence(n, ids, p)
    best = np.zeros(n)
    np.maximum.at(best, ids.ravel(), np.repeat(p, 2))
    other = np.where(p[:, None] >= best[ids], card[ids, 1], best[ids])
    extras = [logits(p), p, np.sort(other, axis=1)]
    for mask in (p >= 0.5, x[:, cols.index("text.trigrams")] >= 0.99999):
        degree = np.bincount(ids[mask].ravel(), minlength=n)
        extras.append(np.sort(degree[ids], axis=1))
    return np.column_stack([x, *extras]).astype(np.float32)


def adaptive(n: int, ids: Any, x: Any, p: Any, cols: list[str]) -> Any:
    def col(k: str) -> Any:
        return x[:, cols.index(k)]

    conflict = col("conflict_count") > 0
    similar = col("text.trigrams")
    variant = (similar >= 0.99999) & ((col("codes.longest_unshared") > 0) | conflict)
    base = p / (1 + variant)
    same = (col("description.available") > 0) & (col("description.jaccard") == 1)
    numeric = col("numbers.jaccard") == 1
    support = (same & (numeric | (col("words.coverage") == 1))) | (
        numeric & (col("codes.longest_shared") >= 5)
    )
    rows = np.flatnonzero(~conflict & (similar < 0.99999) & support)

    # Count alternatives at the busier endpoint, excluding the current edge.
    close = similar >= 0.5
    degree = np.bincount(ids[close].ravel(), minlength=n)
    t = min(1.0, max(0.0, (float(np.mean(degree >= 2)) - 0.05) / 0.15))
    global_factor = (1 - t) ** 2 * (1 + 2 * t)
    a, b = ids.T
    rivals = np.maximum(degree[a], degree[b]) - close
    factor = np.maximum(1 / (1 + rivals[rows]), global_factor)
    if global_factor < 1:
        penalty = 1 - 0.025 * (1 - global_factor) * np.minimum(
            4, np.arange(int(np.max(degree)) + 1)
        )
        base *= penalty[rivals]
    base[rows] = np.minimum(1, base[rows] * (1 + factor))
    return penalize_rivals(n, ids, base)
