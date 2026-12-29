"""Symmetric title and card matching on unseen WDC Products entities."""

import argparse
import gzip
import hashlib
import json
import zipfile
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from time import perf_counter

from speceq import compare_products


def load(root):
    groups = []
    clusters = []
    archive = root / "80pair.zip"
    digest = "b2044939cee5ea6f12148a2f3551508de3cb77660dfc91767c44daaf9d8a9c4a"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ValueError("Unexpected WDC archive")
    with zipfile.ZipFile(archive) as f:
        for member in ("000un_train_large", "000un_valid_large", "100un_gs"):
            with gzip.open(f.open(f"wdcproducts80cc20rnd{member}.json.gz")) as stream:
                rows = [json.loads(line) for line in stream]
            groups.append(rows)
            clusters.append({r["cluster_id_" + s] for r in rows for s in ("left", "right")})
    assert not (clusters[0] | clusters[1]) & clusters[2]
    return groups


def listing(row, side, mode):
    title = row["title_" + side]
    if mode == "titles":
        return title
    brand = row["brand_" + side] or ""
    if "://" in brand:
        brand = ""
    return {"title": title, "brand": brand, "description": row["description_" + side] or ""}


def vector(pair):
    a, b = pair
    result = compare_products(a, b)
    features = result.features(a, b)
    features["relation." + result.relation] = 1
    return features


def extract(root, mode):
    groups = load(root)
    pairs = [
        tuple(listing(row, s, mode) for s in ("left", "right")) for group in groups for row in group
    ]
    start = perf_counter()
    with Pool(3) as pool:
        vectors = pool.map(vector, pairs, chunksize=128)
    with Pool(3) as pool:
        for i, reverse in enumerate(
            pool.imap(vector, (pair[::-1] for pair in pairs), chunksize=128)
        ):
            assert reverse == vectors[i], i
    print(mode, len(vectors), perf_counter() - start, flush=True)
    with gzip.open(root / (mode + ".json.gz"), "wt", encoding="utf8") as stream:
        json.dump(vectors, stream, allow_nan=False)
    print(Counter(next(k for k in r if k.startswith("relation.")) for r in vectors[-4500:]))


def baseline(rows):
    """Keep earlier WDC and embedding experiments on their original feature set."""
    return [
        {k: v for k, v in row.items() if not k.startswith(("detail.", "category."))} for row in rows
    ]


def score(root):
    import numpy as np
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.metrics import confusion_matrix

    train, valid, test = load(root)
    n, m = len(train), len(train) + len(valid)
    labels = np.array([r["label"] for r in train + valid + test])
    for mode in ("titles", "cards"):
        with gzip.open(root / (mode + ".json.gz"), "rt", encoding="utf8") as stream:
            rows = baseline(json.load(stream))
        assert len(rows) == len(labels)
        same = np.array([r.get("relation.same", 0) for r in rows[m:]])
        print("Rule same", mode, confusion_matrix(labels[m:], same).ravel())
        for tag in (
            ("lexical", "titles", "title_codes")
            if mode == "titles"
            else ("brand", "description", "full")
        ):
            data = rows
            if tag == "lexical":
                data = [
                    {k: v for k, v in r.items() if k.startswith(("text.", "words.", "numbers."))}
                    for r in rows
                ]
            elif tag in ("brand", "titles", "description"):
                omit = ("codes.", "description.") if tag == "brand" else ("codes.",)
                data = [{k: v for k, v in r.items() if not k.startswith(omit)} for r in rows]
            vec = DictVectorizer(sparse=False, dtype=np.float32).fit(data[:n])
            x = vec.transform(data)
            evaluate(tag, x, labels, n, m)


def evaluate(tag, x, labels, n, m, *, weights=None):
    import numpy as np
    from catboost import CatBoostClassifier
    from sklearn.metrics import (
        average_precision_score,
        confusion_matrix,
        precision_recall_curve,
        roc_auc_score,
    )

    models = []
    preds = []
    for seed in (11, 23, 37, 53, 71):
        model = CatBoostClassifier(
            iterations=160,
            depth=6,
            learning_rate=0.08,
            random_seed=seed,
            thread_count=2,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(x[:n], labels[:n], sample_weight=weights)
        models.append(model)
        preds.append(model.predict_proba(x[n:], thread_count=2)[:, 1])
    f1s = []
    for p in [*preds, np.mean(preds, axis=0)]:
        pr, rec, cuts = precision_recall_curve(labels[n:m], p[: m - n])
        cut = cuts[np.argmax(2 * pr[:-1] * rec[:-1] / np.maximum(pr[:-1] + rec[:-1], 1e-12))]
        test_score = p[m - n :]
        tn, fp, fn, tp = confusion_matrix(labels[m:], test_score >= cut).ravel()
        f1s.append(2 * tp / (2 * tp + fp + fn))
    print(
        tag,
        "threshold",
        round(cut, 4),
        "TN FP FN TP",
        tn,
        fp,
        fn,
        tp,
        "P R F1 AP AUC mean-single-F1",
        *[
            round(v * 100, 3)
            for v in (
                tp / (tp + fp),
                tp / (tp + fn),
                f1s[-1],
                average_precision_score(labels[m:], test_score),
                roc_auc_score(labels[m:], test_score),
                np.mean(f1s[:-1]),
            )
        ],
        flush=True,
    )
    return models


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=["titles", "cards", "score"])
    args = cli.parse_args()
    if args.mode == "score":
        score(args.root)
    else:
        extract(args.root, args.mode)
