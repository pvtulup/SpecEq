"""Evaluate the partitions themselves on unseen WDC products with 3+ cards."""

import gzip
import json
import sys
from itertools import combinations
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.feature_extraction import DictVectorizer

from benchmarks.ml.catalog_context import CatalogContext
from benchmarks.ml.product_graph import ProductGraph, duplicate_groups
from benchmarks.ml.wdc import listing, load, vector
from benchmarks.ml.wdc_context import catalogs
from benchmarks.ml.wdc_mining import hard_negative_weights, mine
from benchmarks.ml.wdc_search import blocks, predict, train


def split(rows, fold=0):
    by_id = {}
    for r in rows:
        for s in ("left", "right"):
            key = r["id_" + s]
            by_id[key] = (r["cluster_id_" + s], listing(r, s, "cards"))
    if fold not in range(5):
        raise ValueError("fold must be 0 to 4")
    entities = np.random.default_rng(42).permutation(sorted({c for c, _ in by_id.values()}))
    held = set(np.array_split(entities, 5)[fold])
    keep = [
        i
        for i, r in enumerate(rows)
        if r["cluster_id_left"] not in held and r["cluster_id_right"] not in held
    ]
    selected = [(c, card) for c, card in by_id.values() if c in held]
    return keep, [card for _, card in selected], [c for c, _ in selected]


def augment(x, cards, ids, index, *, graph=None, idf=None):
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


def metrics(name, pairs, gold):
    tp = len(pairs & gold)
    print(
        name,
        "TP FP FN",
        tp,
        len(pairs) - tp,
        len(gold) - tp,
        "P R F1",
        *(
            round(100 * t, 2)
            for t in (tp / max(len(pairs), 1), tp / len(gold), 2 * tp / (len(pairs) + len(gold)))
        ),
        flush=True,
    )


def evaluate(scores, blocked, labels, threshold):
    true_groups = {}
    for i, c in enumerate(labels):
        true_groups.setdefault(c, []).append(i)
    gold = {p for group in true_groups.values() for p in combinations(group, 2)}
    exact = {tuple(g) for g in true_groups.values()}
    direct = {k for k, s in scores.items() if s >= threshold}
    print(
        "threshold", threshold, "retrieved", len(gold & scores.keys()), "of", len(gold), flush=True
    )
    metrics("direct", direct, gold)
    for name, linkage, conflicts in (
        ("components", "single", ()),
        ("complete", "complete", ()),
        ("average", "average", ()),
        ("veto", "average", blocked),
    ):
        start = perf_counter()
        groups = duplicate_groups(
            len(labels), scores, threshold, linkage=linkage, conflicts=conflicts
        )
        elapsed = perf_counter() - start
        pairs = {p for g in groups for p in combinations(g, 2)}
        metrics(name, pairs, gold)
        print(
            "indirect TP FP",
            len((pairs - direct) & gold),
            len(pairs - direct - gold),
            "recovered",
            len(exact.intersection(groups)),
            "mixed",
            sum(len({labels[i] for i in g}) > 1 for g in groups),
            "largest",
            max(map(len, groups)),
            "ms",
            round(elapsed * 1000, 2),
        )


def main(root, fold=0):
    rows = load(root)[0]
    keep, test, labels = split(rows, fold)
    trainrows = [rows[i] for i in keep]
    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        cached = json.load(f)
    vec = DictVectorizer(sparse=False, dtype=np.float32)
    raw = vec.fit_transform(
        [{k: v for k, v in cached[i].items() if not k.startswith("category.")} for i in keep]
    )
    y = np.array([r["label"] for r in trainrows])
    cards, _, ids = catalogs(trainrows)
    train_index = CatalogContext([t for t, _ in cards])
    x = augment(raw, cards, ids, train_index)
    print("train", len(cards), len(y), "test", len(test), len(set(labels)), flush=True)
    index = CatalogContext([c["title"] for c in test])
    candidates = sorted({(min(i, j), max(i, j)) for i, row in enumerate(index.top) for j in row})
    started = perf_counter()
    evidence = [vector((test[i], test[j])) for i, j in candidates]
    blocked = {
        p
        for p, r in zip(candidates, evidence, strict=True)
        if r["conflict_count"] or r.get("relation.variant") or r.get("relation.incompatible")
    }
    test_x = augment(
        vec.transform(evidence), [(c["title"], c["description"]) for c in test], candidates, index
    )
    print("candidates", len(candidates), "seconds", perf_counter() - started, flush=True)
    weights = hard_negative_weights(mine(trainrows, raw, y))
    ensemble = train(x, y, weights, seeds=(11, 23, 37, 53, 71))
    scores = dict(zip(candidates, predict(ensemble, test_x), strict=True))
    for threshold in (0.6, 0.8):
        evaluate(scores, blocked, labels, threshold)


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0)
