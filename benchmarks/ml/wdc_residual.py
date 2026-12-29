"""Second-round mining using disjoint WDC catalogs and frozen HNM predictions."""

import argparse
import json
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from benchmarks.ml import wdc_calibration as c
from benchmarks.ml.product_graph import duplicate_groups
from benchmarks.ml.wdc_no_match import build, models, targets
from benchmarks.ml.wdc_sparse import data, sample, worker_init


def catalogs(root):
    groups = data(root, "v2")
    for name, seed in zip(
        ("large", "fit", "select", "fresh", "mine", "blind"),
        (42, 401, 402, 403, 404, 405),
        strict=True,
    ):
        print(name, len(groups), sum(len(g) > 1 for g in groups.values()), flush=True)
        cards, labels = sample(
            groups,
            {"large": 100000, "mine": 90000, "blind": 3000}.get(name, 15000),
            (1 - 750 / 90000 if name == "mine" else 0.95),
            seed,
        )
        yield name, seed, cards, labels
        used = set(labels)
        titles = {card["title"].casefold() for card in cards}
        groups = {
            k: g
            for k, g in groups.items()
            if k not in used and all(x["title"].casefold() not in titles for x in g)
        }


def prepare(root, columns, blind_only=False):
    with Pool(6, initializer=worker_init, initargs=(columns,)) as pool:
        for name, seed, cards, labels in catalogs(root):
            if seed < 404 or (blind_only and seed == 404):
                path = "reject_v2" if name == "large" else "calibration_" + name
                with np.load(root / (path + ".npz")) as f:
                    np.testing.assert_array_equal(labels, f["labels"])
            else:
                d = build(cards, labels, pool, k=5)
                np.savez(root / f"calibration_{name}.npz", **d)


def outcomes(d, scores, cut):
    ids = d["ids"]
    lookup = {tuple(e): k for k, e in enumerate(ids.tolist())}
    groups = duplicate_groups(
        len(d["labels"]), dict(zip(lookup, scores, strict=True)), cut, linkage="average"
    )
    return np.array([lookup[pair] for g in groups for pair in combinations(g, 2)], dtype=int)


def audit(d, scores, columns, cut=0.73):
    indices = outcomes(d, scores, cut)
    y = targets(d)
    x = d["x"][indices]

    def col(k):
        return x[:, columns.index(k)]

    tp = y[indices].astype(bool)
    print("TP FP", tp.sum(), (~tp).sum())
    for name, mask in (
        ("below", scores[indices] < cut),
        ("both singles", c.singleton(d["labels"])[d["ids"][indices]].all(axis=1)),
        ("exact trigrams", col("text.trigrams") >= 0.99999),
        ("similar", col("text.trigrams") >= 0.9),
        ("brand conflict", col("field.brand.conflict") > 0),
        ("conflict", col("conflict_count") > 0),
        ("numbers differ", col("numbers.jaccard") < 1),
        ("unshared code", col("codes.longest_unshared") > 0),
        ("shared code", col("codes.longest_shared") > 0),
        ("desc", col("description.available") > 0),
        ("same desc", col("description.jaccard") >= 0.99),
    ):
        print(name, (mask & tp).sum(), (mask & ~tp).sum())
    for k in (
        "text.trigrams",
        "description.jaccard",
        "numbers.jaccard",
        "codes.longest_unshared",
        "words.coverage",
        "detail.context_jaccard",
    ):
        print(k, np.quantile(col(k)[~tp], [0, 0.1, 0.5, 0.9, 1]))


def features(d, p, columns):
    n = len(d["labels"])
    ids = d["ids"]
    pair, _ = c.evidence(n, ids, d["x"], p, columns)
    extra = []
    for mask in (p >= 0.5, d["x"][:, columns.index("text.trigrams")] >= 0.99999):
        counts = np.bincount(ids[mask].ravel(), minlength=n)
        extra.append(np.sort(counts[ids], axis=1))
    return np.column_stack([d["x"], pair[:, [0, 1, -2, -1]], *extra]).astype(np.float32)


def weights(d, score):
    y = targets(d)
    hard = (y == 0) & (score >= 0.73)
    near = (y == 0) & (score >= 0.30) & ~hard
    return 1.0 + hard + 0.5 * near


def experiment(root, columns, final):
    from benchmarks.ml.wdc_search import predict, train

    ensemble = models(root, "hard")
    cal = c.fit(*c.read(root, "fit", ensemble), columns)

    def load_part(name):
        d, p = c.read(root, name, ensemble)
        score = c.variants(cal, d, p, columns)[0]["context"]
        return d, features(d, p, columns), score

    d, x, score = load_part("mine")
    audit(d, score, columns)
    w = weights(d, score)
    print("mining", len(x), targets(d).sum(), np.unique(w, return_counts=True), flush=True)
    # Same training rows, seeds and tree budget for both arms.
    runs = {}
    for name, weight in (("plain", None), ("hnm", w)):
        runs[name] = train(x, targets(d), weight, depth=5, iterations=100, seeds=(11, 23, 37))
    del d, x
    cuts = {"context": 0.73}
    for part in ["select", "large", "fresh", "blind"] if final else ["select"]:
        d, x, score = load_part(part)
        print(part, len(d["labels"]), flush=True)
        values = {"context": score}
        for name, model in runs.items():
            values[name] = predict(model, x)
            values[name + "_blend"] = (values[name] + score) / 2
        if part == "select":
            floor = c.measure(d, score, 0.73)["recall"]
            for name in values.keys():
                if name == "context":
                    continue
                options = []
                for cut in np.arange(1, 100) / 100:
                    r = c.measure(d, values[name], cut)
                    if r["recall"] >= floor:
                        options.append((r["precision"], r["recall"], cut))
                if options:
                    cuts[name] = max(options)[2]
        for name, cut in cuts.items():
            r = c.measure(d, values[name], cut)
            print(
                name,
                cut,
                *[
                    round(r[k], 5)
                    for k in ("precision", "recall", "f1", "tp", "fp", "wrong", "exact")
                ],
                flush=True,
            )
            if part == "large":
                idx = outcomes(d, values[name], cut)
                fp = idx[targets(d)[idx] == 0]
                if name == "context":
                    baseline = set(fp)
                print("removed/new FP", len(baseline - set(fp)), len(set(fp) - baseline))
        del d, x


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "blind", "audit", "select", "final"))
    args = cli.parse_args()
    columns = json.loads((args.root / "sparse_columns.json").read_text())
    if args.mode in ("prepare", "blind"):
        prepare(args.root, columns, args.mode == "blind")
    elif args.mode == "audit":
        ensemble = models(args.root, "hard")
        cal = c.fit(*c.read(args.root, "fit", ensemble), columns)
        d, p = c.read(args.root, "large", ensemble)
        scores = c.variants(cal, d, p, columns)[0]["context"]
        audit(d, scores, columns)
        cards, labels = sample(data(args.root, "v2"), 100000, 0.95)
        np.testing.assert_array_equal(labels, d["labels"])
        idx = outcomes(d, scores, 0.73)
        for y in (0, 1):
            pairs = d["ids"][idx[targets(d)[idx] == y]]
            for keys in (
                ("title",),
                ("title", "description"),
                ("title", "description", "brand"),
            ):
                print(
                    y,
                    keys,
                    sum(
                        all(cards[i][k].casefold() == cards[j][k].casefold() for k in keys)
                        for i, j in pairs
                    ),
                )
            if not y:
                for i, j in np.random.default_rng(42).permutation(pairs)[:12]:
                    print(cards[i]["title"][:65], "|", cards[j]["title"][:65])
    elif args.mode in ("select", "final"):
        experiment(args.root, columns, args.mode == "final")
