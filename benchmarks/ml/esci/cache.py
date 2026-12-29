"""Build the embedding cache in train/test order and measure token reuse."""

import csv
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from benchmarks.ml.multilingual.embeddings import Encoder, words


def read(root, name):
    with (root / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def tokens(rows):
    previous = None
    for row in rows:
        if row["query"] != previous:
            previous = row["query"]
            yield from words(previous)
        yield from words(row["title"])


def fill(rows, index, encoder):
    counts = Counter(tokens(rows))
    absent = sorted(counts.keys() - index.keys(), key=lambda w: (len(w), w))
    hits = sum(n for w, n in counts.items() if w in index)
    print(
        "tokens, unique, missing, already cached %, reuse within pass %",
        counts.total(),
        len(counts),
        len(absent),
        round(100 * hits / counts.total(), 2),
        round(100 * (1 - len(absent) / counts.total()), 2),
        flush=True,
    )
    for i in range(0, len(absent), 4096):
        chunk = absent[i : i + 4096]
        index.update(zip(chunk, encoder.encode(chunk), strict=True))


def main(root):
    data = read(root, "esci45.csv")
    paired = read(root, "paired.csv")
    start = perf_counter()
    encoder = Encoder(root)
    print("load", perf_counter() - start, flush=True)
    index = {}
    for name, rows in [
        ("train", data[:30000]),
        ("test", data[30000:]),
        ("paired", paired + [r | {"title": r["alternate"]} for r in paired]),
    ]:
        start = perf_counter()
        fill(rows, index, encoder)
        print(name, len(index), "seconds", perf_counter() - start, flush=True)
    np.savez(root / "esci-words.npz", terms=list(index), vectors=np.array(list(index.values())))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
