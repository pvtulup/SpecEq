"""Frozen HPM evaluation beyond the first 750,000 WDC v2 rows."""

import argparse
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from benchmarks.ml.wdc import load

SIZES = {"small": 5000, "medium": 20000, "crowded": 20000, "stress": 50000}


def prepare(root, *, start=750000, stop=1350000, sizes=SIZES, rate=0.04):
    first = (root / "v2sample.gz").read_bytes()
    tail = (root / "wdc-tail.part").read_bytes()
    if (
        hashlib.sha256(first).hexdigest()
        != "b8022d19fdb1ac2b01fd2443fdc02da9322780de1a13058c9951072587aba60c"
        or hashlib.sha256(tail).hexdigest()
        != "baff1a03c300f0f6445bf1eb11783eacee303b9d75c33478613209fa18c085c8"
    ):
        raise ValueError("Unexpected WDC archive ranges")
    titles = {
        r["title_" + s].casefold().strip()
        for rows in load(root)
        for r in rows
        for s in ("left", "right")
    }
    used = set()
    ids = set()
    groups = defaultdict(list)
    with gzip.open(io.BytesIO(first + tail)) as stream:
        for i in range(stop):
            r = json.loads(next(stream))
            k = r["cluster_id"]
            title = (r["title"] or "").strip()
            if i < start:
                used.add(k)
                ids.add(r["id"])
                titles.add(title.casefold())
            elif (
                k is not None
                and k not in used
                and title
                and title.casefold() not in titles
                and r["id"] not in ids
            ):
                ids.add(r["id"])
                groups[k].append(
                    dict(title=title, description=r["description"] or "", brand=r["brand"] or "")
                )
    single = [k for k, g in groups.items() if len(g) == 1]
    multi = [k for k, g in groups.items() if 2 <= len(g) <= 5]
    print("available", len(single), len(multi), flush=True)
    rng = np.random.default_rng(9071)
    rng.shuffle(single)
    rng.shuffle(multi)

    def prefix(k):
        return tuple(groups[k][0]["title"].casefold().split()[:2])

    freq = Counter(prefix(k) for k in single)
    for name, size in sizes.items():
        rows = []
        if name in ("crowded", "verify_crowded"):
            single.sort(key=lambda k: freq[prefix(k)])
        if name == "stress":
            rng.shuffle(single)

        def take(pool):
            while pool:
                k = pool.pop()
                if all(c["title"].casefold() not in titles for c in groups[k]):
                    return k
            raise ValueError("insufficient groups")

        for _ in range(round(size * rate)):
            k = take(multi)
            for j in rng.permutation(len(groups[k]))[: min(len(groups[k]), size - len(rows))]:
                rows.append((k, groups[k][j]))
        while len(rows) < size:
            k = take(single)
            rows.append((k, groups[k][0]))
        rng.shuffle(rows)
        titles.update(c["title"].casefold() for _, c in rows)
        (root / f"fresh_{name}.json").write_text(json.dumps(rows), encoding="utf8")
        print(name, len(rows), len(set(k for k, _ in rows)), flush=True)


def evaluate(root, expand, *, sizes=SIZES):
    from multiprocessing import Pool
    from time import perf_counter

    from benchmarks.ml.wdc_adaptive import ambiguity, excluded
    from benchmarks.ml.wdc_match import load_matcher, match_catalog
    from benchmarks.ml.wdc_sparse import worker_init

    model, cols = load_matcher(root)
    with Pool(6, initializer=worker_init, initargs=(cols,)) as pool:
        for name in sizes:
            labels, cards = map(
                list,
                zip(
                    *json.loads((root / f"fresh_{name}.json").read_text(encoding="utf8")),
                    strict=True,
                ),
            )
            stats = {}
            t = perf_counter()
            result = match_catalog(cards, model, cols, pool, expand=expand, stats=stats)
            elapsed = perf_counter() - t
            ids = stats.pop("ids")
            matrix = stats.pop("matrix", None)
            if matrix is not None and not expand:
                np.savez(root / f"reference_{name}.npz", ids=ids, x=matrix)
            del matrix
            groups = ambiguity(cards, labels)

            def pairs(keys):
                return sum(n * (n - 1) // 2 for n in Counter(keys).values())

            gold = pairs(labels)
            ignored = pairs((g, k) for g, k in zip(groups, labels, strict=True) if g >= 0)
            labels = np.array(labels)

            def count(edges, labels=labels):
                y = labels[edges[:, 0]] == labels[edges[:, 1]]
                return int(y.sum()), int((~y).sum())

            def clean(edges, groups=groups):
                return edges[~excluded(groups, edges)]

            print(
                name,
                expand,
                round(elapsed, 3),
                stats,
                "gold",
                gold - ignored,
                "retrieved",
                count(clean(ids))[0],
                "TP FP",
                count(clean(result)),
                "raw",
                gold,
                count(result),
                flush=True,
            )


def benchmark(root):
    from time import perf_counter

    from benchmarks.ml.wdc_adaptive import read
    from benchmarks.ml.wdc_match import linked_pairs
    from benchmarks.ml.wdc_positive import expanded, gate
    from benchmarks.ml.wdc_recall import penalize_rivals
    from benchmarks.ml.wdc_residual import outcomes

    for name in ("local_5000", "crowded_16000", "large"):
        base = read(root, name)
        n = len(base["labels"])
        d = expanded(root, name, base)
        with np.load(root / f"positive_1_{name}.npz") as f:
            s = penalize_rivals(n, d["ids"], f["hpm"])
        d, s = gate(d, s, len(base["ids"]))
        times = []
        for rep in range(6):
            t = perf_counter()
            old = d["ids"][outcomes(d, s, 0.24)]
            t1 = perf_counter()
            new = linked_pairs(n, d["ids"], s)
            t2 = perf_counter()
            np.testing.assert_array_equal(new, old)
            if rep:
                times.append((t1 - t, t2 - t1))
        print(name, len(old), np.median(times, axis=0) * 1000, flush=True)


def reference(root):
    """Check the previous HNM decision on the same top-five graph."""
    from catboost import CatBoostClassifier

    from benchmarks.ml.wdc_adaptive import ambiguity, excluded
    from benchmarks.ml.wdc_local import scores
    from benchmarks.ml.wdc_no_match import models
    from benchmarks.ml.wdc_residual import features, outcomes
    from benchmarks.ml.wdc_search import predict

    cols = json.loads((root / "sparse_columns.json").read_text())
    first = models(root, "hard")
    second = [CatBoostClassifier().load_model(str(root / f"density_{i}.cbm")) for i in range(3)]
    for name in SIZES:
        labels, cards = map(
            list,
            zip(*json.loads((root / f"fresh_{name}.json").read_text(encoding="utf8")), strict=True),
        )
        labels = np.array(labels)
        with np.load(root / f"reference_{name}.npz") as f:
            d = dict(f, labels=labels)
        d["clean"] = predict(second, features(d, predict(first, d["x"]), cols))
        s = scores(d, cols, "adaptive")
        pairs = d["ids"][outcomes(d, s, 0.19)]
        keep = ~excluded(ambiguity(cards, labels), pairs)
        y = labels[pairs[:, 0]] == labels[pairs[:, 1]]
        print(
            name,
            "TP FP",
            (y & keep).sum(),
            (~y & keep).sum(),
            "raw",
            y.sum(),
            (~y).sum(),
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "run", "bench", "reference"))
    cli.add_argument("--expand", action="store_true")
    args = cli.parse_args()
    if args.mode == "prepare":
        prepare(args.root)
    elif args.mode == "reference":
        reference(args.root)
    elif args.mode == "bench":
        benchmark(args.root)
    elif args.mode == "run":
        evaluate(args.root, args.expand)
