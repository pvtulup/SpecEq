"""Out-of-fold relevance estimates on undecided rows of the public v2 pools."""

import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsClassifier

from speceq import compare_many, parse, parse_many


def load():
    rows = []
    for path in sorted((Path(__file__).parents[1] / "relevance" / "v2").glob("*.csv")):
        pools = defaultdict(list)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for r in csv.DictReader(stream):
                pools[r["intent"]].append(r)
        for intent, pool in pools.items():
            pool.sort(key=lambda r: int(r["rank"]))
            query = pool[0]["query"]
            titles = [r["title"] for r in pool]
            assert len(pool) == 10 and all(r["query"] == query for r in pool)
            left = parse(query)
            for record, result, right in zip(
                pool, compare_many(query, titles), parse_many(titles), strict=True
            ):
                rows.append(
                    dict(
                        pool=(path.stem, intent),
                        category=intent.rsplit("_", 1)[0],
                        query=query,
                        title=record["title"],
                        status=result.status,
                        y=int(record["relevant"]),
                        features=result.features(left, right),
                    )
                )
    return rows


def variants_for(rows):
    # Reuse the original column names so the baseline keeps its feature order.
    extended = [r["features"] for r in rows]
    fields = [
        {
            k: v
            for k, v in x.items()
            if not k.startswith(("brand.", "model.", "sku.", "text.", "words.", "numbers."))
        }
        for x in extended
    ]
    text = [
        dict(words=x["words.jaccard"], numbers=x["numbers.jaccard"], length=x["text.length_ratio"])
        for x in extended
    ]
    baseline = [a | b for a, b in zip(fields, text, strict=True)]
    variants = {
        "summary": [{k: v for k, v in x.items() if not k.startswith("field.")} for x in fields],
        "fields": fields,
        "text": text,
        "fields+text": baseline,
    }
    for name, prefix in [
        ("more words", ("words.", "text.")),
        ("more numbers", ("numbers.",)),
        ("both", ("words.", "text.", "numbers.")),
        ("all", ("words.", "text.", "numbers.", "brand.", "model.", "sku.")),
    ]:
        variants[name] = [
            base
            | {
                k: v
                for k, v in x.items()
                if k.startswith(prefix)
                and k not in ("words.jaccard", "numbers.jaccard", "text.length_ratio")
                and v
            }
            for base, x in zip(baseline, extended, strict=True)
        ]
    return variants


def categorize(rows, train, test):
    # Fit on unique training queries only. A cheap character-neighbour baseline.
    labels = {rows[i]["query"]: rows[i]["category"] for i in train}
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5))
    model = KNeighborsClassifier(n_neighbors=1, metric="cosine")
    model.fit(vec.fit_transform(list(labels)), list(labels.values()))
    return model.predict(vec.transform([rows[i]["query"] for i in test]))


def predict(features, y, train, test):
    vec = DictVectorizer(sparse=False, dtype=np.float32)
    x = vec.fit_transform([features[i] for i in train])
    model = CatBoostClassifier(
        iterations=80,
        depth=4,
        learning_rate=0.08,
        random_seed=11,
        thread_count=2,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x, y[train])
    return model.predict_proba(vec.transform([features[i] for i in test]))[:, 1]


def recall(rows, probabilities):
    pools = defaultdict(list)
    for i, row in enumerate(rows):
        pools[row["pool"]].append(i)
    order = {"match": 0, "unknown": 1, "conflict": 2}

    def key(i):
        status = rows[i]["status"]
        return order[status], -probabilities[i] if status == "unknown" else 0

    return mean(
        sum(rows[i]["y"] for i in sorted(ids, key=key)[:3]) / sum(rows[i]["y"] for i in ids)
        for ids in pools.values()
    )


def evaluate(rows, unseen):
    y = np.array([r["y"] for r in rows])
    unknown = np.array([r["status"] == "unknown" for r in rows])
    categories = np.array([r["category"] for r in rows])
    groups = categories if unseen else [r["pool"][1].rsplit("_", 1)[1] for r in rows]
    variants = variants_for(rows)
    scores = {name: np.zeros(len(rows)) for name in variants}
    if not unseen:
        for name in ("fields", "fields+text"):
            for mode in ("known", "inferred"):
                scores[f"{name}+{mode}"] = np.zeros(len(rows))
    hits = []
    for train, test in GroupKFold(n_splits=5 if unseen else 4).split(rows, groups=groups):
        assert not {rows[i]["query"] for i in train}.intersection(rows[i]["query"] for i in test)
        if not unseen:
            inferred = categorize(rows, train, test)
            hits.extend(inferred == categories[test])
        fit, valid = train[unknown[train]], test[unknown[test]]
        for name, features in variants.items():
            scores[name][valid] = predict(features, y, fit, valid)
        if not unseen:
            # At training time categories are provided by the catalog.
            for name in ("fields", "fields+text"):
                features = [
                    x | {"category": c}
                    for x, c in zip(variants[name], categories.tolist(), strict=True)
                ]
                scores[f"{name}+known"][valid] = predict(features, y, fit, valid)
                for i, c in zip(test, inferred, strict=True):
                    features[i] = variants[name][i] | {"category": str(c)}
                scores[f"{name}+inferred"][valid] = predict(features, y, fit, valid)

    print("Unseen categories" if unseen else "Known categories")
    if hits:
        print(f"Query categorizer accuracy {np.mean(hits):.2%}")
    for name, p in scores.items():
        print(
            f"{name:20} AUC {roc_auc_score(y[unknown], p[unknown]):.4f} "
            f"accuracy {np.mean((p[unknown] >= 0.5) == y[unknown]):.2%} Recall@3 {recall(rows, p):.2%}"
        )
        for threshold in (0.8, 0.9):
            accepted = unknown & (np.maximum(p, 1 - p) >= threshold)
            fp = (accepted & (p >= 0.5) & (y == 0)).sum()
            fn = (accepted & (p < 0.5) & (y == 1)).sum()
            print(
                f"  {threshold} resolved {accepted.sum()} positive {(accepted & (p >= 0.5)).sum()} FP {fp} FN {fn} "
                f"coverage {(~unknown | accepted).mean():.2%}"
            )


def main():
    rows = load()
    undecided = [r for r in rows if r["status"] == "unknown"]
    print(
        len(rows), "pairs,", len(undecided), "unknown,", sum(r["y"] for r in undecided), "positive"
    )
    print(
        f"Rules coverage {1 - len(undecided) / len(rows):.2%} Recall@3 {recall(rows, np.zeros(len(rows))):.2%}"
    )
    for field in ("brand", "model", "sku"):
        print(field, "comparable", sum(r["features"][field + ".available"] for r in rows))
    fields = variants_for(undecided)["fields"]
    for use_category in (False, True):
        labels = defaultdict(Counter)
        for r, x in zip(undecided, fields, strict=True):
            key = (tuple(sorted(x.items())), r["category"] if use_category else "")
            labels[key][r["y"]] += 1
        print(
            "With category" if use_category else "Fields only",
            len(labels),
            "vectors,",
            sum(min(c[0], c[1]) for c in labels.values()),
            "unavoidable errors at full coverage",
        )
    for unseen in (False, True):
        evaluate(rows, unseen)


if __name__ == "__main__":
    main()
