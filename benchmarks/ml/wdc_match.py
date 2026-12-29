"""Offline HPM catalog matcher. Retrieval expansion is opt-in."""

from itertools import islice
from time import perf_counter

import numpy as np

from benchmarks.ml.catalog_context import CatalogContext
from benchmarks.ml.wdc_groups import augment
from benchmarks.ml.wdc_local import scores
from benchmarks.ml.wdc_positive import extra_edges, gate
from benchmarks.ml.wdc_recall import penalize_rivals
from benchmarks.ml.wdc_residual import features, outcomes
from benchmarks.ml.wdc_search import predict
from benchmarks.ml.wdc_sparse import chunk


def candidates(cards, index, *, expand=False):
    base = {(min(i, j), max(i, j)) for i, row in enumerate(index.top) for j in islice(row, 5)}
    pairs = sorted(base)
    start = len(pairs)
    if expand:
        pairs.extend(sorted(extra_edges(cards, index) - base))
    return pairs, start


def extract(cards, index, pairs, pool):
    args = (
        [(cards[i], cards[j]) for i, j in pairs[s : s + 128]] for s in range(0, len(pairs), 128)
    )
    x = np.vstack(list(pool.imap(chunk, args, chunksize=1)))
    titles = [(c["title"], c["description"]) for c in cards]
    return augment(x, titles, pairs, index)


def classify(n, ids, x, start, models, cols):
    first, second = models
    d = dict(labels=range(n), ids=ids, x=x)
    p = predict(first, x)
    d["clean"] = predict(second, features(d, p, cols))
    s = penalize_rivals(n, ids, scores(d, cols, "adaptive"))
    if start < len(ids):
        d, s = gate(d, s, start)
    return linked_pairs(n, d["ids"], s)


def linked_pairs(n, ids, s):
    # No cluster can begin with a node lacking a qualifying edge.
    active = np.zeros(n, dtype=bool)
    active[ids[s >= 0.24]] = True
    kept = active[ids].all(axis=1)
    graph = dict(labels=range(n), ids=ids[kept])
    return graph["ids"][outcomes(graph, s[kept], 0.24)]


def match_catalog(cards, models, cols, pool, *, expand=False, index=None, stats=None):
    t = perf_counter()
    if index is None:
        index = CatalogContext([card["title"] for card in cards])
    pairs, start = candidates(cards, index, expand=expand)
    if not pairs:
        return np.empty((0, 2), dtype=int)
    t1 = perf_counter()
    x = extract(cards, index, pairs, pool)
    t2 = perf_counter()
    ids = np.asarray(pairs)
    result = classify(len(cards), ids, x, start, models, cols)
    if stats is not None:
        stats.update(
            base=start,
            extra=len(ids) - start,
            search=t1 - t,
            features=t2 - t1,
            inference=perf_counter() - t2,
            ids=ids,
            matrix=x,
        )
    return result


def load_matcher(root):
    import json

    from catboost import CatBoostClassifier

    from benchmarks.ml.wdc_no_match import models

    cols = json.loads((root / "sparse_columns.json").read_text())
    hpm = [CatBoostClassifier().load_model(str(root / f"positive_{i}.cbm")) for i in range(3)]
    return (models(root, "hard"), hpm), cols


if __name__ == "__main__":
    import argparse
    import json
    from multiprocessing import Pool
    from pathlib import Path

    from benchmarks.ml.wdc_sparse import worker_init

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, help="Local directory with trained benchmark models")
    cli.add_argument(
        "catalog", type=Path, help="UTF-8 JSON list of title, brand and description records"
    )
    cli.add_argument(
        "--expand",
        action="store_true",
        help="Include rare codes, matching descriptions and close neighbors beyond top five",
    )
    args = cli.parse_args()
    rows = json.loads(args.catalog.read_text(encoding="utf8"))
    cards = [
        dict(title=r["title"], brand=r.get("brand") or "", description=r.get("description") or "")
        for r in rows
    ]
    model, columns = load_matcher(args.root)
    with Pool(6, initializer=worker_init, initargs=(columns,)) as pool:
        pairs = match_catalog(cards, model, columns, pool, expand=args.expand)
    print(json.dumps(pairs.tolist()))
