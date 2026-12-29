"""Lightweight WDC validation sweep and frozen transfer to Abt-Buy."""

import csv
import gzip
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import average_precision_score, precision_recall_curve

from benchmarks.ml.wdc import load, vector
from benchmarks.ml.wdc_mining import hard_negative_weights, mine
from speceq._ml.signals import blocks as blocks
from speceq._ml.signals import fragments as fragments
from speceq._ml.signals import identifiers as identifiers
from speceq._ml.signals import models as models
from speceq._ml.signals import overlap as overlap
from speceq._ml.signals import partial as partial


def abt_data(root):
    data = (root / "abt.zip").read_bytes()
    if (
        hashlib.sha256(data).hexdigest()
        != "cd806d925aca21e6ab942b239353a10ee88904c59d3d3e3da6a74e364e9200a1"
    ):
        raise ValueError("Unexpected Abt-Buy archive")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:

        def read(name):
            return csv.DictReader(
                io.StringIO(archive.read("exp_data/" + name + ".csv").decode("utf8"))
            )

        a, b = [
            {r["id"]: (r["name"], r["description"]) for r in read(k)} for k in ("tableA", "tableB")
        ]
        rows = list(read("test"))
        ids = [(r["ltable_id"], r["rtable_id"]) for r in rows]
        return a, b, ids, np.array([int(r["label"]) for r in rows])


def abt(root):
    a, b, ids, labels = abt_data(root)
    return [(a[i], b[j]) for i, j in ids], labels


def raw(root, groups=None):
    if groups is None:
        groups = load(root)
    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        rows = [
            {k: v for k, v in row.items() if not k.startswith("category.")} for row in json.load(f)
        ]
    vec = DictVectorizer(sparse=False, dtype=np.float32).fit(rows[: len(groups[0])])
    x = vec.transform(rows)
    out = []
    start = 0
    for g in groups:
        pairs = [
            tuple((r["title_" + s], r["description_" + s]) for s in ("left", "right")) for r in g
        ]
        out.append((x[start : start + len(g)], pairs, np.array([r["label"] for r in g])))
        start += len(g)
    assert start == len(rows)
    return vec, groups[0], out


def train(x, y, weight, depth=6, iterations=160, seeds=(11, 23, 37)):
    result = []
    for seed in seeds:
        model = CatBoostClassifier(
            iterations=iterations,
            depth=depth,
            learning_rate=0.08,
            random_seed=seed,
            thread_count=2,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(x, y, sample_weight=weight)
        result.append(model)
    return result


def predict(ensemble, x):
    return np.mean([model.predict_proba(x, thread_count=2)[:, 1] for model in ensemble], axis=0)


def cutoff(y, p):
    pr, rec, cuts = precision_recall_curve(y, p)
    return cuts[np.argmax(2 * pr[:-1] * rec[:-1] / np.maximum(pr[:-1] + rec[:-1], 1e-12))]


def report(name, y, p, cut):
    hit = p >= cut
    tp = int(y[hit].sum())
    limit = np.sort(p[y == 1])[-int(np.ceil(0.644 * y.sum()))]
    print(
        name,
        "cut",
        round(cut, 5),
        "P R F1 AP P@64.4",
        *(
            round(100 * t, 3)
            for t in (
                tp / max(1, hit.sum()),
                tp / y.sum(),
                2 * tp / (hit.sum() + y.sum()),
                average_precision_score(y, p),
                y[p >= limit].mean(),
            )
        ),
        "tp fp",
        tp,
        int(hit.sum()) - tp,
        flush=True,
    )


def sweep(root):
    _, rows, [(x, pairs, y), (v, vpairs, vy), _] = raw(root)
    weights = hard_negative_weights(mine(rows, x, y))
    keys = ["length", "parts", "codes", "catalog"]
    batches = [{k: blocks(p, [k]) for k in keys} for p in (pairs, vpairs)]
    for extra in ("", "parts", "codes", "catalog", "parts codes", "parts codes catalog"):
        a, b = [
            np.column_stack([matrix, vals["length"], *(vals[k] for k in extra.split())])
            for matrix, vals in zip((x, v), batches, strict=True)
        ]
        preds = predict(train(a, y, weights), b)
        report("length " + extra, vy, preds, cutoff(vy, preds))


def external(root, vec):
    pairs, labels = abt(root)

    def card(c):
        return dict(title=c[0], description=c[1], brand="")

    x = vec.transform([vector((card(a), card(b))) for a, b in pairs])
    return x, pairs, labels


def final(root):
    vec, rows, groups = raw(root)
    x, _, y = groups[0]
    weights = hard_negative_weights(mine(rows, x, y))
    groups.append(external(root, vec))
    for label, keys in (
        ("base", ["length"]),
        ("pair", ["length", "parts", "codes"]),
        ("catalog", ["length", "parts", "codes", "catalog"]),
    ):
        matrices = []
        for a, pairs, _ in groups:
            extra = blocks(pairs, keys)
            np.testing.assert_array_equal(extra, blocks([p[::-1] for p in pairs], keys))
            matrices.append(np.column_stack([a, extra]))
        ensemble = train(matrices[0], y, weights, seeds=(11, 23, 37, 53, 71))
        val = predict(ensemble, matrices[1])
        vy = groups[1][2]
        cut = cutoff(vy, val)
        precision, recall, thresholds = precision_recall_curve(vy, val)
        constrained = thresholds[np.argmax(np.where(recall[:-1] >= 0.668, precision[:-1], -1))]
        for i, name in enumerate(("train", "val", "wdc", "abt")):
            if not i:
                continue
            p = predict(ensemble, matrices[i])
            report(label + " " + name, groups[i][2], p, cut)
            report(label + " " + name + " constrained", groups[i][2], p, constrained)
            np.save(root / f"frozen_{label}_{name}.npy", p)


def tune(root):
    _, rows, [(x, pairs, y), (v, vpairs, vy), _] = raw(root)
    weights = hard_negative_weights(mine(rows, x, y))
    keys = ["length", "parts", "codes", "catalog"]
    x = np.column_stack([x, blocks(pairs, keys)])
    v = np.column_stack([v, blocks(vpairs, keys)])
    for depth in (4, 6, 8):
        ensemble = train(x, y, weights, depth=depth, iterations=240)
        for trees in (80, 160, 240):
            p = np.mean(
                [
                    model.predict_proba(v, ntree_end=trees, thread_count=2)[:, 1]
                    for model in ensemble
                ],
                axis=0,
            )
            report(f"depth={depth} trees={trees}", vy, p, cutoff(vy, p))


def tuned(root):
    # Confirm the highest validation AP from the depth/iteration sweep.
    _, rows, groups = raw(root)
    x, _, y = groups[0]
    weights = hard_negative_weights(mine(rows, x, y))
    keys = ["length", "parts", "codes", "catalog"]
    matrices = [np.column_stack([a, blocks(pairs, keys)]) for a, pairs, _ in groups]
    ensemble = train(matrices[0], y, weights, depth=8, iterations=240, seeds=(11, 23, 37, 53, 71))
    for size in (1, 5):
        val = predict(ensemble[:size], matrices[1])
        vy = groups[1][2]
        cut = cutoff(vy, val)
        report(f"val {size}", vy, val, cut)
        times = []
        for _ in range(15):
            start = perf_counter()
            p = predict(ensemble[:size], matrices[2])
            times.append(perf_counter() - start)
        report(f"wdc {size}", groups[2][2], p, cut)
        print("prediction ms", median(times) * 1000, flush=True)


def timing(root):
    _, _, [_, _, (_, pairs, _)] = raw(root)
    for keys in ("length", "length parts codes", "length parts codes catalog"):
        times = []
        for _ in range(9):
            start = perf_counter()
            blocks(pairs, keys.split())
            times.append(perf_counter() - start)
        print(keys, median(times) * 1000)


if __name__ == "__main__":
    {"tuned": tuned, "tune": tune, "sweep": sweep, "final": final, "time": timing}[sys.argv[2]](
        Path(sys.argv[1])
    )
