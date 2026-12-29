"""Offline WDC card matching with frozen multilingual MiniLM on CPU."""

import argparse
import gzip
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from sklearn.feature_extraction import DictVectorizer

from benchmarks.ml.multilingual.embeddings import Encoder
from benchmarks.ml.wdc import baseline, evaluate, listing, load, vector


def encode(encoder, pairs, field):
    values = {card[field] for pair in pairs for card in pair if card[field]}
    if not values:
        return {}
    texts = sorted(values, key=lambda x: (len(x), x))
    vectors = encoder.encode(texts)
    index = dict(zip(texts, vectors, strict=True))
    print(field, len(index), "vectors", vectors.nbytes, "bytes", flush=True)
    return index


def similarities(pairs, field, index):
    def cosine(a, b):
        x, y = a[field], b[field]
        return np.dot(index[x], index[y]) if x and y else 0.0

    return np.fromiter((cosine(a, b) for a, b in pairs), dtype=np.float32, count=len(pairs))


def prepare(root, groups):
    t = perf_counter()
    encoder = Encoder(root)
    print("load", perf_counter() - t, flush=True)
    cache = {}
    for i, pairs in enumerate(groups):
        for field in ("title", "description"):
            start = perf_counter()
            index = encode(encoder, pairs, field)
            print(i, field, "seconds", perf_counter() - start, flush=True)
            values = similarities(pairs, field, index)
            np.testing.assert_array_equal(
                values, similarities([(b, a) for a, b in pairs], field, index)
            )
            cache[f"{i}_{field}"] = values
    np.savez(root / "wdc_cosines.npz", **cache)


def score(root, groups, labels):
    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        rows = baseline(json.load(f))
    n = len(groups[0])
    m = n + len(groups[1])
    with np.load(root / "wdc_cosines.npz") as cache:
        cos = {
            field: np.concatenate([cache[f"{i}_{field}"] for i in range(3)])
            for field in ("title", "description")
        }
    for base in ("brand", "full"):
        data = (
            rows
            if base == "full"
            else [
                {k: v for k, v in row.items() if not k.startswith(("description.", "codes."))}
                for row in rows
            ]
        )
        vec = DictVectorizer(sparse=False, dtype=np.float32).fit(data[:n])
        x = vec.transform(data)
        for fields in ((), ("title",), ("title", "description")):
            if base == "brand" and len(fields) > 1:
                continue
            tag = "+".join((base, *fields))
            matrix = np.column_stack([x, *(cos[k] for k in fields)]) if fields else x
            models = evaluate(tag, matrix, labels, n, m)
            if base == "full":
                for i, model in enumerate(models):
                    model.save_model(str(root / f"wdc_{len(fields)}_{i}.cbm"))


def benchmark(root, pairs, train_size):
    from catboost import CatBoostClassifier

    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        rows = baseline(json.load(f))
    vec = DictVectorizer(sparse=False, dtype=np.float32).fit(rows[:train_size])
    encoder = Encoder(root)
    fields = ("title", "description")
    models = [
        [CatBoostClassifier().load_model(str(root / f"wdc_{j}_{i}.cbm")) for i in range(5)]
        for j in range(3)
    ]

    def predict(j, index):
        x = vec.transform([vector(pair) for pair in pairs])
        if j:
            x = np.column_stack([x, *(similarities(pairs, k, index[k]) for k in fields[:j])])
        return np.mean(
            [model.predict_proba(x, thread_count=2)[:, 1] for model in models[j]], axis=0
        )

    def run(j, index):
        start = perf_counter()
        if index is None:
            index = {k: encode(encoder, pairs, k) for k in fields[:j]}
        preds = predict(j, index)
        return perf_counter() - start, preds, index

    _, _, cache = run(2, None)
    expected = [predict(j, cache) for j in range(3)]
    for cold in (False, True):
        times = {j: [] for j in range(int(cold), 3)}
        for i in range(3 if cold else 7):
            for j in list(times)[:: 1 if i % 2 == 0 else -1]:
                seconds, preds, _ = run(j, None if cold else cache)
                np.testing.assert_allclose(preds, expected[j], atol=1e-6)
                times[j].append(seconds)
        for j, runs in times.items():
            print(
                "cold" if cold else "cached",
                j,
                "median",
                median(runs),
                "pairs/s",
                len(pairs) / median(runs),
                "runs",
                runs,
                flush=True,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=("prepare", "score", "time"))
    args = cli.parse_args()
    raw = load(args.root)
    groups = [[(listing(r, "left", "cards"), listing(r, "right", "cards")) for r in g] for g in raw]
    if args.mode == "prepare":
        prepare(args.root, groups)
    elif args.mode == "score":
        score(args.root, groups, np.array([r["label"] for g in raw for r in g]))
    else:
        benchmark(args.root, groups[-1], len(groups[0]))
