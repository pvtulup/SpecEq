"""Compare per-card crowding with the catalog-level recovery threshold."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from benchmarks.ml.wdc_adaptive import counts, policies, read
from benchmarks.ml.wdc_density import SIZES, draws, fade, prepare
from benchmarks.ml.wdc_residual import outcomes
from benchmarks.ml.wdc_small_recall import recovery_masks


def scores(d, cols, mode):
    base = next(s for key, s in policies(d, cols, "clean") if key == "variant")
    safe, _, evidence = recovery_masks(d, cols)
    n = len(d["labels"])
    ids = d["ids"]
    close = d["x"][:, cols.index("text.trigrams")] >= 0.5
    degree = np.bincount(ids[close].ravel(), minlength=n)
    global_factor = fade(float(np.mean(degree >= 2)), 0.05, 0.20)
    eligible = safe & evidence
    # Compute endpoint crowding only on edges that can receive a boost.
    rows = np.flatnonzero(eligible)
    factor = global_factor
    if mode != "global":
        left, right = ids.T
        rivals = np.maximum(degree[left], degree[right]) - close
        local = 1 / (1 + rivals[rows])
        if mode == "adaptive":
            factor = np.maximum(local, global_factor)
            if global_factor < 1:
                penalty = 1 - 0.025 * (1 - global_factor) * np.minimum(
                    4, np.arange(degree.max(initial=0) + 1)
                )
                base *= penalty[rivals]
        elif mode == "competitive":
            # A much stronger proposal for either endpoint is evidence against this edge.
            best = np.zeros(n)
            np.maximum.at(best, ids.ravel(), np.repeat(base, 2))
            left, right = ids.T
            rival = np.maximum(best[left], best[right])
            base *= 1 - 0.5 * np.clip((rival - base - 0.10) / 0.40, 0.0, 1.0)
            factor = local
        elif mode == "local":
            factor = local
        else:
            raise ValueError(mode)
    base[rows] = np.minimum(1, base[rows] * (1 + factor))
    return base


MODES = ("global", "local", "competitive", "adaptive")


def evaluate(root, cols, names):
    totals = {k: Counter() for k in MODES}
    for name in names:
        d = read(root, name)
        line = []
        for mode in MODES:
            s = scores(d, cols, mode)
            tp, fp = counts(d, s, 0.19)[3:]
            raw = counts(d, s, 0.19, False)
            totals[mode].update(
                tp=tp,
                fp=fp,
                total=d["total"] - d["ignored"],
                raw_tp=raw[3],
                raw_fp=raw[4],
                raw_total=d["total"],
            )
            line.append((tp, fp))
        print(name, line, flush=True)
    for k, r in totals.items():
        tp, fp = r["tp"], r["fp"]
        print(
            k,
            dict(r),
            np.round(
                100 * np.array([tp / (tp + fp), tp / r["total"], 2 * tp / (tp + fp + r["total"])]),
                3,
            ),
        )


def holdout(groups):
    used, titles = set(), set()
    for _, cards, labels in draws(groups):
        used.update(labels)
        titles.update(card["title"].casefold() for card in cards)
    free = {
        k: g
        for k, g in groups.items()
        if k not in used and all(x["title"].casefold() not in titles for x in g)
    }
    multi = [k for k, g in free.items() if len(g) >= 2]
    single = [k for k, g in free.items() if len(g) == 1]
    print("available", len(multi), len(single))
    rng = np.random.default_rng(1281)
    rng.shuffle(multi)
    rng.shuffle(single)
    total = min(500, len(multi))
    for size, num in ((5000, total // 5), (20000, total - total // 5)):
        rows = []
        for _ in range(num):
            k = multi.pop()
            rows.extend((k, x) for x in free[k][:2])
        while len(rows) < size:
            k = single.pop()
            rows.append((k, free[k][0]))
        rng.shuffle(rows)
        labels, cards = map(list, zip(*rows, strict=True))
        yield f"local_{size}", cards, labels


def benchmark(root, cols):
    for name in ("blind", "crowded_16000", "large"):
        d = read(root, name)
        runs = ("global", "adaptive")
        timing = {mode: [[], []] for mode in runs}
        for rep in range(10):
            for mode in runs[:: (-1 if rep % 2 else 1)]:
                t = perf_counter()
                s = scores(d, cols, mode)
                middle = perf_counter()
                outcomes(d, s, 0.19)
                end = perf_counter()
                if rep:
                    timing[mode][0].append(1000 * (middle - t))
                    timing[mode][1].append(1000 * (end - t))
        for mode, values in timing.items():
            print(
                name,
                len(d["ids"]),
                mode,
                np.round(np.percentile(values, [25, 50, 75], axis=1), 3),
                flush=True,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("task", choices=("check", "compare", "prepare", "test", "bench"))
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    if args.task == "check":
        evaluate(args.root, cols, ["select", "fresh", "blind", "large"])
    elif args.task == "compare":
        evaluate(
            args.root, cols, [f"{mode}_{size}" for mode in ("random", "crowded") for size in SIZES]
        )
    elif args.task == "prepare":
        prepare(args.root, cols, holdout)
    elif args.task == "test":
        evaluate(args.root, cols, ["local_5000", "local_20000"])
    elif args.task == "bench":
        benchmark(args.root, cols)
