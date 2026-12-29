"""Size and competitor density ablation on unseen WDC v2 records."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from benchmarks.ml import wdc_calibration as c
from benchmarks.ml.wdc import load
from benchmarks.ml.wdc_adaptive import ambiguity, counts, policies, read
from benchmarks.ml.wdc_no_match import build, models
from benchmarks.ml.wdc_residual import features
from benchmarks.ml.wdc_search import predict
from benchmarks.ml.wdc_small_recall import fit_clean, recovery_masks
from benchmarks.ml.wdc_sparse import worker_init


def unseen(root):
    titles = {r["title_" + s].casefold() for r in load(root)[0] for s in ("left", "right")}
    used = set()
    ids = set()
    groups = defaultdict(list)
    with gzip.open(root / "v2sample.gz") as stream:
        for i in range(750000):
            r = json.loads(next(stream))
            k = r["cluster_id"]
            title = (r["title"] or "").strip()
            if i < 400000:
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
    return {k: g for k, g in groups.items() if len(g) <= 5}


SIZES = (2500, 4500, 5001, 5500, 8000, 16000)


def draws(groups):
    rng = np.random.default_rng(907)

    def prefix(k):
        return tuple(groups[k][0]["title"].casefold().split()[:2])

    freq = Counter(prefix(k) for k in groups)
    singles = [k for k, g in groups.items() if len(g) == 1]
    multi = [k for k, g in groups.items() if len(g) > 1]
    rng.shuffle(singles)
    rng.shuffle(multi)
    # Reserve an unstratified sample first, then concentrate frequent title prefixes.
    used = set()
    for mode in ("random", "crowded"):
        if mode == "crowded":
            singles.sort(key=lambda k: freq[prefix(k)], reverse=True)
            singles = singles[: sum(SIZES)]
            rng.shuffle(singles)
        for size in SIZES:
            rows = []
            for _ in range(round(size * 0.04)):
                k = multi.pop()
                for j in rng.permutation(len(groups[k]))[:2]:
                    rows.append((k, groups[k][j]))
            while len(rows) < size:
                k = singles.pop()
                rows.append((k, groups[k][0]))
            # Last two cards are singletons for a controlled boundary comparison.
            initial = rows[:-2]
            rng.shuffle(initial)
            rows = initial + rows[-2:]
            labels = [k for k, _ in rows]
            assert not used.intersection(labels)
            used.update(labels)
            for n in (4999, 5000, 5001) if size == 5001 else (size,):
                yield f"{mode}_{n}", [card for _, card in rows[:n]], labels[:n]


def prepare(root, cols, sampler=draws):
    from catboost import CatBoostClassifier

    paths = [root / f"density_{i}.cbm" for i in range(3)]
    if all(p.exists() for p in paths):
        ensemble = models(root, "hard")
        model = [CatBoostClassifier().load_model(str(p)) for p in paths]
        d, p = c.read(root, "select", ensemble)
        np.testing.assert_allclose(
            predict(model, features(d, p, cols)), read(root, "select")["clean"], atol=1e-10
        )
    else:
        ensemble, model = fit_clean(root, cols)
    groups = unseen(root)
    with Pool(6, initializer=worker_init, initargs=(cols,)) as pool:
        for name, cards, labels in sampler(groups):
            d = build(cards, labels, pool, k=5)
            p = predict(ensemble, d["x"])
            clean = predict(model, features(d, p, cols))
            np.savez(root / f"calibration_{name}.npz", **d)
            np.save(root / f"mixed_{name}.npy", ambiguity(cards, labels))
            np.savez(root / f"adaptive_{name}.npz", clean=clean)
            print(name, len(cards), len(p), flush=True)


def fade(x, lo, hi):
    t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return (1 - t) ** 2 * (1 + 2 * t)


def variants(d, cols):
    base = next(s for key, s in policies(d, cols, "clean") if key == "variant")
    safe, _, evidence = recovery_masks(d, cols)
    n = len(d["labels"])
    close = d["x"][:, cols.index("text.trigrams")] >= 0.5
    degree = np.bincount(d["ids"][close].ravel(), minlength=n)
    density = float(np.mean(degree >= 2))
    size = fade(n, 3000, 10000)
    sparse = fade(density, 0.05, 0.20)
    factors = {"step": float(n <= 5000), "size": size, "density": sparse, "both": size * sparse}
    return density, {
        key: np.where(safe & evidence, np.minimum(1, base * (1 + factor)), base)
        for key, factor in factors.items()
    }


def report(root, cols):
    from benchmarks.ml.wdc_residual import outcomes

    for mode in ("random", "crowded"):
        summary = defaultdict(Counter)
        previous = {}
        for size in (2500, 4500, 4999, 5000, 5001, 5500, 8000, 16000):
            d = read(root, f"{mode}_{size}")
            density, scores = variants(d, cols)
            row = []
            for key, s in scores.items():
                _, _, _, tp, fp = counts(d, s, 0.19)
                row.append((tp, fp))
                if size not in (4999, 5000):
                    full = counts(d, s, 0.19, False)
                    summary[key].update(
                        tp=tp,
                        fp=fp,
                        total=d["total"] - d["ignored"],
                        raw_tp=full[3],
                        raw_fp=full[4],
                        raw_total=d["total"],
                    )
                if size in (4999, 5000, 5001):
                    pairs = set(map(tuple, d["ids"][outcomes(d, s, 0.19)].tolist()))
                    if size > 4999:
                        print(key, len(previous[key] - pairs), len(pairs - previous[key]), end="  ")
                    previous[key] = pairs
            print(mode, size, round(density, 4), d["total"] - d["ignored"], row)
        for key, r in summary.items():
            print(mode, key, dict(r))
    for name in ("blind", "fresh", "large"):
        d = read(root, name)
        density, scores = variants(d, cols)
        print(name, density, [counts(d, s, 0.19)[3:] for s in scores.values()])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "report"))
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    (prepare if args.mode == "prepare" else report)(args.root, cols)
