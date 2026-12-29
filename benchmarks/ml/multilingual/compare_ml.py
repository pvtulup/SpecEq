"""Evaluate the same fixed CatBoost settings with optional multilingual features."""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from .cross_language import cross_features
from .embeddings import Encoder, alignment, corpus, cosine, word_index
from .evaluate import extract, fit, recall_at_three


def enrich(data, semantic, aligned, sim):
    if semantic in ("words", "both"):
        for row, values in zip(data, aligned, strict=True):
            row.update(
                zip(
                    ("align.left_min", "align.left_avg", "align.right_min", "align.right_avg"),
                    values,
                    strict=True,
                )
            )
    if semantic in ("title", "both"):
        for row, value in zip(data, sim, strict=True):
            row["cosine"] = float(value)


def main(root):
    rows = corpus()
    split = np.array([r["split"] for r in rows])
    y = np.array([{"yes": 1, "no": 0, "unsure": 2}[r["label"]] for r in rows])
    cross = np.array([r["lang"] != r["title_lang"] for r in rows])
    train = split == "train"
    test = split == "test"
    q = np.load(root / "query.npy")
    t = np.load(root / "title.npy")
    sim = cosine(q, t)
    _, features = extract(rows, cross_features)
    encoder = Encoder(root)
    start = perf_counter()
    index = {}
    for part in ("train", "dev", "test"):
        word_index([r for r in rows if r["split"] == part], encoder, index)
    print("vocabulary", len(index), perf_counter() - start)
    aligned = alignment(rows, index)
    held = [r for r in rows if r["split"] == "test"]
    for extra, semantic in [
        (False, "none"),
        (True, "none"),
        (False, "title"),
        (True, "title"),
        (True, "words"),
        (True, "both"),
    ]:
        data = [
            {k: v for k, v in row.items() if extra or not k.startswith("xl.")} for row in features
        ]
        enrich(data, semantic, aligned, sim)
        vec, model = fit(data, y, train)
        sample = [data[i] for i in np.flatnonzero(~train)]
        scores = np.zeros((len(rows), 3))
        scores[~train] = model.predict_proba(vec.transform(sample), thread_count=2)
        correct = scores.argmax(axis=1) == y
        print("xl", extra, "cos", semantic, flush=True)
        for mask in (split == "dev", test):
            print(
                split[mask][0],
                *[
                    round(v * 100, 3)
                    for v in (
                        correct[mask].mean(),
                        correct[mask & cross].mean(),
                        correct[mask & ~cross].mean(),
                        recall_at_three(y[mask], scores[mask, 1]),
                    )
                ],
                "yes->no",
                sum(mask & (y == 1) & (scores.argmax(axis=1) == 0)),
                flush=True,
            )
        # Exclude fitting, disk I/O, and building the vector cache.
        if "--timing" in sys.argv and (extra or semantic == "none"):
            elapsed = []
            for _ in range(3):
                start = perf_counter()
                _, batch = extract(held, cross_features if extra else None)
                token_scores = alignment(held, index) if semantic in ("words", "both") else None
                title_scores = (
                    cosine(q[test[::10]], t[test]) if semantic in ("title", "both") else None
                )
                enrich(batch, semantic, token_scores, title_scores)
                measured = model.predict_proba(vec.transform(batch), thread_count=2)
                elapsed.append(perf_counter() - start)
                np.testing.assert_allclose(measured, scores[test], atol=1e-6)
            print("cached seconds", elapsed, median(elapsed), flush=True)


def bench(root):
    rows = [r for r in corpus() if r["split"] == "test"]
    queries = [r["query"] for r in rows[::10]]
    titles = [r["title"] for r in rows]
    encoder = Encoder(root)

    def timing(label, fn, n=3):
        times = []
        for _ in range(n):
            start = perf_counter()
            result = fn()
            times.append(perf_counter() - start)
        print(label, times, median(times), flush=True)
        return result

    encoder.encode(queries[:64])
    extract(rows[:100], cross_features)
    index = word_index(rows, encoder)
    timing("alignment", lambda: alignment(rows, index))
    timing("base", lambda: extract(rows))
    timing("xl", lambda: extract(rows, cross_features))
    q = timing("encode query", lambda: encoder.encode(queries))
    t = timing("encode titles", lambda: encoder.encode(titles))
    timing("cosine", lambda: cosine(q, t), 9)
    times = []
    for query in queries[::10]:
        start = perf_counter()
        encoder.encode([query])
        times.append(perf_counter() - start)
    print("single query median and p95", np.percentile(times, [50, 95]))


if __name__ == "__main__":
    (bench if "--bench" in sys.argv else main)(Path(sys.argv[1]))
