"""Evaluate catalog context without treating annotated pairs as a candidate list."""

import argparse
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from sklearn.metrics import precision_recall_curve

from benchmarks.ml.catalog_context import CatalogContext
from benchmarks.ml.product_graph import ProductGraph
from benchmarks.ml.wdc import load
from benchmarks.ml.wdc_mining import hard_negative_weights, mine
from benchmarks.ml.wdc_search import abt_data, blocks, cutoff, external, predict, raw, report, train


def catalogs(rows):
    cards = {}
    ids = []
    for r in rows:
        pair = []
        for s in ("left", "right"):
            key = r["id_" + s]
            value = r["title_" + s], r["description_" + s]
            if key not in cards:
                cards[key] = len(cards), value
            idx, card = cards[key]
            assert card == value
            pair.append(idx)
        ids.append(tuple(pair))
    return [card for _, card in cards.values()], None, ids


def sources(root):
    a, b, ids, _ = abt_data(root)
    left = {k: i for i, k in enumerate(a)}
    right = {k: i for i, k in enumerate(b)}
    return list(a.values()), list(b.values()), [(left[i], right[j]) for i, j in ids]


def context(left, right, ids, *, graph=False):
    start = perf_counter()
    index = CatalogContext([c[0] for c in left], None if right is None else [c[0] for c in right])
    mid = perf_counter()
    rows = [index.features(i, j) for i, j in ids]
    print(
        "cards",
        len(index.top),
        "index ms",
        round(1000 * (mid - start), 1),
        "features ms",
        round(1000 * (perf_counter() - mid), 1),
        flush=True,
    )
    names = ["competition", "mutual", "local"]
    if graph:
        start = perf_counter()
        joint = index if right is None else CatalogContext([c[0] for c in left + right])
        network = ProductGraph(joint)
        mid = perf_counter()
        for row, (i, j) in zip(rows, ids, strict=True):
            row.update(network.features(i, j + index.offset))
        print(
            "graph build/export ms",
            round(1000 * (mid - start), 1),
            round(1000 * (perf_counter() - mid), 1),
            flush=True,
        )
        names.extend(["graph", "group"])
        assert all(
            network.features(i, j + index.offset) == network.features(j + index.offset, i)
            for i, j in ids
        )
    elif right is None:
        assert all(row == index.features(j, i) for row, (i, j) in zip(rows, ids, strict=True))
    return {
        name: np.array(
            [[v for k, v in row.items() if k.startswith(name + ".")] for row in rows],
            dtype=np.float32,
        )
        for name in names
    }


def main(root, final, graph=False):
    groups = load(root)
    vec, rows, data = raw(root, groups)
    weights = hard_negative_weights(mine(rows, data[0][0], data[0][2]))
    inputs = [catalogs(g) for g in groups]
    if final:
        data.append(external(root, vec))
        inputs.append(sources(root))
    else:
        data = data[:2]
        inputs = inputs[:2]
    base = []
    features = []
    for (matrix, pairs, _), (left, right, ids) in zip(data, inputs, strict=True):
        assert pairs == [(left[i], (right if right is not None else left)[j]) for i, j in ids]
        extra = blocks(pairs, ["length", "parts", "codes", "catalog"], catalog=left + (right or []))
        base.append(np.column_stack([matrix, extra]))
        features.append(context(left, right, ids, graph=graph))
    cases = ["", "competition", "mutual", "local", "competition mutual", "competition mutual local"]
    if graph:
        cases = [
            "competition mutual",
            "competition mutual graph",
            "competition mutual graph group",
            "graph group",
        ]
    for case in cases:
        name = case or "baseline"
        xs = [
            np.column_stack([b, *(f[k] for k in case.split())])
            for b, f in zip(base, features, strict=True)
        ]
        seeds = (11, 23, 37, 53, 71) if final else (11, 23, 37)
        ensemble = train(xs[0], data[0][2], weights, seeds=seeds)
        val = predict(ensemble, xs[1])
        threshold = cutoff(data[1][2], val)
        precision, recall, cuts = precision_recall_curve(data[1][2], val)
        constrained = cuts[np.argmax(np.where(recall[:-1] >= 0.668, precision[:-1], -1))]
        for i in range(1, len(data)):
            p = val if i == 1 else predict(ensemble, xs[i])
            report(name + " " + ["train", "val", "wdc", "abt"][i], data[i][2], p, threshold)
            if final:
                report(
                    name + " constrained " + ["train", "val", "wdc", "abt"][i],
                    data[i][2],
                    p,
                    constrained,
                )
                np.save(root / f"ctx_{name.replace(' ', '_')}_{i}.npy", p)


def timing(root):
    test = load(root)[-1]
    labels = [r["label"] for r in test]
    for (left, right, ids), y in ((catalogs(test), labels), (sources(root), abt_data(root)[-1])):
        build = []
        export = []
        for _ in range(7):
            start = perf_counter()
            idx = CatalogContext(
                [c[0] for c in left], None if right is None else [c[0] for c in right]
            )
            mid = perf_counter()
            rows = [idx.features(i, j) for i, j in ids]
            build.append(mid - start)
            export.append(perf_counter() - mid)
        print(
            "lists",
            len(idx.top),
            "index ms",
            median(build) * 1000,
            "features ms",
            median(export) * 1000,
        )
        positives = [row for row, label in zip(rows, y, strict=True) if label]
        for k in (1, 5, 32):
            print(
                "at",
                k,
                "either / both",
                *[
                    sum(row["mutual.rr_" + name] >= 1 / k for row in positives)
                    for name in ("max", "min")
                ],
                "of",
                len(positives),
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument(
        "mode", choices=("sweep", "final", "time", "graph"), default="sweep", nargs="?"
    )
    args = cli.parse_args()
    if args.mode == "time":
        timing(args.root)
    else:
        main(args.root, args.mode in ("final", "graph"), graph=args.mode == "graph")
