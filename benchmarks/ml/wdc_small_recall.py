"""Evaluate recovery of matches with strong secondary evidence after HNM cleanup."""

import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from benchmarks.ml import wdc_calibration as c
from benchmarks.ml.wdc_adaptive import ambiguity, counts, excluded, policies, read
from benchmarks.ml.wdc_no_match import build, models, targets
from benchmarks.ml.wdc_residual import catalogs, features, outcomes, weights
from benchmarks.ml.wdc_search import predict, train
from benchmarks.ml.wdc_sparse import worker_init


def partitions(labels, parts):
    # Preserve complete products, including singletons, when shrinking the catalog.
    keys = np.random.default_rng(501).permutation(np.unique(labels))
    for block in np.array_split(keys, parts):
        yield np.flatnonzero(np.isin(labels, block))


def fit_clean(root, cols):
    ensemble = models(root, "hard")
    cal = c.fit(*c.read(root, "fit", ensemble), cols)
    d, p = c.read(root, "mine", ensemble)
    x = features(d, p, cols)
    w = weights(d, c.variants(cal, d, p, cols)[0]["context"])
    keep = ~excluded(np.load(root / "mixed_mine.npy"), d["ids"])
    model = train(x[keep], targets(d)[keep], w[keep], depth=5, iterations=100, seeds=(11, 23, 37))
    del x, d
    d, p = c.read(root, "select", ensemble)
    np.testing.assert_allclose(
        predict(model, features(d, p, cols)), read(root, "select")["clean"], atol=1e-10
    )
    return ensemble, model


def prepare(root, cols):
    ensemble, model = fit_clean(root, cols)
    with Pool(6, initializer=worker_init, initargs=(cols,)) as pool:
        for name, _, cards, labels in catalogs(root):
            if name not in ("select", "fresh"):
                continue
            for parts in (5, 15):
                for i, idx in enumerate(partitions(labels, parts)):
                    subset = [cards[j] for j in idx]
                    ids = np.array(labels)[idx]
                    d = build(subset, ids, pool, k=5)
                    p = predict(ensemble, d["x"])
                    clean = predict(model, features(d, p, cols))
                    part = f"{name}_{parts}_{i}"
                    np.savez(root / f"calibration_{part}.npz", **d)
                    np.save(root / f"mixed_{part}.npy", ambiguity(subset, ids))
                    np.savez(root / f"adaptive_{part}.npz", clean=clean)
                print(name, parts, flush=True)
            if name == "fresh":
                break


def alternatives(d, cols):
    base = next(s for key, s in policies(d, cols, "clean") if key == "variant")
    yield "base", base
    if len(d["labels"]) > 5000:
        yield "small", base
        return

    safe, same, evidence = recovery_masks(d, cols)
    yield "all", np.minimum(1, 2 * base)
    yield "description", np.where(safe & same, np.minimum(1, 2 * base), base)
    yield "small", np.where(safe & evidence, np.minimum(1, 2 * base), base)


def recovery_masks(d, cols):
    def col(k):
        return d["x"][:, cols.index(k)]

    safe = (col("conflict_count") == 0) & (col("text.trigrams") < 0.99999)
    same = (col("description.available") > 0) & (col("description.jaccard") == 1)
    numeric = col("numbers.jaccard") == 1
    evidence = (same & (numeric | (col("words.coverage") == 1))) | (
        numeric & (col("codes.longest_shared") >= 5)
    )
    return safe, same, evidence


def diagnose(d, cols):
    before = set(outcomes(d, d["original"], 0.2))
    scores = dict(alternatives(d, cols))
    after = set(outcomes(d, scores["base"], 0.19))
    lost = sorted(before - after)
    restored = set(outcomes(d, scores["small"], 0.19))
    print(
        "old, clean .20, fixed .19, adaptive, recovered",
        len(before),
        len(outcomes(d, d["clean"], 0.2)),
        len(outcomes(d, d["clean"], 0.19)),
        len(after),
        len(restored),
    )
    print(
        "lost, gained, affected products, identical description tokens, penalized, recovered old, new",
        len(lost),
        len(after - before),
        len(np.unique(d["labels"][d["ids"][lost, 0]])),
        sum(d["x"][lost, cols.index("description.jaccard")] == 1),
        sum(scores["base"][lost] != d["clean"][lost]),
        len(restored.intersection(lost)),
        len(restored - before - after),
    )


def report(root, cols):
    for name in ("select", "fresh", "blind", "large"):
        for parts in (15, 5, 1) if name in ("select", "fresh") else (1,):
            totals = {}
            gold = 0
            for i in range(parts):
                d = read(root, name if parts == 1 else f"{name}_{parts}_{i}")
                if name == "blind":
                    diagnose(d, cols)
                gold += d["total"] - d["ignored"]
                for key, s in alternatives(d, cols):
                    tp, fp = counts(d, s, 0.19)[3:]
                    totals.setdefault(key, []).append((tp, fp))
            print(name, parts, gold)
            for key, rows in totals.items():
                tp, fp = np.sum(rows, axis=0)
                print(key, tp, fp, round(100 * tp / (tp + fp), 3), round(100 * tp / gold, 3))
            if parts > 1:
                print("delta", np.subtract(totals["small"], totals["base"]).tolist())


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "report"))
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    if args.mode == "prepare":
        prepare(args.root, cols)
    elif args.mode == "report":
        report(args.root, cols)
