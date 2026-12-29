"""Paired HNM and HPM error audit on the frozen top-five candidates."""

import argparse
import json
from pathlib import Path

import numpy as np

from benchmarks.ml.wdc_adaptive import ambiguity, excluded
from benchmarks.ml.wdc_fresh import SIZES
from benchmarks.ml.wdc_local import scores
from benchmarks.ml.wdc_match import load_matcher
from benchmarks.ml.wdc_no_match import targets
from benchmarks.ml.wdc_recall import penalize_rivals
from benchmarks.ml.wdc_residual import features, outcomes
from benchmarks.ml.wdc_search import predict


def cache(root, names=SIZES):
    from catboost import CatBoostClassifier

    (first, hpm), cols = load_matcher(root)
    hnm = [CatBoostClassifier().load_model(str(root / f"density_{i}.cbm")) for i in range(3)]
    for name in names:
        labels, cards = map(
            list,
            zip(*json.loads((root / f"fresh_{name}.json").read_text(encoding="utf8")), strict=True),
        )
        labels = np.array(labels)
        with np.load(root / f"reference_{name}.npz") as f:
            d = dict(f, labels=labels)
        x = features(d, predict(first, d["x"]), cols)

        def run(model, d=d, x=x):
            return scores(dict(d, clean=predict(model, x)), cols, "adaptive")

        np.savez(
            root / f"precision_{name}.npz",
            hnm=run(hnm),
            hpm=run(hpm),
            y=targets(d),
            skip=excluded(ambiguity(cards, labels), d["ids"]),
            labels=labels,
        )


def read_part(root, name):
    with np.load(root / f"precision_{name}.npz") as a, np.load(root / f"reference_{name}.npz") as b:
        d = dict(a, **dict(b))
    d["base"] = penalize_rivals(len(d["labels"]), d["ids"], d["hpm"])
    return d


def accepted(d, s, cut=0.24):
    ids = d["ids"]
    active = np.zeros(len(d["labels"]), bool)
    active[ids[s >= cut]] = True
    rows = np.flatnonzero(active[ids].all(axis=1))
    idx = rows[outcomes(dict(ids=ids[rows], labels=d["labels"]), s[rows], cut)]
    return idx[~d["skip"][idx]]


def audit(root, cols):
    for name in SIZES:
        d = read_part(root, name)

        def get(s, cut=0.24, d=d):
            idx = accepted(d, s, cut)
            return [set(idx[d["y"][idx] == y]) for y in (1, 0)]

        a = get(d["hnm"], 0.19)
        b = get(d["base"])
        print(
            name,
            "old,new,added,removed",
            [(len(x), len(y), len(y - x), len(x - y)) for x, y in zip(a, b, strict=True)],
        )
        print("raw HPM .19/.24", *[list(map(len, get(d["hpm"], t))) for t in (0.19, 0.24)])
        for k, idx in enumerate([b[0] - a[0], b[1] - a[1]]):
            i = sorted(idx)
            if not i:
                continue
            print(
                k,
                "scores",
                np.round(np.quantile(d["base"][i], [0, 0.5, 1]), 3),
                "cards",
                len(np.unique(d["ids"][i])),
            )
            for key in [
                "text.trigrams",
                "numbers.jaccard",
                "description.jaccard",
                "codes.longest_shared",
                "codes.longest_unshared",
                "brand.exact",
                "conflict_count",
                "words.coverage",
            ]:
                v = d["x"][i, cols.index(key)]
                print(key, int((v == 1).sum()), int((v > 0).sum()), round(float(v.mean()), 2))


def adjust(d, cols):
    """Discount weak title evidence supported by a reused description."""
    ids = d["ids"]
    n = len(d["labels"])
    s = d["base"]

    def col(k):
        return d["x"][:, cols.index(k)]

    shared = np.flatnonzero((col("description.jaccard") == 1) & (col("description.available") > 0))

    def busiest(rows):
        a, b = ids[rows].T
        degree = np.bincount(ids[rows].ravel(), minlength=n)
        return np.maximum(degree[a], degree[b])

    risk = shared[
        (busiest(shared) >= 2)
        & (col("text.trigrams")[shared] < 0.7)
        & (col("codes.longest_shared")[shared] < 5)
    ]
    active = np.flatnonzero(s >= 0.02)
    clear = (col("conflict_count")[active] == 0) & (col("detail.context_conflicts")[active] == 0)
    boost = active[(busiest(active) == 1) & clear]
    result = s.copy()
    result[boost] = np.minimum(1, s[boost] * 1.1)
    result[risk] = s[risk] * 0.5
    return result


def alternatives(d, cols):
    yield "base", d["base"]
    yield "adjusted", adjust(d, cols)


def compare(root, cols):
    from time import perf_counter

    from benchmarks.ml.wdc_adaptive import read
    from benchmarks.ml.wdc_recall import SETS

    for name, names in {
        "select": ["select"],
        **{k: SETS[k] for k in ("stress", "density", "recent")},
        "new": SIZES,
        "verification": VERIFY,
    }.items():
        totals = np.zeros((2, 2), dtype=int)
        raw = np.zeros((2, 2), dtype=int)
        for part in names:
            if name in ("new", "verification"):
                d = read_part(root, part)
            else:
                d = read(root, part)
                with np.load(root / f"positive_0_{part}.npz") as f:
                    d["base"] = penalize_rivals(len(d["labels"]), d["ids"], f["hpm"])
            for i, (_, s) in enumerate(alternatives(d, cols)):
                idx = accepted(d, s)
                tp = d["y"][idx].sum()
                totals[i] += (tp, len(idx) - tp)
                if name in ("new", "verification"):
                    idx = accepted(dict(d, skip=np.zeros_like(d["skip"])), s)
                    tp = d["y"][idx].sum()
                    raw[i] += (tp, len(idx) - tp)
            if name in ("stress", "new", "verification"):
                times = []
                for _ in range(11):
                    t = perf_counter()
                    adjust(d, cols)
                    times.append(1000 * (perf_counter() - t))
                print(part, len(d["ids"]), round(np.median(times[1:]), 3), "ms")
        print(
            name, totals.tolist(), "raw", raw.tolist() if raw.any() else "not measured", flush=True
        )


VERIFY = {"verify": 10000, "verify_crowded": 15000}


def verify(root):
    from benchmarks.ml.wdc_fresh import evaluate, prepare

    prepare(root, start=1350000, stop=1500000, sizes=VERIFY, rate=0.015)
    evaluate(root, False, sizes=VERIFY)
    cache(root, VERIFY)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("audit", "verify", "compare"))
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    if args.mode == "audit":
        cache(args.root)
        audit(args.root, cols)
    elif args.mode == "compare":
        compare(args.root, cols)
    elif args.mode == "verify":
        verify(args.root)
