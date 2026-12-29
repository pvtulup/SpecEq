"""Two-stage CPU inference using only installed model files."""

from __future__ import annotations

import json
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
from catboost import CatBoostClassifier

from ..products import compare_products
from .context import CatalogContext
from .engine import Edge, Row, adaptive, augment, candidates, residual
from .graph import duplicate_groups

DATA = Path(__file__).parent / "data"


@lru_cache(maxsize=1)
def _load() -> tuple[list[str], list[Any], list[Any]]:
    def ensemble(prefix: str, n: int) -> list[Any]:
        return [CatBoostClassifier().load_model(str(DATA / f"{prefix}_{i}.cbm")) for i in range(n)]

    return (
        json.loads((DATA / "columns.json").read_text(encoding="utf8")),
        ensemble("reject_hard", 5),
        ensemble("positive", 3),
    )


def _vector(pair: tuple[Row, Row]) -> dict[str, float]:
    a, b = pair
    result = compare_products(a, b)
    row = result.features(a, b)
    row["relation." + result.relation] = 1
    return row


def _matrix(cards: list[Row], pairs: list[Edge], cols: list[str], workers: int) -> Any:
    positions = {k: i for i, k in enumerate(cols)}
    x = np.zeros((len(pairs), len(cols)), dtype=np.float32)

    def fill(rows: Iterable[dict[str, float]]) -> None:
        for i, row in enumerate(rows):
            for key, v in row.items():
                if key in positions:
                    x[i, positions[key]] = v

    inputs = ((cards[i], cards[j]) for i, j in pairs)
    if workers == 1:
        fill(map(_vector, inputs))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            fill(pool.map(_vector, inputs, chunksize=128))
    return x


def _predict(models: list[Any], x: Any) -> Any:
    return np.mean([model.predict_proba(x, thread_count=2)[:, 1] for model in models], axis=0)


def match(cards: list[Row], expand: bool, workers: int) -> list[Edge]:
    index = CatalogContext([card["title"] for card in cards])
    pairs, start = candidates(cards, index, expand=expand)
    if not pairs:
        return []
    cols, first, second = _load()
    raw = _matrix(cards, pairs, cols, workers)
    titles = [(c["title"], c["description"]) for c in cards]
    x = augment(raw, titles, pairs, index)
    ids = np.asarray(pairs)
    n = len(cards)
    x2 = residual(n, ids, x, _predict(first, x), cols)
    s = adaptive(n, ids, x, _predict(second, x2), cols)
    # Keep weak original cross-edges between active nodes for Average Linkage.
    keep = np.ones(len(s), dtype=bool)
    keep[start:] = s[start:] >= 0.48
    active = np.zeros(n, dtype=bool)
    active[ids[keep & (s >= 0.24)]] = True
    rows = np.flatnonzero(keep & active[ids].all(axis=1))
    groups = duplicate_groups(n, {pairs[i]: float(s[i]) for i in rows}, 0.24)
    return [edge for group in groups for edge in combinations(group, 2)]
