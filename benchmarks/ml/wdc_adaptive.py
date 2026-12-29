"""Audit ambiguous WDC pairs and compare local thresholds on the same graphs."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from benchmarks.ml import wdc_calibration as c
from benchmarks.ml.wdc_no_match import models, targets
from benchmarks.ml.wdc_residual import catalogs, features, outcomes, weights
from benchmarks.ml.wdc_search import predict, train


def ambiguity(cards, labels):
    keys = {}
    owners = {}
    mixed = set()
    ids = []
    for card, label in zip(cards, labels, strict=True):
        key = tuple(card[k].casefold() for k in ("title", "brand", "description"))
        i = keys.setdefault(key, len(keys))
        if owners.setdefault(i, label) != label:
            mixed.add(i)
        ids.append(i)
    return np.array([i if i in mixed else -1 for i in ids])


def excluded(groups, ids):
    a, b = groups[ids].T
    return (a >= 0) & (a == b)


def cache(root, cols):
    for name, _, cards, labels in catalogs(root):
        groups = ambiguity(cards, labels)
        np.save(root / f"mixed_{name}.npy", groups)
        path = "reject_v2" if name == "large" else "calibration_" + name
        with np.load(root / (path + ".npz")) as f:
            np.testing.assert_array_equal(labels, f["labels"])
            skip = excluded(groups, f["ids"])
            print(name, len(cards), skip.sum(), targets(f)[skip].sum(), flush=True)
    ensemble = models(root, "hard")
    cal = c.fit(*c.read(root, "fit", ensemble), cols)
    d, p = c.read(root, "mine", ensemble)
    x = features(d, p, cols)
    w = weights(d, c.variants(cal, d, p, cols)[0]["context"])
    y = targets(d)
    skip = excluded(np.load(root / "mixed_mine.npy"), d["ids"])
    runs = {}
    for name in ("original", "clean"):
        keep = ~skip if name == "clean" else slice(None)
        runs[name] = train(x[keep], y[keep], w[keep], depth=5, iterations=100, seeds=(11, 23, 37))
        print("trained", name, flush=True)
    del d, x
    for name in ("select", "large", "fresh", "blind"):
        d, p = c.read(root, name, ensemble)
        x = features(d, p, cols)
        scores = {k: predict(model, x) for k, model in runs.items()}
        scores["context"] = c.variants(cal, d, p, cols)[0]["context"]
        np.savez(root / f"adaptive_{name}.npz", **scores)
        print(name, flush=True)
        del x, d


def read(root, name):
    path = "reject_v2" if name == "large" else "calibration_" + name
    with np.load(root / (path + ".npz")) as f:
        d = {k: f[k] for k in ("labels", "ids")}
        d["x"] = np.load(root / "reject_v2.npy", mmap_mode="r") if name == "large" else f["x"]
    with np.load(root / f"adaptive_{name}.npz") as f:
        d.update(dict(f))
    groups = np.load(root / f"mixed_{name}.npy")
    d["skip"] = excluded(groups, d["ids"])
    d["y"] = targets(d)

    def pairs(keys):
        return sum(n * (n - 1) // 2 for n in Counter(keys).values())

    d["total"] = pairs(d["labels"])
    d["ignored"] = pairs((g, k) for g, k in zip(groups, d["labels"], strict=True) if g >= 0)
    return d


def audit(d, cols):
    before = outcomes(d, d["context"], 0.73)
    after = outcomes(d, d["original"], 0.2)
    idx = np.setdiff1d(after, before)
    idx = idx[d["y"][idx] == 0]

    def col(k):
        return d["x"][idx, cols.index(k)]

    print("new", len(idx))
    for k, m in {
        "ambiguous": d["skip"][idx],
        "same title": col("text.trigrams") >= 0.99999,
        "conflict": col("conflict_count") > 0,
        "unshared": col("codes.longest_unshared") > 0,
        "weak context": d["context"][idx] < 0.3,
        "below": d["original"][idx] < 0.2,
        "both single": c.singleton(d["labels"])[d["ids"][idx]].all(axis=1),
        "weak HNM": d["original"][idx] < 0.4,
    }.items():
        print(k, m.sum(), (m & ~d["skip"][idx]).sum())
    for k in ("description.available", "codes.longest_unshared", "conflict_count"):
        print(k, ((col("text.trigrams") >= 0.99999) & (col(k) > 0) & ~d["skip"][idx]).sum())
    print("ignored gold", d["ignored"], "of", d["total"])


def counts(d, s, cut, clean=True):
    keep = s >= cut
    active = np.zeros(len(d["labels"]), dtype=bool)
    active[d["ids"][keep]] = True
    rows = np.flatnonzero(active[d["ids"]].all(axis=1))
    idx = rows[outcomes({"labels": d["labels"], "ids": d["ids"][rows]}, s[rows], cut)]
    total = d["total"]
    if clean:
        idx = idx[~d["skip"][idx]]
        total -= d["ignored"]
    tp = int(d["y"][idx].sum())
    return tp / max(1, len(idx)), tp / total, 2 * tp / (len(idx) + total), tp, len(idx) - tp


def policies(d, cols, model):
    s = d[model]
    yield "fixed", s

    # Same title but conflicting secondary evidence can signal a variant.
    def col(k):
        return d["x"][:, cols.index(k)]

    variant = (col("text.trigrams") >= 0.99999) & (
        (col("codes.longest_unshared") > 0) | (col("conflict_count") > 0)
    )
    yield "variant", s / (1 + variant)
    # Lower the score for edges contradicted by the first stage or a closer rival.
    yield "context", s / (1 + (d["context"] < 0.3))
    ids = d["ids"]
    best = np.zeros(len(d["labels"]))
    np.maximum.at(best, ids.ravel(), np.repeat(s, 2))
    yield "rival", s / (1 + (best[ids].max(axis=1) > s + 0.1))
    yield "conflict", s / (1 + (d["x"][:, cols.index("conflict_count")] > 0))


def run(root, cols):
    cuts = {}
    for name in ("select", "large", "fresh", "blind"):
        d = read(root, name)
        print(name, d["total"], d["ignored"], flush=True)
        for model in ("original", "clean"):
            for key, s in policies(d, cols, model):
                if model == "clean":
                    print("anchored", key, *[round(x, 5) for x in counts(d, s, 0.2)], flush=True)
                if name == "select":
                    floor = counts(d, d["original"], 0.2)[1]
                    options = []
                    for cut in np.arange(2, 51) / 100:
                        p, r, *_ = counts(d, s, cut)
                        if r >= floor:
                            options.append((p, r, cut))
                    if options:
                        cuts[model, key] = max(options)[2]
                if (model, key) not in cuts:
                    continue
                cut = cuts[model, key]
                if model == "clean" and key == "variant":
                    print("unfiltered", key, cut, counts(d, s, cut, False))
                print(model, key, cut, *[round(x, 5) for x in counts(d, s, cut)], flush=True)
            print(
                model,
                "at .20",
                counts(d, d[model], 0.2),
                counts(d, d[model], 0.2, False),
                flush=True,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("cache", "audit", "run"))
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    if args.mode == "cache":
        cache(args.root, cols)
    elif args.mode == "audit":
        audit(read(args.root, "large"), cols)
    elif args.mode == "run":
        run(args.root, cols)
