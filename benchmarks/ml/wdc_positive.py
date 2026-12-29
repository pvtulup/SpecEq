"""Hard positives and bounded retrieval expansion with frozen first-stage models."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from benchmarks.ml import wdc_calibration as c
from benchmarks.ml.wdc_adaptive import counts, excluded, read
from benchmarks.ml.wdc_local import scores
from benchmarks.ml.wdc_no_match import models, targets
from benchmarks.ml.wdc_recall import penalize_rivals
from benchmarks.ml.wdc_residual import features, weights
from benchmarks.ml.wdc_search import predict, train


def positive_weights(d, teacher):
    hard = (targets(d) == 1) & (teacher < 0.73)
    return weights(d, teacher) + hard


def fit(root, cols):
    ensemble = models(root, "hard")
    cal = c.fit(*c.read(root, "fit", ensemble), cols)
    d, p = c.read(root, "mine", ensemble)
    x = features(d, p, cols)
    teacher = c.variants(cal, d, p, cols)[0]["context"]
    w = positive_weights(d, teacher)
    keep = ~excluded(np.load(root / "mixed_mine.npy"), d["ids"])
    y = targets(d)
    print("train", keep.sum(), y[keep].sum(), "hard", ((w > 1) & keep & (y == 1)).sum(), flush=True)
    if not all((root / f"density_{i}.cbm").exists() for i in range(3)):
        reference = train(
            x[keep], y[keep], weights(d, teacher)[keep], depth=5, iterations=100, seeds=(11, 23, 37)
        )
        for i, m in enumerate(reference):
            m.save_model(str(root / f"density_{i}.cbm"))
    t = perf_counter()
    model = train(x[keep], y[keep], w[keep], depth=5, iterations=100, seeds=(11, 23, 37))
    print("fit", perf_counter() - t, flush=True)
    for i, m in enumerate(model):
        m.save_model(str(root / f"positive_{i}.cbm"))


def extra_edges(cards, index):
    from collections import defaultdict
    from itertools import combinations

    posting = defaultdict(list)
    extra = set()
    for i, words in enumerate(index.words):
        for word in words:
            if (
                len(word) >= 5
                and any(c.isdigit() for c in word)
                and (not word.isdigit() or len(word) >= 8)
            ):
                posting[("code", word)].append(i)
        desc = cards[i]["description"].strip().casefold()
        if len(desc) >= 40:
            posting[("desc", desc)].append(i)
        for j, sim in list(index.top[i].items())[5:10]:
            if sim >= 0.65:
                extra.add((min(i, j), max(i, j)))
    for bucket in posting.values():
        if 2 <= len(bucket) <= 6:
            extra.update(combinations(bucket, 2))
    return extra


def datasets(root):
    from benchmarks.ml.wdc_density import draws, unseen
    from benchmarks.ml.wdc_local import holdout
    from benchmarks.ml.wdc_residual import catalogs

    for name, _, cards, labels in catalogs(root):
        if name in ("large", "select"):
            yield name, cards, labels
        if name == "select":
            break
    groups = unseen(root)
    for name, cards, labels in draws(groups):
        if not name.endswith(("_4999", "_5000")):
            yield name, cards, labels
    yield from holdout(groups)


def prepare(root, cols):
    from multiprocessing import Pool

    from benchmarks.ml.catalog_context import CatalogContext
    from benchmarks.ml.wdc_groups import augment
    from benchmarks.ml.wdc_sparse import chunk, worker_init

    with Pool(6, initializer=worker_init, initargs=(cols,)) as pool:
        for name, cards, labels in datasets(root):
            d = read(root, name)
            np.testing.assert_array_equal(labels, d["labels"])
            t = perf_counter()
            index = CatalogContext([card["title"] for card in cards])
            old = {(min(i, j), max(i, j)) for i, row in enumerate(index.top) for j in list(row)[:5]}
            assert old == set(map(tuple, d["ids"].tolist()))
            t1 = perf_counter()
            ids = sorted(extra_edges(cards, index) - old)
            t2 = perf_counter()
            args = [
                [(cards[i], cards[j]) for i, j in ids[k : k + 128]] for k in range(0, len(ids), 128)
            ]
            if ids:
                x = np.vstack(pool.map(chunk, args, chunksize=1))
                x = augment(x, [(c["title"], c["description"]) for c in cards], ids, index)
            else:
                x = d["x"][:0]
            print(
                name,
                len(old),
                len(ids),
                round(t1 - t, 3),
                round(t2 - t1, 3),
                round(perf_counter() - t2, 3),
                flush=True,
            )
            np.savez(
                root / f"expand_{name}.npz", ids=np.asarray(ids, dtype=int).reshape(-1, 2), x=x
            )
            del index, old, d


def expanded(root, name, d):
    with np.load(root / f"expand_{name}.npz") as more:
        ids = np.vstack([d["ids"], more["ids"]])
        x = np.vstack([d["x"], more["x"]])
    skip = excluded(np.load(root / f"mixed_{name}.npy"), ids)
    result = dict(d, ids=ids, x=x, skip=skip)
    result["y"] = targets(result)
    return result


def cache(root, cols, extra):
    from catboost import CatBoostClassifier

    from benchmarks.ml.wdc_recall import SETS

    ensemble = models(root, "hard")
    runs = {
        key: [CatBoostClassifier().load_model(str(root / f"{prefix}_{i}.cbm")) for i in range(3)]
        for key, prefix in (("hnm", "density"), ("hpm", "positive"))
    }
    for name in ["select", "large", *SETS["density"], *SETS["recent"]]:
        d = read(root, name)
        if extra:
            d = expanded(root, name, d)
        t = perf_counter()
        x = features(d, predict(ensemble, d["x"]), cols)
        t1 = perf_counter()
        values = {k: predict(model, x) for k, model in runs.items()}
        t2 = perf_counter()
        if not extra:
            np.testing.assert_allclose(values["hnm"], d["clean"], atol=1e-10)
        values["blend"] = (values["hnm"] + values["hpm"]) / 2
        result = {key: scores(dict(d, clean=s), cols, "adaptive") for key, s in values.items()}
        np.savez(root / f"positive_{int(extra)}_{name}.npz", **result)
        print(name, len(x), round(t1 - t, 3), round((t2 - t1) / 2, 3), flush=True)
        del x, d


def evaluate(root, extra):
    from collections import Counter, defaultdict

    from benchmarks.ml.wdc_recall import SETS

    def load_part(name):
        d = read(root, name)
        if extra:
            d = expanded(root, name, d)
        with np.load(root / f"positive_{int(extra)}_{name}.npz") as f:
            values = dict(f)
            values["guarded"] = penalize_rivals(len(d["labels"]), d["ids"], values["hpm"])
            return d, values

    d, values = load_part("select")
    with np.load(root / "positive_0_select.npz") as f:
        floor = counts(read(root, "select"), f["hnm"], 0.19)[0]
    cuts = {}
    for key, s in values.items():
        options = []
        for cut in np.arange(5, 61) / 100:
            p, r, *_ = counts(d, s, cut)
            if p >= floor:
                options.append((r, p, cut))
        cuts[key] = float(max(options)[2]) if options else 0.19
        if key == "guarded":
            cuts[key] = cuts["hpm"]
        print("select", key, cuts[key], counts(d, s, 0.19)[3:], counts(d, s, cuts[key])[3:])
    for batch in ("stress", "density", "recent"):
        totals = defaultdict(Counter)
        retrieved = 0
        for name in SETS[batch]:
            d, values = load_part(name)
            retrieved += int(d["y"][~d["skip"]].sum())
            for key, s in values.items():
                for cut in sorted({0.19, 0.24, cuts[key]}):
                    tp, fp = counts(d, s, cut)[3:]
                    totals[key, cut].update(tp=tp, fp=fp, gold=d["total"] - d["ignored"])
        print(batch, retrieved)
        for key, r in totals.items():
            tp, fp = r["tp"], r["fp"]
            print(
                key,
                tp,
                fp,
                round(tp * 100 / (tp + fp), 3),
                round(tp * 100 / r["gold"], 3),
                flush=True,
            )


def timing(root, cols):
    from catboost import CatBoostClassifier

    from benchmarks.ml.wdc_residual import outcomes

    ensemble = models(root, "hard")
    runs = [
        [CatBoostClassifier().load_model(str(root / f"{prefix}_{i}.cbm")) for i in range(3)]
        for prefix in ("density", "positive")
    ]
    for name in ("local_5000", "crowded_16000", "large"):
        before = read(root, name)
        after = expanded(root, name, before)
        for tag, d in (("base", before), ("extra", after)):
            times = []
            for rep in range(4):
                t = perf_counter()
                x = features(d, predict(ensemble, d["x"]), cols)
                t1 = perf_counter()
                legs = [None, None]
                for i in [0, 1] if rep % 2 else [1, 0]:
                    start = perf_counter()
                    s = scores(dict(d, clean=predict(runs[i], x)), cols, "adaptive")
                    if i:
                        s = penalize_rivals(len(d["labels"]), d["ids"], s)
                    graph = d
                    if i and tag == "extra":
                        graph, s = gate(
                            {"labels": d["labels"], "ids": d["ids"]}, s, len(before["ids"])
                        )
                    outcomes(graph, s, (0.19, 0.24)[i])
                    legs[i] = perf_counter() - start
                del x
                if rep:
                    times.append([t1 - t, *legs])
            print(name, tag, len(d["ids"]), np.median(times, axis=0).round(4), flush=True)


def gate(d, s, start, cut=0.48):
    # Drop low-scoring additions entirely: a weak cross-edge can change linkage.
    keep = np.ones(len(s), dtype=bool)
    keep[start:] = s[start:] >= cut
    graph = {"labels": d["labels"], "ids": d["ids"][keep]}
    if "y" in d:
        graph.update(skip=d["skip"][keep], y=d["y"][keep], total=d["total"], ignored=d["ignored"])
    return graph, s[keep]


def stricter(root):
    from benchmarks.ml.wdc_recall import SETS

    for batch, names in {
        "select": ["select"],
        **{k: SETS[k] for k in ("stress", "density", "recent")},
    }.items():
        totals = np.zeros((5, 2), int)
        for name in names:
            d = read(root, name)
            start = len(d["ids"])
            d = expanded(root, name, d)
            with np.load(root / f"positive_1_{name}.npz") as f:
                s = penalize_rivals(len(d["labels"]), d["ids"], f["hpm"])
            for i, cut in enumerate((0.24, 0.36, 0.48, 0.72, 1.0)):
                slim, selected = gate(d, s, start, cut)
                totals[i] += counts(slim, selected, 0.24)[3:]
        print(batch, totals.tolist(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument(
        "mode", choices=("base", "extra", "fit", "prepare", "bench", "report", "strict")
    )
    args = cli.parse_args()
    cols = json.loads((args.root / "sparse_columns.json").read_text())
    if args.mode == "strict":
        stricter(args.root)
    elif args.mode == "fit":
        fit(args.root, cols)
    elif args.mode == "prepare":
        prepare(args.root, cols)
    elif args.mode in ("base", "extra"):
        cache(args.root, cols, args.mode == "extra")
        evaluate(args.root, args.mode == "extra")
    elif args.mode == "report":
        evaluate(args.root, False)
        evaluate(args.root, True)
    elif args.mode == "bench":
        timing(args.root, cols)
