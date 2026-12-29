"""Label-free features for one deduplication pool or two source catalogs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from math import fsum, log
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .signals import tokens


def terms(text: str) -> Iterator[str]:
    words = tokens(text)
    for word in sorted(words):
        yield "w:" + word
        for i in range(len(word) - 2):
            yield "g:" + word[i : i + 3]


def neighbors(
    matrix: Any, start: int, end: int, lo: int, hi: int, k: int
) -> Iterator[dict[int, float]]:
    """Retain only the top k positive cosines per row. Indices are global."""
    target = matrix[lo:hi].T.tocsr()
    for offset in range(start, end, 128):
        scores = (matrix[offset : min(offset + 128, end)] @ target).tocsr()
        for i in range(scores.shape[0]):
            sl = slice(*scores.indptr[i : i + 2])
            ids = scores.indices[sl] + lo
            values = np.round(scores.data[sl], 6)
            values[ids == offset + i] = 0
            keep = np.flatnonzero(values > 0)
            if len(keep) > k:
                threshold = np.partition(values[keep], -k)[-k]
                keep = keep[values[keep] >= threshold]
            order = keep[np.lexsort((ids[keep], -values[keep]))]
            # Do not let row order break boundary ties.
            if len(order) > k:
                order = order[values[order] > values[order[k]]]
            yield {int(ids[j]): float(values[j]) for j in order}


class CatalogContext:
    """Index complete lists of title strings. Pair IDs are zero-based per side."""

    def __init__(
        self, left: Iterable[str], right: Iterable[str] | None = None, k: int = 32
    ) -> None:
        if k < 2:
            raise ValueError("k must be at least two")
        titles = list(left)
        self.n = len(titles)
        self.offset = 0 if right is None else self.n
        if right is not None:
            titles.extend(right)
        self.m = len(titles) - self.offset
        self.words = [tokens(t) for t in titles]
        self.top: list[dict[int, float]] = [{} for _ in titles]
        if self.n and self.m and any(self.words):
            matrix = TfidfVectorizer(analyzer=terms, binary=True).fit_transform(titles)
            size = len(titles)
            self.top[: self.n] = neighbors(matrix, 0, self.n, self.offset, size, k)
            if right is not None:
                self.top[self.n :] = neighbors(matrix, self.n, size, 0, self.n, k)
        self.missing = [1 + log(1 + len(near)) for near in self.top]
        self.local: list[dict[str, float]] = []
        for near in self.top:
            count = Counter(t for j in near for t in self.words[j])
            self.local.append({t: 1 + log((len(near) + 1) / (df + 1)) for t, df in count.items()})

    def _side(self, i: int, j: int) -> tuple[float, int, float, int]:
        near = self.top[i]
        score = near.get(j, 0.0)
        rival = next((v for idx, v in near.items() if idx != j), 0.0)
        rank = 1 + sum(v > score for v in near.values()) if score else 0
        threshold = 0.8 * max(score, rival)
        crowded = sum(v >= threshold for v in near.values())
        return score - rival, crowded, 1 / rank if rank else 0.0, int(score > rival)

    def features(self, left: int, right: int) -> dict[str, float]:
        if not (0 <= left < self.n and 0 <= right < self.m):
            raise IndexError("catalog index out of bounds")
        i, j = left, right + self.offset
        if i == j:
            raise ValueError("self-pairs have no competitor rank")
        a, b = self._side(i, j), self._side(j, i)
        row = {
            "competition.margin_min": min(a[0], b[0]),
            "competition.margin_max": max(a[0], b[0]),
            "competition.near_min": min(a[1], b[1]),
            "competition.near_max": max(a[1], b[1]),
            "mutual.best": a[3] * b[3],
            "mutual.rr_min": min(a[2], b[2]),
            "mutual.rr_max": max(a[2], b[2]),
        }
        x, y = self.words[i], self.words[j]
        common = x & y

        def weight(t: str) -> float:
            return (
                self.local[i].get(t, self.missing[i]) + self.local[j].get(t, self.missing[j])
            ) / 2

        shared = fsum(weight(t) for t in common)
        sx, sy = fsum(weight(t) for t in x), fsum(weight(t) for t in y)
        row["local.jaccard"] = shared / max(1, sx + sy - shared)
        row["local.containment"] = shared / max(1, min(sx, sy))
        row["local.rarest"] = max(map(weight, common), default=0.0)
        row["local.residual"] = min(sx, sy) - shared
        return row
