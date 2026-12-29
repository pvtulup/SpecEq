"""Cross-fitted hard-negative weights for lightweight card matching."""

import gzip
import json
import sys
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import average_precision_score, precision_recall_curve

from benchmarks.ml.wdc import evaluate, load
from benchmarks.ml.wdc_features import predict


def mine(rows, x, y):
    # Both products in a scored pair must be absent from the model's training set.
    ids = np.array([[r["cluster_id_left"], r["cluster_id_right"]] for r in rows])
    entities, inv = np.unique(ids, return_inverse=True)
    fold = (np.random.default_rng(42).permutation(len(entities)) % 4)[inv.reshape(ids.shape)]
    fold.sort(axis=1)
    scores = np.full(len(y), -1.0)
    for a, b in combinations_with_replacement(range(4), 2):
        test = (fold[:, 0] == a) & (fold[:, 1] == b) & (y == 0)
        if not test.any():
            continue
        train = ~np.isin(fold, [a, b]).any(axis=1)
        assert not np.intersect1d(ids[train], ids[test]).size
        model = CatBoostClassifier(
            iterations=100,
            depth=6,
            learning_rate=0.1,
            random_seed=11,
            thread_count=2,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(x[train], y[train])
        scores[test] = model.predict_proba(x[test], thread_count=2)[:, 1]
    assert np.all(scores[y == 0] >= 0) and np.all(scores[y == 1] == -1)
    return scores


def hard_negative_weights(scores, factor=2.0):
    """Upweight only the highest-scoring tenth of cross-fitted negatives."""
    cutoff = np.quantile(scores[scores >= 0], 0.90)
    return np.where(scores >= cutoff, factor, 1.0)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    train, valid, test = load(root)
    n, m = len(train), len(train) + len(valid)
    labels = np.array([r["label"] for r in train + valid + test])
    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        rows = json.load(f)
    base = [{k: v for k, v in row.items() if not k.startswith("category.")} for row in rows]
    assert "category.available" in rows[0], "Regenerate cards first"

    def matrix(data):
        return DictVectorizer(sparse=False, dtype=np.float32).fit(data[:n]).transform(data)

    x = matrix(base)
    scores = mine(train, x[:n], labels[:n])
    print("mined", (hard_negative_weights(scores) > 1).sum())
    for tag, features in (("original", x), ("category", matrix(rows))):
        for factor in (1, 1.5, 2):
            name = f"{tag}_x{factor}"
            weights = hard_negative_weights(scores, factor) if factor > 1 else None
            models = evaluate(name, features, labels, n, m, weights=weights)
            probs = predict(models, features[n:])
            pv, pt = probs[: m - n], probs[m - n :]
            pr, rec, cuts = precision_recall_curve(labels[n:m], pv)
            if tag == "original" and factor == 1:
                floor = rec[np.argmax(2 * pr * rec / np.maximum(pr + rec, 1e-12))]
            chosen = cuts[np.argmax(np.where(rec[:-1] >= floor, pr[:-1], -1))]
            hit = pt >= chosen
            tp = labels[m:][hit].sum()
            # Diagnostic on the PR curve only. Never use a test cutoff for inference.
            target = int(np.ceil(0.626 * labels[m:].sum()))
            limit = np.sort(pt[labels[m:] == 1])[-target]
            print(
                name,
                "val AP",
                average_precision_score(labels[n:m], pv),
                "val recall floor",
                floor,
                "cut",
                chosen,
                "P R TP FP",
                tp / hit.sum(),
                tp / labels[m:].sum(),
                tp,
                hit.sum() - tp,
                "test precision at fixed recall",
                labels[m:][pt >= limit].mean(),
                flush=True,
            )
