"""Count hits in replay order and measure a cold test vocabulary."""

import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from benchmarks.ml.multilingual.embeddings import Encoder

from .cache import fill, read, tokens


def main(root):
    data = read(root, "esci45.csv")
    train = list(tokens(data[:30000]))
    rows = data[30000:]
    test = list(tokens(rows))
    for market in ("es", "jp", "us"):
        known = set(tokens([r for r in data[:30000] if r["market"] == market]))
        counts = Counter(tokens([r for r in rows if r["market"] == market]))
        print(
            market,
            len(known),
            len(counts),
            len(counts.keys() - known),
            sum(v for k, v in counts.items() if k in known) / counts.total(),
        )
    for limit in (4096, 16384, 32768, 65536, None):
        lookup = lru_cache(maxsize=limit)(lambda word: None)
        for word in train:
            lookup(word)
        rates = []
        for _ in range(2):
            before = lookup.cache_info().hits
            for word in test:
                lookup(word)
            rates.append((lookup.cache_info().hits - before) / len(test))
        print(limit, rates, flush=True)
    encoder = Encoder(root)
    index = {}
    for _ in range(2):
        start = perf_counter()
        fill(rows, index, encoder)
        print("seconds", perf_counter() - start, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
