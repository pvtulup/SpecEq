"""Evaluate sparse duplicate catalogs with a fixed WDC model."""

import argparse
import gzip
import hashlib
import json
from collections import defaultdict
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

import numpy as np

from benchmarks.ml.product_graph import ProductGraph, duplicate_groups
from benchmarks.ml.wdc import listing, load, vector


def fit(root):
    from benchmarks.ml.catalog_context import CatalogContext
    from benchmarks.ml.wdc_context import catalogs
    from benchmarks.ml.wdc_groups import augment
    from benchmarks.ml.wdc_mining import hard_negative_weights, mine
    from benchmarks.ml.wdc_search import raw, train

    vec, rows, [(x, _, y), _, _] = raw(root)
    cards, _, ids = catalogs(rows)
    index = CatalogContext([t for t, _ in cards])
    weights = hard_negative_weights(mine(rows, x, y))
    features = augment(x, cards, ids, index)
    for i, model in enumerate(train(features, y, weights, seeds=(11, 23, 37, 53, 71))):
        model.save_model(str(root / f"sparse_{i}.cbm"))
    (root / "sparse_columns.json").write_text(json.dumps(vec.feature_names_))


def sample(groups, n, ratio, seed=42):
    if n < 2 or not (0 < round(n * (1 - ratio)) < n):
        raise ValueError("need both singleton and duplicated products")
    rng = np.random.default_rng(seed)
    multiple = [k for k in groups if len(groups[k]) >= 2]
    rng.shuffle(multiple)
    selected = set(multiple[: round(n * (1 - ratio))])
    singles = [k for k in groups if k not in selected]
    rng.shuffle(singles)
    if len(selected) != round(n * (1 - ratio)) or len(singles) < n - len(selected):
        raise ValueError("not enough source clusters")
    picked = []
    for k in sorted(selected):
        picked.extend((k, c) for c in groups[k])
    for k in singles[: n - len(selected)]:
        picked.append((k, groups[k][int(rng.integers(len(groups[k])))]))
    rng.shuffle(picked)
    return [c for _, c in picked], [k for k, _ in picked]


def data(root, source):
    groups = defaultdict(list)
    if source == "test":
        seen = set()
        for row in load(root)[-1]:
            for s in ("left", "right"):
                if row["id_" + s] not in seen:
                    groups[row["cluster_id_" + s]].append(listing(row, s, "cards"))
                    seen.add(row["id_" + s])
        return groups
    archive = root / "v2sample.gz"
    if (
        hashlib.sha256(archive.read_bytes()).hexdigest()
        != "b8022d19fdb1ac2b01fd2443fdc02da9322780de1a13058c9951072587aba60c"
    ):
        raise ValueError("Expected first 128 MiB of WDC English v2")
    excluded = {r["title_" + s].casefold() for r in load(root)[0] for s in ("left", "right")}
    seen = set()
    with gzip.open(archive) as stream:
        for _ in range(400000):
            r = json.loads(next(stream))
            title = (r["title"] or "").strip()
            if (
                not title
                or title.casefold() in excluded
                or r["cluster_id"] is None
                or r["id"] in seen
            ):
                continue
            seen.add(r["id"])
            groups[r["cluster_id"]].append(
                dict(title=title, brand=r["brand"] or "", description=r["description"] or "")
            )
    return {k: g for k, g in groups.items() if len(g) <= 5}


def stats(labels, scores, threshold):
    true = defaultdict(list)
    for i, k in enumerate(labels):
        true[k].append(i)
    singles = {v[0] for v in true.values() if len(v) == 1}
    gold = {tuple(v) for v in true.values() if len(v) > 1}
    goldpairs = {p for g in gold for p in combinations(g, 2)}
    start = perf_counter()
    groups = duplicate_groups(len(labels), scores, threshold, linkage="average")
    elapsed = perf_counter() - start
    pairs = {p for g in groups for p in combinations(g, 2)}
    tp = len(pairs & goldpairs)
    wrong = sum(i in singles for g in groups if len(g) > 1 for i in g)
    return dict(
        cut=threshold,
        seconds=round(elapsed, 3),
        singles=len(singles),
        wrong=wrong,
        exact=len(gold.intersection(groups)),
        multi=len(gold),
        tp=tp,
        fp=len(pairs) - tp,
        fn=len(goldpairs) - tp,
        precision=tp / max(1, len(pairs)),
        recall=tp / len(goldpairs),
        f1=2 * tp / (len(pairs) + len(goldpairs)),
        retrieved=len(goldpairs.intersection(scores)),
        direct_tp=sum(p in goldpairs for p, v in scores.items() if v >= threshold),
        direct_fp=sum(p not in goldpairs for p, v in scores.items() if v >= threshold),
    )


def worker_init(cols):
    global vec
    vec = {k: i for i, k in enumerate(cols)}


def chunk(pairs):
    out = np.zeros((len(pairs), len(vec)), dtype=np.float32)
    for i, pair in enumerate(pairs):
        for key, value in vector(pair).items():
            if key in vec:
                out[i, vec[key]] = value
    return out


def monitor(stop, peak):
    import psutil

    parent = psutil.Process()
    while not stop.is_set():
        used = 0
        for p in [parent, *parent.children(recursive=True)]:
            try:
                used += p.memory_info().rss
            except psutil.Error:
                pass
        peak[0] = max(peak[0], used)
        stop.wait(0.2)


def evaluate(root, cards, labels, k, workers, *, cache=None):
    from catboost import CatBoostClassifier

    from benchmarks.ml.catalog_context import CatalogContext
    from benchmarks.ml.wdc_groups import augment
    from benchmarks.ml.wdc_rarity import fit as fit_idf
    from benchmarks.ml.wdc_search import predict

    stop = Event()
    peak = [0]
    thread = Thread(target=monitor, args=(stop, peak), daemon=True)
    thread.start()
    start = perf_counter()
    index = CatalogContext([c["title"] for c in cards])
    graph = ProductGraph(index)
    titles = [(c["title"], c["description"]) for c in cards]
    idf = fit_idf([t for t, _ in titles])
    ids = sorted({(min(i, j), max(i, j)) for i, row in enumerate(index.top) for j in list(row)[:k]})
    mid = perf_counter()
    print("index", len(cards), len(ids), round(mid - start, 2), flush=True)
    cols = json.loads((root / "sparse_columns.json").read_text())
    models = [CatBoostClassifier().load_model(str(root / f"sparse_{i}.cbm")) for i in range(5)]
    scores = {}
    with Pool(workers, initializer=worker_init, initargs=(cols,)) as pool:
        for first in range(0, len(ids), 16384):
            batch = ids[first : first + 16384]
            arguments = [
                [(cards[i], cards[j]) for i, j in batch[s : s + 128]]
                for s in range(0, len(batch), 128)
            ]
            matrix = np.vstack(pool.map(chunk, arguments, chunksize=1))
            x = augment(matrix, titles, batch, index, graph=graph, idf=idf)
            if cache is not None:
                if first == 0:
                    out = np.lib.format.open_memmap(
                        cache.with_suffix(".npy"),
                        mode="w+",
                        shape=(len(ids), x.shape[1]),
                        dtype=x.dtype,
                    )
                out[first : first + len(batch)] = x
            scores.update(zip(batch, predict(models, x), strict=True))
            if first % 131072 == 0:
                print("scored", len(scores), round(perf_counter() - mid, 2), flush=True)
    if cache is not None:
        out.flush()
        np.savez(cache.with_suffix(".npz"), labels=labels, ids=ids)
    end = perf_counter()
    result = [stats(labels, scores, cut) for cut in (0.6, 0.8, 0.9)]
    stop.set()
    thread.join()
    print(
        json.dumps(
            dict(
                cards=len(cards),
                products=len(set(labels)),
                k=k,
                workers=workers,
                candidates=len(ids),
                index=mid - start,
                scoring=end - mid,
                peak_mib=round(peak[0] / 2**20),
                results=result,
            )
        ),
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("fit", "test", "v2"))
    cli.add_argument("--size", type=int, default=500)
    cli.add_argument("--single", type=float, default=0.95)
    cli.add_argument("--k", type=int, default=5)
    cli.add_argument("--workers", type=int, default=6)
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--runs", type=int, default=1)
    args = cli.parse_args()
    if not 1 <= args.k <= 32 or min(args.workers, args.runs) < 1:
        cli.error("k must be 1..32 and workers and runs must be positive")
    if args.mode == "fit":
        fit(args.root)
    else:
        for seed in range(args.seed, args.seed + args.runs):
            print("seed", seed, flush=True)
            cards, labels = sample(data(args.root, args.mode), args.size, args.single, seed)
            evaluate(args.root, cards, labels, args.k, args.workers)
