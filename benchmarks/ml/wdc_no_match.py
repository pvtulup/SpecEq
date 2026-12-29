"""Sparse-catalog training, pair calibration and explicit singleton rejection."""

import argparse
import json
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from benchmarks.ml.wdc import listing, load
from benchmarks.ml.wdc_sparse import chunk, sample, stats, worker_init


def pools(root):
    train, _, test = load(root)

    def collect(rows):
        result = defaultdict(list)
        seen = set()
        for row in rows:
            for side in ("left", "right"):
                key = row["id_" + side]
                if key not in seen:
                    result[row["cluster_id_" + side]].append(listing(row, side, "cards"))
                    seen.add(key)
        return result

    groups = collect(train)
    keys = np.random.default_rng(42).permutation(sorted(groups))
    return {k: groups[k] for k in keys[:350]}, {k: groups[k] for k in keys[350:]}, collect(test)


def draw(groups, ratio, seed):
    rng = np.random.default_rng(seed)
    # Pairs dominate; keep occasional larger groups for the linkage step.
    reduced = {
        k: [g[i] for i in rng.permutation(len(g))[: 2 + int(rng.random() < 0.25)]]
        for k, g in groups.items()
    }
    return sample(reduced, len(groups), ratio, seed)


def build(cards, labels, pool, k=32):
    from benchmarks.ml.catalog_context import CatalogContext
    from benchmarks.ml.wdc_groups import augment

    index = CatalogContext([c["title"] for c in cards])
    ids = sorted({(min(i, j), max(i, j)) for i, row in enumerate(index.top) for j in list(row)[:k]})
    args = [[(cards[i], cards[j]) for i, j in ids[s : s + 128]] for s in range(0, len(ids), 128)]
    x = np.vstack(pool.map(chunk, args, chunksize=1))
    titles = [(c["title"], c["description"]) for c in cards]
    features = augment(x, titles, ids, index)
    counts = Counter(labels)

    def hard(i, j):
        return counts[labels[i]] == 1 and index.top[i].get(j, 0) == next(
            iter(index.top[i].values()), -1
        )

    mined = np.array([hard(i, j) or hard(j, i) for i, j in ids])
    return dict(x=features, ids=np.asarray(ids), labels=np.asarray(labels), mined=mined)


def prepare(root):
    groups = pools(root)
    cols = json.loads((root / "sparse_columns.json").read_text())
    with Pool(6, initializer=worker_init, initargs=(cols,)) as pool:
        for part, g, runs in zip(("train", "cal", "test"), groups, (7, 8, 5), strict=True):
            for rate in (90, 95, 99):
                for seed in range(42, 42 + runs):
                    cards, labels = (
                        sample(g, len(g), rate / 100, seed)
                        if part == "test"
                        else draw(g, rate / 100, seed)
                    )
                    data = build(cards, labels, pool)
                    np.savez(root / f"reject_{part}_{rate}_{seed}.npz", **data)
                print(part, rate, runs, flush=True)


def read(root, part):
    for rate in (90, 95, 99):
        for seed in range(42, 42 + {"train": 7, "cal": 8, "test": 5}[part]):
            with np.load(root / f"reject_{part}_{rate}_{seed}.npz") as f:
                yield rate, dict(f)


def targets(d):
    i, j = d["ids"].T
    return (d["labels"][i] == d["labels"][j]).astype(int)


def fit_models(root):
    from benchmarks.ml.wdc_search import train

    records = [d for _, d in read(root, "train")]
    x = np.vstack([d["x"] for d in records])
    y = np.concatenate([targets(d) for d in records])
    hard = np.concatenate([d["mined"] for d in records])
    assert not y[hard].any()
    print("train", len(x), "positives", y.sum(), "mined", hard.sum(), flush=True)
    for name, w in (("plain", None), ("hard", 1.0 + hard)):
        ensemble = train(x, y, w, seeds=(11, 23, 37, 53, 71))
        for i, model in enumerate(ensemble):
            model.save_model(str(root / f"reject_{name}_{i}.cbm"))
        print(name, "saved", flush=True)


def models(root, name):
    from catboost import CatBoostClassifier

    prefix = "sparse" if name == "old" else "reject_" + name
    return [CatBoostClassifier().load_model(str(root / f"{prefix}_{i}.cbm")) for i in range(5)]


def logits(p):
    p = np.clip(p, 1e-7, 1 - 1e-7)
    return np.log(p / (1 - p))


def card_evidence(n, ids, p):
    # Top two distinct edges per endpoint, counting ties as two candidates.
    nodes = ids.ravel()
    values = np.repeat(p, 2)
    order = np.lexsort((-values, nodes))
    sorted_nodes = nodes[order]
    first = (
        np.flatnonzero(np.r_[True, sorted_nodes[1:] != sorted_nodes[:-1]])
        if len(order)
        else np.array([], dtype=int)
    )
    top = np.zeros((n, 2))
    top[sorted_nodes[first], 0] = values[order[first]]
    second = first[np.diff(np.r_[first, len(order)]) >= 2] + 1
    top[sorted_nodes[second], 1] = values[order[second]]
    return np.column_stack([logits(top[:, 0]), top[:, 1], top[:, 0] - top[:, 1]])


def calibrate(records):
    from sklearn.linear_model import LogisticRegression

    pair = LogisticRegression().fit(
        np.concatenate([logits(p) for d, p in records])[:, None],
        np.concatenate([targets(d) for d, p in records]),
    )
    features = []
    singleton = []
    for d, p in records:
        counts = Counter(d["labels"])
        singleton.extend(counts[k] == 1 for k in d["labels"])
        features.append(card_evidence(len(d["labels"]), d["ids"], p))
    card = LogisticRegression().fit(np.vstack(features), singleton)
    return pair, card


def probabilities(cal, n_cards, ids, p):
    """Return pair match and per-card no_match probabilities without labels."""
    if not len(p):
        return np.empty(0), np.ones(n_cards)
    pair, card = cal
    adjusted = pair.predict_proba(logits(p)[:, None])[:, 1]
    features = card_evidence(n_cards, ids, p)
    no_match = card.predict_proba(features)[:, 1]
    no_match[np.bincount(ids.ravel(), minlength=n_cards) == 0] = 1
    return adjusted, no_match


def cap_mass(p, budget):
    """Only lower odds when the expected count exceeds a supplied planning prior."""
    from scipy.special import expit

    if budget < 0:
        raise ValueError("budget must be non-negative")
    if p.sum() <= budget:
        return p
    if not budget:
        return np.zeros_like(p)
    raw = logits(p)
    low, high = -60.0, 0.0
    for _ in range(32):
        mid = (low + high) / 2
        if expit(raw + mid).sum() > budget:
            high = mid
        else:
            low = mid
    return expit(raw + low)


def conservative(q, no_match, duplicate_share=0.05):
    # Reference scenario: 95 singletons and five two-card products per 105 cards.
    if not 0 <= duplicate_share <= 1:
        raise ValueError("duplicate_share must be between zero and one")
    expected = len(no_match) * duplicate_share / (1 + duplicate_share)
    return cap_mass(q, expected), 1 - cap_mass(1 - no_match, 2 * expected)


def decisions(d, p, cut, no_match=None):
    ids = d["ids"]
    if no_match is not None:
        keep = (no_match[ids] < 0.5).all(axis=1)
        ids, p = ids[keep], p[keep]
    return stats(d["labels"], dict(zip(map(tuple, ids.tolist()), p, strict=True)), cut)


def summary(rows):
    counts = {
        k: sum(r[k] for r in rows) for k in ("tp", "fp", "fn", "singles", "wrong", "multi", "exact")
    }
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    return dict(
        **counts,
        P=tp / max(1, tp + fp),
        R=tp / (tp + fn),
        F1=2 * tp / (2 * tp + fp + fn),
        error=counts["wrong"] / counts["singles"],
    )


def select(records):
    # Among policies under a pooled 1% singleton false-merge budget, maximize pair F1.
    options = []
    for cut in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0):
        result = summary([decisions(d, p, cut, no) for d, p, no in records])
        if result["error"] <= 0.01:
            options.append((result["F1"], cut))
    return max(options)[1]


def show(tag, results):
    r = summary(results)
    print(
        tag,
        "P R F1 err",
        *(round(r[k] * 100, 3) for k in ("P", "R", "F1", "error")),
        "tp fp wrong exact",
        r["tp"],
        r["fp"],
        r["wrong"],
        r["exact"],
        flush=True,
    )


def evaluate(root, large=False):
    from sklearn.metrics import log_loss

    from benchmarks.ml.wdc_search import predict

    if large:
        with np.load(root / "reject_v2.npz") as f:
            d = dict(f)
        d["x"] = np.load(root / "reject_v2.npy", mmap_mode="r")
        test = [(95, d)]
    else:
        test = list(read(root, "test"))
    for name in ("old", "plain", "hard"):
        ensemble = models(root, name)
        if name == "old":
            for rate in sorted({r for r, d in test}):
                records = [(d, predict(ensemble, d["x"])) for r, d in test if rate == r]
                show("old " + str(rate), [decisions(d, p, 0.8) for d, p in records])
                print(
                    "old Brier logloss",
                    np.mean(
                        [
                            [np.mean((p - targets(d)) ** 2), log_loss(targets(d), p, labels=[0, 1])]
                            for d, p in records
                        ],
                        axis=0,
                    ).round(7),
                )
            continue
        records = [(d, predict(ensemble, d["x"])) for _, d in read(root, "cal")]
        cal = calibrate(records)
        cut = select([(d, *probabilities(cal, len(d["labels"]), d["ids"], p)) for d, p in records])
        capped_cut = select(
            [
                (d, *conservative(*probabilities(cal, len(d["labels"]), d["ids"], p)))
                for d, p in records
            ]
        )
        print(
            name,
            "cut",
            cut,
            "capped_cut",
            capped_cut,
            "cal positives",
            sum(targets(d).sum() for d, _ in records),
            flush=True,
        )
        for rate in sorted({r for r, d in test}):
            stages = defaultdict(list)
            errors = defaultdict(list)
            rejected = np.zeros((2, 2), dtype=int)
            for r, d in test:
                if r != rate:
                    continue
                p = predict(ensemble, d["x"])
                q, no = probabilities(cal, len(d["labels"]), d["ids"], p)
                counts = Counter(d["labels"])
                singleton = np.asarray([counts[k] == 1 for k in d["labels"]])
                np.add.at(rejected, (singleton.astype(int), (no >= 0.5).astype(int)), 1)
                capped, absent = conservative(q, no)
                for tag, values, bound, reject in (
                    ("raw", p, 0.5, None),
                    ("platt", q, 0.5, None),
                    ("no_match", q, 0.5, no),
                    ("selected", q, cut, no),
                    ("selected_ungated", q, cut, None),
                    ("capped", capped, capped_cut, absent),
                    ("capped_ungated", capped, capped_cut, None),
                ):
                    stages[tag].append(decisions(d, values, bound, reject))
                y = targets(d)
                for key, values in (("raw", p), ("platt", q), ("capped", capped)):
                    errors[key].append(
                        [np.mean((values - y) ** 2), log_loss(y, values, labels=[0, 1])]
                    )
            for tag, rows in stages.items():
                show(f"{name} {rate} {tag}", rows)
            print("no_match TP FN FP TN", *rejected[::-1, ::-1].ravel())
            print(
                "Brier logloss", *[np.mean(v, axis=0).round(7) for v in errors.values()], flush=True
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "train", "test", "cache-large", "large"))
    args = cli.parse_args()
    if args.mode == "prepare":
        prepare(args.root)
    elif args.mode == "cache-large":
        from benchmarks.ml.wdc_sparse import data
        from benchmarks.ml.wdc_sparse import evaluate as cache_features

        cards, labels = sample(data(args.root, "v2"), 100_000, 0.95)
        cache_features(args.root, cards, labels, 5, 6, cache=args.root / "reject_v2")
    elif args.mode == "train":
        fit_models(args.root)
    else:
        evaluate(args.root, args.mode == "large")
