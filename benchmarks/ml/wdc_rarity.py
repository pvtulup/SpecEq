"""Train-only IDF and independent token evidence on top of HNM x2."""

import gzip
import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import average_precision_score

from benchmarks.ml.wdc import evaluate, load
from benchmarks.ml.wdc_features import predict
from benchmarks.ml.wdc_mining import hard_negative_weights, mine
from speceq._ml.signals import evidence as evidence
from speceq._ml.signals import fit as fit
from speceq._ml.signals import prepare as prepare
from speceq._ml.signals import rarity as rarity
from speceq._ml.signals import tokens as tokens


def extract(pairs, weight, functions):
    cache = {}

    def get(card):
        if card not in cache:
            cache[card] = prepare(card, weight, evidence in functions)
        return cache[card]

    def row(pair):
        a, b = map(get, pair)
        return [v for fn in functions for v in fn(a, b)]

    return np.asarray([row(pair) for pair in pairs], dtype=np.float32)


def main(root):
    train, valid, test = load(root)
    n, m = len(train), len(train) + len(valid)
    labels = np.array([r["label"] for r in train + valid + test])
    pairs = [
        tuple((r["title_" + s], r["description_" + s]) for s in ("left", "right"))
        for r in train + valid + test
    ]
    titles = {r["id_" + s]: r["title_" + s] for r in train for s in ("left", "right")}
    stats = fit(list(titles.values()))
    print("train", len(titles), "vocab", len(stats[0]), flush=True)
    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        rows = [
            {k: v for k, v in row.items() if not k.startswith("category.")} for row in json.load(f)
        ]
    assert len(rows) == len(labels) and "detail.context_shared" in rows[0]
    x = DictVectorizer(sparse=False, dtype=np.float32).fit(rows[:n]).transform(rows)
    scores = mine(train, x[:n], labels[:n])
    weights = hard_negative_weights(scores)

    def idf(token):
        return stats[0].get(token, stats[1])

    def unit(token):
        return 1

    variants = (
        ("hnm", unit, ()),
        ("idf", idf, (rarity,)),
        ("evidence", unit, (evidence,)),
        ("both", idf, (rarity, evidence)),
        ("uniform", unit, (rarity, evidence)),
        ("length", lambda t: min(len(t), 12), (rarity, evidence)),
    )
    for name, weight, fns in variants:
        if len(sys.argv) > 2 and name not in sys.argv[2:]:
            continue
        matrix = x
        if fns:
            extra = extract(pairs, weight, fns)
            np.testing.assert_array_equal(extra, extract([p[::-1] for p in pairs], weight, fns))
            matrix = np.column_stack([x, extra])
            times = []
            for _ in range(7):
                start = perf_counter()
                extract(pairs[m:], weight, fns)
                times.append(perf_counter() - start)
            print(name, "extra ms", median(times) * 1000, flush=True)
        models = evaluate(name, matrix, labels, n, m, weights=weights)
        p = predict(models, matrix[n:])
        pv, pt = p[: m - n], p[m - n :]
        limit = np.sort(pt[labels[m:] == 1])[-313]
        target = np.sort(pt[labels[m:] == 1])[-322]
        print(
            name,
            "val AP",
            average_precision_score(labels[n:m], pv),
            "P at 313",
            labels[m:][pt >= limit].mean(),
            "P at 322",
            labels[m:][pt >= target].mean(),
            flush=True,
        )
        np.save(root / ("rarity_" + name + ".npy"), p)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
