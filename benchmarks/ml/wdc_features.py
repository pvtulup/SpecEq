"""Evaluate lightweight structured-card signals with the same WDC split."""

import gzip
import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch

import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import average_precision_score

from benchmarks.ml.wdc import baseline, evaluate, listing, load, vector
from speceq import _similarity


def predict(models, x):
    return np.mean([model.predict_proba(x, thread_count=2)[:, 1] for model in models], axis=0)


def importance(models, x, y, names):
    weights = np.mean([model.get_feature_importance(thread_count=2) for model in models], axis=0)
    print("top", [(names[i], round(float(weights[i]), 2)) for i in np.argsort(-weights)[:12]])
    ref = average_precision_score(y, predict(models, x))
    print("validation AP", ref)
    groups = {}
    for i, name in enumerate(names):
        prefix = name.split(".")[0]
        groups.setdefault(
            prefix
            if prefix
            in {
                "brand",
                "sku",
                "model",
                "description",
                "text",
                "words",
                "numbers",
                "codes",
                "detail",
            }
            else "rules",
            [],
        ).append(i)
    for name, ids in groups.items():
        rng = np.random.default_rng(42)
        shuffled = x.copy()
        drops = []
        for _ in range(5):
            shuffled[:, ids] = x[rng.permutation(len(x))][:, ids]
            drops.append(ref - average_precision_score(y, predict(models, shuffled)))
        print(name, round(np.mean(drops) * 100, 3), flush=True)


def measure(test, variants):
    pairs = [tuple(listing(r, side, "cards") for side in ("left", "right")) for r in test]
    runs = {tag: [] for tag in variants}
    for i in range(7):
        for tag in list(variants)[:: 1 if i % 2 else -1]:
            vec, models, reference = variants[tag]
            detail = _similarity._detail if tag == "extended" else lambda *args: None
            with patch.object(_similarity, "_detail", detail):
                start = perf_counter()
                x = vec.transform([vector(pair) for pair in pairs])
                predict(models, x)
                elapsed = perf_counter() - start
            np.testing.assert_array_equal(x, reference)
            if i:
                runs[tag].append(elapsed)
    for tag, times in runs.items():
        print(tag, times, median(times), len(test) / median(times))


if __name__ == "__main__":
    root = Path(sys.argv[1])
    train, valid, test = load(root)
    n, m = len(train), len(train) + len(valid)
    labels = np.array([r["label"] for r in train + valid + test])
    with gzip.open(root / "cards.json.gz", "rt", encoding="utf8") as f:
        rows = json.load(f)
    rows = [{k: v for k, v in row.items() if not k.startswith("category.")} for row in rows]
    if not any("detail.context_shared" in r for r in rows):
        raise ValueError("Regenerate cards with python -m benchmarks.ml.wdc DATA cards")
    timing = sys.argv[2:] == ["time"]
    variants = {}
    for tag in ("baseline", "extended"):
        data = rows if tag == "extended" else baseline(rows)
        vec = DictVectorizer(sparse=False, dtype=np.float32).fit(data[:n])
        x = vec.transform(data)
        if timing:
            variants[tag] = (
                vec,
                [
                    CatBoostClassifier().load_model(str(root / f"features_{tag}_{i}.cbm"))
                    for i in range(5)
                ],
                x[m:],
            )
            continue
        models = evaluate(tag, x, labels, n, m)
        importance(models, x[n:m], labels[n:m], vec.feature_names_)
        for i, model in enumerate(models):
            model.save_model(str(root / f"features_{tag}_{i}.cbm"))
    if timing:
        measure(test, variants)
