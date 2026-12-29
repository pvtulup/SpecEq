"""Experimental title graph and conservative grouping from scored candidates."""

from __future__ import annotations

from collections.abc import Iterable
from heapq import heapify, heappop, heappush
from math import fsum, isfinite

from .context import CatalogContext


class ProductGraph:
    """Compare nodes in a joint title index, including within-store neighbors."""

    def __init__(self, index: CatalogContext) -> None:
        self.index = index
        if index.offset:
            raise ValueError("use a joint index for graph paths")
        # A local edge must be close to the best candidate in both directions.
        best = [next(iter(row.values()), 0.0) for row in index.top]
        self.edges = [
            {
                j: s
                for j, s in row.items()
                if i in index.top[j] and s >= 0.65 * max(best[i], best[j])
            }
            for i, row in enumerate(index.top)
        ]

    def features(self, i: int, j: int) -> dict[str, float]:
        if i == j or not (0 <= i < len(self.edges) and 0 <= j < len(self.edges)):
            raise ValueError("expected two distinct graph nodes")
        a, b = self.index.top[i], self.index.top[j]
        common = a.keys() & b.keys()
        bridges = [min(a[k], b[k]) for k in common]
        total = fsum(bridges)
        union = fsum(a.values()) + fsum(b.values()) - a.get(j, 0) - b.get(i, 0) - total
        strongest = max(bridges, default=0.0)
        direct = max(a.get(j, 0.0), b.get(i, 0.0))
        x, y = self.edges[i], self.edges[j]
        sx = len(x) - (j in x)
        sy = len(y) - (i in y)
        support = len(x.keys() & y.keys())
        return {
            "graph.common": len(common),
            "graph.weighted_overlap": total / union if total else 0.0,
            "graph.bridge": strongest,
            "graph.indirect_gap": strongest - direct,
            "group.common": support,
            "group.coverage": support / max(1, sx, sy),
            "group.peripheral": min(sx, sy) - support,
            "group.imbalance": abs(sx - sy),
        }


def duplicate_groups(
    size: int,
    scores: dict[tuple[int, int], float],
    threshold: float,
    *,
    linkage: str = "average",
    conflicts: Iterable[tuple[int, int]] = (),
) -> list[tuple[int, ...]]:
    """Agglomerative clustering. Average and complete require all cross scores."""
    if not 0 <= threshold <= 1 or size < 0:
        raise ValueError("invalid threshold or size")
    if linkage not in ("single", "complete", "average"):
        raise ValueError("invalid linkage")
    links: dict[int, dict[int, float]] = {i: {} for i in range(size)}
    for (i, j), score in scores.items():
        if not (0 <= i < size and 0 <= j < size and i != j and isfinite(score) and 0 <= score <= 1):
            raise ValueError("invalid pair or score")
        if j in links[i] and links[i][j] != score:
            raise ValueError("contradictory scores for the same pair")
        links[i][j] = links[j][i] = float(score)
    for i, j in conflicts:
        if not (0 <= i < size and 0 <= j < size and i != j):
            raise ValueError("invalid conflict")
        links[i][j] = links[j][i] = -1.0
    queue = [
        (-s, i, j) for i, row in links.items() for j, s in row.items() if i < j and s >= threshold
    ]
    heapify(queue)
    members = {i: [i] for i in range(size)}
    while queue:
        _, a, b = heappop(queue)
        if a not in members or b not in members:
            continue
        left, right = members.pop(a), members.pop(b)
        group = size
        size += 1
        members[group] = left + right
        x, y = links.pop(a), links.pop(b)
        links[group] = {}
        for v in (x.keys() | y.keys()) - {a, b}:
            links[v].pop(a, None)
            links[v].pop(b, None)
            p, q = x.get(v), y.get(v)
            if p == -1 or q == -1:
                score = -1.0
            elif linkage == "single":
                score = max(p or 0.0, q or 0.0)
            elif p is None or q is None:
                continue
            elif linkage == "complete":
                score = min(p, q)
            else:
                score = (len(left) * p + len(right) * q) / (len(left) + len(right))
            links[group][v] = links[v][group] = score
            if score >= threshold:
                heappush(queue, (-score, v, group))
    return sorted(tuple(sorted(group)) for group in members.values())
