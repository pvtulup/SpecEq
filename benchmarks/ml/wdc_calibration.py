"""Calibrate frozen HNM scores on separate catalogs and verify transfer."""

import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from benchmarks.ml.wdc_no_match import build, card_evidence, logits, models, targets
from benchmarks.ml.wdc_sparse import data, sample, stats, worker_init


def prepare(root):
    groups = data(root, "v2")
    old, labels = sample(groups, 100000, 0.95)
    excluded = set(labels)
    titles = {c["title"].casefold() for c in old}
    cols = json.loads((root / "sparse_columns.json").read_text())
    with Pool(6, initializer=worker_init, initargs=(cols,)) as pool:
        for seed, part in enumerate(("fit", "select", "fresh"), start=401):
            groups = {
                k: g
                for k, g in groups.items()
                if k not in excluded and all(c["title"].casefold() not in titles for c in g)
            }
            cards, ids = sample(groups, 15000, 0.95, seed)
            assert not excluded.intersection(ids)
            excluded.update(ids)
            titles.update(c["title"].casefold() for c in cards)
            d = build(cards, ids, pool, k=5)
            np.savez(root / f"calibration_{part}.npz", **d)
            print(part, len(cards), len(d["ids"]), targets(d).sum(), flush=True)


def read(root, name, ensemble):
    from benchmarks.ml.wdc_search import predict

    path = "reject_v2" if name == "large" else "calibration_" + name
    with np.load(root / (path + ".npz")) as f:
        d = dict(f)
    if name == "large":
        d["x"] = np.load(root / "reject_v2.npy", mmap_mode="r")
    return d, predict(ensemble, d["x"])


def singleton(labels):
    _, index, counts = np.unique(labels, return_inverse=True, return_counts=True)
    return counts[index] == 1


def evidence(n, ids, x, p, columns):
    # All features at inference come from the frozen model or unlabeled catalog.
    card = card_evidence(n, ids, p)
    best = np.zeros(n)
    np.maximum.at(best, ids.ravel(), np.repeat(p, 2))
    competing = np.where(p[:, None] >= best[ids], card[ids, 1], best[ids])

    def col(k):
        return x[:, columns.index(k)]

    signals = np.column_stack(
        [
            logits(p),
            p,
            col("text.trigrams"),
            col("text.length_ratio"),
            col("description.jaccard"),
            col("description.available"),
            col("numbers.jaccard"),
            col("numbers.count_gap").clip(max=4),
            col("brand.exact"),
            col("brand.available"),
            col("codes.longest_shared").clip(max=16),
            col("codes.longest_unshared").clip(max=16),
            col("conflict_count").clip(max=2),
            col("words.coverage"),
            competing.min(axis=1),
            competing.max(axis=1),
        ]
    )
    strongest = np.zeros((n, signals.shape[1] - 2))
    # Pool equally strong proposals without choosing by position.
    for side in (0, 1):
        nodes = ids[:, side]
        keep = p >= best[nodes]
        np.maximum.at(strongest, nodes[keep], signals[keep, 2:])
    return signals, np.column_stack([card, strongest])


def fit(d, p, columns):
    from sklearn.linear_model import LogisticRegression

    pair, cards = evidence(len(d["labels"]), d["ids"], d["x"], p, columns)

    def calibrator(x, y):
        return LogisticRegression(max_iter=500).fit(x, y)

    y = targets(d)
    return (
        calibrator(pair[:, :1], y),
        calibrator(pair, y),
        calibrator(cards, singleton(d["labels"])),
    )


def probabilities(models, n, ids, x, p, columns):
    if not len(ids):
        return np.empty(0), np.empty(0), np.ones(n)
    pair, cards = evidence(n, ids, x, p, columns)
    platt, context, reject = models
    no = reject.predict_proba(cards)[:, 1]
    no[np.bincount(ids.ravel(), minlength=n) == 0] = 1.0
    return platt.predict_proba(pair[:, :1])[:, 1], context.predict_proba(pair)[:, 1], no


def variants(cal, d, p, columns):
    q, r, no = probabilities(cal, len(d["labels"]), d["ids"], d["x"], p, columns)
    # A match cannot be more probable than either card having any match.
    support = 1 - no[d["ids"]].max(axis=1)
    return {
        "raw": p,
        "platt": q,
        "context": r,
        "bounded": np.minimum(r, support),
        "soft": r * np.sqrt(support),
    }, no


def measure(d, p, cut):
    # A node with no incident edge above the cutoff cannot join a group.
    ids = d["ids"]
    active = np.zeros(len(d["labels"]), dtype=bool)
    active[ids[p >= cut]] = True
    keep = active[ids].all(axis=1)
    scores = dict(zip(map(tuple, ids[keep].tolist()), p[keep], strict=True))
    return stats(d["labels"], scores, cut)


def choose(d, values):
    base = measure(d, values["raw"], 0.5)
    floor = base["recall"] + 0.03
    cuts = {"raw": 0.5}
    for name, p in values.items():
        if name == "raw":
            continue
        options = []
        for cut in np.arange(0.01, 0.91, 0.01):
            row = measure(d, p, cut)
            if row["recall"] >= floor:
                options.append((row["precision"], row["recall"], cut))
        if options:
            cuts[name] = float(max(options)[2])
    return cuts


def report(d, values, no, cuts):
    from sklearn.metrics import average_precision_score, log_loss

    y = targets(d)
    alone = singleton(d["labels"])
    print("card no_match AP Brier", average_precision_score(alone, no), np.mean((alone - no) ** 2))
    for name, cut in cuts.items():
        p = values[name]
        r = measure(d, p, cut)
        print(
            name,
            round(cut, 4),
            "P R F1 err",
            *(
                round(100 * t, 3)
                for t in (r["precision"], r["recall"], r["f1"], r["wrong"] / r["singles"])
            ),
            "TP FP wrong exact",
            r["tp"],
            r["fp"],
            r["wrong"],
            r["exact"],
            "AP Brier loss",
            round(average_precision_score(y, p), 5),
            round(np.mean((p - y) ** 2), 6),
            round(log_loss(y, p), 6),
            flush=True,
        )


def transfer(root, ensemble, cal, columns, cuts):
    from collections import defaultdict

    from benchmarks.ml.wdc_no_match import read, show
    from benchmarks.ml.wdc_search import predict

    results = defaultdict(list)
    for rate, d in read(root, "test"):
        p = predict(ensemble, d["x"])
        values, _ = variants(cal, d, p, columns)
        values["standard"] = values["context"]
        for name, cut in cuts.items():
            results[(rate, name)].append(measure(d, values[name], cut))
    for key, rows in results.items():
        show(str(key), rows)


def pool_catalogs(records):
    """Keep graph indices and product identities independent across draws."""
    ids, labels, x = [], [], []
    offset = 0
    for d in records:
        ids.append(d["ids"] + offset)
        labels.append(np.unique(d["labels"], return_inverse=True)[1] + offset)
        offset += len(d["labels"])
        x.append(d["x"])
    return dict(ids=np.vstack(ids), labels=np.concatenate(labels), x=np.vstack(x))


def small(root):
    from collections import defaultdict

    from benchmarks.ml.wdc import listing, load
    from benchmarks.ml.wdc_no_match import pools
    from benchmarks.ml.wdc_no_match import read as draws
    from benchmarks.ml.wdc_search import predict

    columns = json.loads((root / "sparse_columns.json").read_text())
    ensemble = models(root, "hard")
    d = pool_catalogs(d for _, d in draws(root, "cal"))
    cal = fit(d, predict(ensemble, d["x"]), columns)
    # Different listings for the same calibration entities, never test entities.
    keys = pools(root)[1]
    pool = defaultdict(list)
    seen = set()
    for r in load(root)[1]:
        for side in ("left", "right"):
            cid = r["cluster_id_" + side]
            key = r["id_" + side]
            if cid in keys and key not in seen:
                pool[cid].append(listing(r, side, "cards"))
                seen.add(key)
    assert pool.keys() == keys.keys()
    with Pool(6, initializer=worker_init, initargs=(columns,)) as workers:
        val = pool_catalogs(
            build(*sample(pool, len(pool), ratio, seed), workers)
            for ratio in (0.9, 0.95, 0.99)
            for seed in range(5)
        )
    values, no = variants(cal, val, predict(ensemble, val["x"]), columns)
    cuts = choose(val, values)
    report(val, values, no, cuts)
    transfer(root, ensemble, cal, columns, cuts)


def run(root, final):
    ensemble = models(root, "hard")
    columns = json.loads((root / "sparse_columns.json").read_text())
    cal = fit(*read(root, "fit", ensemble), columns)
    d, p = read(root, "select", ensemble)
    values, no = variants(cal, d, p, columns)
    cuts = choose(d, values)
    cuts["standard"] = 0.5
    values["standard"] = values["context"]
    print("selection", cuts, flush=True)
    report(d, values, no, cuts)
    if final:
        for name in ("fresh", "large"):
            print(name, flush=True)
            d, p = read(root, name, ensemble)
            values, no = variants(cal, d, p, columns)
            values["standard"] = values["context"]
            report(d, values, no, cuts)
        transfer(root, ensemble, cal, columns, cuts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "select", "final", "small"))
    args = cli.parse_args()
    if args.mode == "small":
        small(args.root)
    elif args.mode == "prepare":
        prepare(args.root)
    else:
        run(args.root, args.mode == "final")
