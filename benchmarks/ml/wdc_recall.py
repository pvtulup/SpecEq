"""Attribute missed pairs once and measure the net effect of Average Linkage."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from benchmarks.ml.wdc_adaptive import read
from benchmarks.ml.wdc_density import SIZES
from benchmarks.ml.wdc_local import scores
from benchmarks.ml.wdc_residual import outcomes


def breakdown(d, s, cut=0.19):
    gold = d["total"] - d["ignored"]
    y = (d["y"] == 1) & ~d["skip"]
    neg = (d["y"] == 0) & ~d["skip"]
    direct = s >= cut
    grouped = np.zeros(len(s), dtype=bool)
    grouped[outcomes(d, s, cut)] = True
    result = Counter(
        gold=gold,
        retrieved=y.sum(),
        direct=(y & direct).sum(),
        missed=gold - y.sum(),
        rejected=(y & ~direct & ~grouped).sum(),
        split=(y & direct & ~grouped).sum(),
        rescued=(y & ~direct & grouped).sum(),
        tp=(y & grouped).sum(),
        fp=(neg & grouped).sum(),
        direct_fp=(neg & direct).sum(),
        fp_removed=(neg & direct & ~grouped).sum(),
        fp_added=(neg & ~direct & grouped).sum(),
    )
    assert gold == sum(result[k] for k in ("missed", "rejected", "split", "tp"))
    assert result["tp"] == result["direct"] - result["split"] + result["rescued"]
    return result


SETS = {
    "stress": ["large"],
    "density": [f"{mode}_{size}" for mode in ("random", "crowded") for size in SIZES],
    "recent": ["local_5000", "local_20000"],
    "earlier": ["fresh", "blind"],
}


def report(root, cols):
    for name, parts in SETS.items():
        total = Counter()
        bins = np.zeros((2, 6), int)
        for part in parts:
            d = read(root, part)
            s = scores(d, cols, "adaptive")
            total.update(breakdown(d, s))
            y = (d["y"] == 1) & ~d["skip"]
            total.update(
                promoted=(y & (s >= 0.19) & (d["clean"] < 0.19)).sum(),
                demoted=(y & (s < 0.19) & (d["clean"] >= 0.19)).sum(),
            )
            for y in (0, 1):
                mask = (d["y"] == y) & ~d["skip"] & (s < 0.19)
                bins[y] += np.histogram(s[mask], bins=[0, 0.001, 0.01, 0.05, 0.1, 0.15, 0.19])[0]
        print(name, json.dumps(total, default=int), bins.tolist(), flush=True)


def penalize_rivals(n, ids, s):
    best = np.zeros(n)
    np.maximum.at(best, ids.ravel(), np.repeat(s, 2))
    rival = best[ids].max(axis=1)
    return s * (1 - 0.25 * np.clip((rival - s - 0.1) / 0.4, 0.0, 1.0))


def proposals(d, cols, s):
    yield "baseline", s

    def col(k):
        return d["x"][:, cols.index(k)]

    ids = d["ids"]
    n = len(d["labels"])
    strong = s >= 0.02
    degree = np.bincount(ids[strong].ravel(), minlength=n)
    isolated = (degree[ids].max(axis=1) == 1) & strong
    support = (
        (col("codes.longest_shared") >= 5)
        & (col("conflict_count") == 0)
        & (col("text.trigrams") < 0.99999)
    )
    guarded = penalize_rivals(n, ids, s)
    mask = isolated & support
    yield "guarded", guarded
    yield "code", np.where(mask, np.minimum(1, 2 * s), s)
    yield "code_guard", np.where(mask, np.minimum(1, 2 * s), guarded)


def compare(root, cols):
    from collections import defaultdict

    from benchmarks.ml.wdc_adaptive import counts

    for name, parts in {"select": ["select"], **SETS}.items():
        total = defaultdict(Counter)
        for part in parts:
            d = read(root, part)
            s = scores(d, cols, "adaptive")
            for key, proposal in proposals(d, cols, s):
                tp, fp = counts(d, proposal, 0.19)[3:]
                total[key].update(tp=tp, fp=fp)
        print(name, {k: list(v.values()) for k, v in total.items()}, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--compare", action="store_true")
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    (compare if args.compare else report)(args.root, cols)
