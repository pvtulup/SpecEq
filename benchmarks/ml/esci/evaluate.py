"""Compare fixed CatBoost variants on the same ESCI queries."""

import argparse
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from sklearn.metrics import roc_auc_score

from benchmarks.ml.multilingual.compare_ml import enrich
from benchmarks.ml.multilingual.cross_language import cross_features
from benchmarks.ml.multilingual.embeddings import alignment
from benchmarks.ml.multilingual.evaluate import extract, fit

from .cache import read, tokens


def ranking(exact, scores):
    relevant = exact.reshape(-1, 10)
    order = np.argsort(-scores.reshape(-1, 10), kind="stable", axis=1)
    hits = np.take_along_axis(relevant, order[:, :3], axis=1)
    keep = relevant.any(axis=1)
    discounts = 1 / np.log2([2, 3, 4])
    counts = relevant.sum(axis=1)[keep]
    recall = hits[keep].sum(axis=1) / counts
    ndcg = (hits[keep] @ discounts) / np.cumsum(discounts)[np.minimum(counts, 3) - 1]
    return np.column_stack((recall, ndcg))


def report(rows, pred, pools=True):
    y = labels(rows)
    market = np.array([r["market"] for r in rows])
    for m in [*np.unique(market), "all"]:
        mask = market == m if m != "all" else np.ones(len(rows), bool)
        exact = y[mask] == 1
        score = pred[mask, 1]
        metrics = [(pred[mask].argmax(axis=1) == y[mask]).mean(), roc_auc_score(exact, score)]
        if pools:
            values = ranking(exact, score)
            metrics.extend(values.mean(axis=0))
        print(m, *(round(v * 100, 3) for v in metrics), flush=True)
    if pools:
        return values


def labels(rows):
    return np.array(["CEIS".index(r["label"]) for r in rows])


def features(rows, variant, index):
    _, data = extract(rows, None if variant == "base" else cross_features)
    if variant == "words":
        enrich(data, "words", alignment(rows, index), None)
    return data


def main(root, *, es_us=False, seed=11):
    data = read(root, "esci45.csv")
    paired = read(root, "paired.csv")
    if es_us:
        data = [r for r in data if r["market"] in {"es", "us"}]
        paired = [r for r in paired if r["market"] == "es"]
    print("markets", sorted({r["market"] for r in data}), "seed", seed)
    train = [r for r in data if r["split"] == "train"]
    test = [r for r in data if r["split"] == "test"]
    alternate = [r | {"title": r["alternate"]} for r in paired]
    with np.load(root / "esci-words.npz") as f:
        index = dict(zip(f["terms"].tolist(), f["vectors"], strict=True))
    vocab = set(tokens(data))
    print(
        "vector bytes",
        len(vocab) * 384 * 4,
        "estimated dict plus arrays",
        sys.getsizeof(dict.fromkeys(vocab))
        + sum(sys.getsizeof(w) + sys.getsizeof(index[w]) + index[w].nbytes for w in vocab),
        flush=True,
    )
    y = labels(train)
    results = []
    for variant in ("base", "xl", "words"):
        print(variant, flush=True)
        vec, model = fit(features(train, variant, index), y, np.ones(len(y), bool), seed=seed)

        def predict(rows, vec=vec, model=model, variant=variant):
            return model.predict_proba(
                vec.transform(features(rows, variant, index)), thread_count=2
            )

        pred = predict(test)
        results.append(report(test, pred))
        print("local")
        report(paired, predict(paired), False)
        print("alternate")
        report(alternate, predict(alternate), False)
        times = []
        for _ in range(3):
            start = perf_counter()
            other = predict(test)
            times.append(perf_counter() - start)
            np.testing.assert_allclose(other, pred)
        print("seconds", times, "pairs/s", len(test) / median(times), flush=True)
    rng = np.random.default_rng(614)
    print("eligible", len(results[0]))
    for prev in results[:2]:
        delta = results[-1] - prev
        boot = delta[rng.integers(len(delta), size=(2000, len(delta)))].mean(axis=1)
        print(
            "words delta, 95% CI",
            delta.mean(axis=0) * 100,
            np.percentile(boot, [2.5, 97.5], axis=0) * 100,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--es-us", action="store_true", help="Exclude JP from training and scoring")
    parser.add_argument("--seed", type=int, default=11, help="CatBoost random seed")
    main(**vars(parser.parse_args()))
