"""Compare fallback and full-pool scoring. Keep query pools intact for Recall@3."""

import csv
from itertools import groupby
from pathlib import Path

import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import confusion_matrix

from benchmarks.ml.coverage import variants_for
from speceq import compare_many, parse, parse_many


def extract(rows, extra=None):
    rules = []
    vectors = []
    for _, group in groupby(rows, lambda r: r["pool"]):
        pool = list(group)
        query = pool[0]["query"]
        titles = [r["title"] for r in pool]
        left = parse(query)
        for res, right in zip(compare_many(query, titles), parse_many(titles), strict=True):
            rules.append({"match": 1, "conflict": 0, "unknown": 2}[res.status])
            features = res.features(left, right)
            if extra is not None:
                features.update(extra(left, right))
            vectors.append(features)
    return np.array(rules), vectors


def fit(features, y, train, *, seed=11):
    vec = DictVectorizer(sparse=False, dtype=np.float32)
    x = vec.fit_transform(features[i] for i in np.flatnonzero(train))
    model = CatBoostClassifier(
        loss_function="MultiClass",
        iterations=120,
        depth=5,
        learning_rate=0.08,
        random_seed=seed,
        thread_count=2,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x, y[train])
    assert np.array_equal(model.classes_, np.arange(y.max() + 1))
    return vec, model


def predict(features, y, train):
    vec, model = fit(features, y, train)
    return model.predict_proba(vec.transform([features[i] for i in np.flatnonzero(~train)]))


def recall_at_three(labels, score):
    order = np.argsort(-score.reshape(-1, 10), axis=1, kind="stable")
    relevant = (labels == 1).reshape(-1, 10)
    hits = np.take_along_axis(relevant, order[:, :3], axis=1)
    return np.mean(hits.sum(axis=1) / relevant.sum(axis=1))


def main():
    with Path(__file__).with_name("pairs.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    y = np.array([{"yes": 1, "no": 0, "unsure": 2}[r["label"]] for r in rows])
    split = np.array([r["split"] for r in rows])
    rules, vectors = extract(rows)
    unknown = rules == 2
    train = split == "train"
    dev = split == "dev"
    test = split == "test"
    print("True rows / rule columns: no, yes, unsure")
    for name, mask in zip(("train", "dev", "test"), (train, dev, test), strict=True):
        print(name, mask.sum(), confusion_matrix(y[mask], rules[mask]), flush=True)

    # Match > unknown by P(yes) > conflict. Stable ties retain original rank.
    def report(name, mask, probs, cut):
        pred = rules.copy()
        added = unknown & (probs[:, :2].max(axis=1) >= cut)
        pred[added] = probs[added, :2].argmax(axis=1)
        definite = mask & (pred != 2)
        extra = added & mask
        correct = pred == y

        def rate(m):
            return f"{correct[m].mean():.3%}" if m.any() else "-"

        score = np.select([rules == 1, unknown], [2.0, probs[:, 1]], default=-1.0)
        recall = recall_at_three(y[mask], score[mask])
        print(
            name,
            cut,
            mask.sum(),
            f"{definite.sum() / mask.sum():.3%}",
            rate(definite),
            rate(mask),
            f"{recall:.3%}",
            extra.sum(),
            rate(extra),
            sum(extra & (y == 2)),
            sum(extra & (pred == 1)),
            flush=True,
        )

    print(
        "variant cut N coverage decided_accuracy accuracy recall@3 added added_accuracy missing_evidence added_yes"
    )
    probs = np.zeros((len(rows), 3))
    report("rules", test, probs, 1.0)
    fallback = [{"features": vectors[i]} for i in np.flatnonzero(unknown)]
    for name, features in variants_for(fallback).items():
        probs[unknown & ~train] = predict(features, y[unknown], train[unknown])
        if name == "all":
            chosen = None
            for cut in (0.8, 0.85, 0.9, 0.95, 0.975, 0.99):
                m = dev & unknown & (probs[:, :2].max(axis=1) >= cut)
                report("dev", dev, probs, cut)
                if (
                    chosen is None
                    and m.sum() >= 100
                    and np.mean(probs[m, :2].argmax(axis=1) == y[m]) >= 0.95
                ):
                    chosen = cut
            print("dev choice", chosen)
            if chosen and chosen != 0.8:
                report("selected", test, probs, chosen)
        report(name, test, probs, 0.8)
        if name == "all":
            for key in ("family", "lang"):
                values = np.array([r[key] for r in rows])
                for v in sorted(set(values[test])):
                    mask = test & (values == v)
                    report(v + " rules", mask, np.zeros_like(probs), 1.0)
                    report(v, mask, probs, 0.8)

    # Exploratory second experiment. Rank every candidate, including rule matches.
    probs[~train] = predict(vectors, y, train)
    family = np.array([r["family"] for r in rows])
    jac = np.array([v["words.jaccard"] for v in vectors])
    for mask in [dev, test, *(test & (family == v) for v in sorted(set(family[test])))]:
        print(
            "full",
            split[mask][0],
            np.unique(family[mask]),
            "accuracy",
            np.mean(probs[mask].argmax(axis=1) == y[mask]),
        )
        for key, score in (("jaccard", jac), ("catboost", probs[:, 1])):
            print(key, recall_at_three(y[mask], score[mask]))
    cross = np.array([r["lang"] != r["title_lang"] for r in rows])
    for mask in (test & cross, test & ~cross):
        print(
            "rows, rule accuracy, full accuracy",
            mask.sum(),
            np.mean(rules[mask] == y[mask]),
            np.mean(probs[mask].argmax(axis=1) == y[mask]),
        )
    print(confusion_matrix(y[test], probs[test].argmax(axis=1)))


if __name__ == "__main__":
    main()
