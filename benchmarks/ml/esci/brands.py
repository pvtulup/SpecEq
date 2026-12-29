"""Build the prefix-only brand list from US and Spanish ESCI training metadata."""

import re
import sys
from collections import Counter
from pathlib import Path

from .build import load

NAME = re.compile(r"[^\W_]+(?:[ &.'’+-]+[^\W_]+){0,3}")


def main(root):
    keys = ["product_id", "product_locale"]
    pairs = load(root, "examples", keys + ["query_id", "split"])
    pairs = pairs[pairs.product_locale != "jp"]
    train = pairs[
        (pairs.split == "train")
        & ~pairs.product_id.isin(pairs.loc[pairs.split == "test", "product_id"])
    ]
    products = load(root, "products", keys + ["product_title", "product_brand"])
    rows = train.merge(products, on=keys, validate="m:1").dropna(subset=["product_title"])
    names = Counter()
    queries = {}
    hits = Counter()
    samples = rows.drop_duplicates("product_id")
    for title, brand in zip(samples.product_title, samples.product_brand.fillna(""), strict=True):
        if not (
            4 <= len(brand) <= 32 and NAME.fullmatch(brand) and sum(c.isalpha() for c in brand) >= 4
        ):
            continue
        key = brand.lower()
        if title.lower().startswith(key) and (
            len(title) == len(key) or (not title[len(key)].isalnum() and title[len(key)] != "_")
        ):
            hits[key] += 1
            names[brand] += 1
    variants = {}
    for brand, _ in names.most_common():
        variants.setdefault(brand.lower(), brand)
    candidates = {k for k, n in hits.items() if n >= 8}
    seen = Counter()
    for title in samples.product_title:
        start = title[:33].lower()
        for m in re.finditer(r"\b", start):
            prefix = start[: m.start()]
            if prefix in candidates:
                seen[prefix] += 1
    for brand, q in zip(rows.product_brand.fillna(""), rows.query_id, strict=True):
        key = brand.lower()
        if key in candidates:
            queries.setdefault(key, set()).add(q)
    chosen = [
        variants[k]
        for k in sorted(candidates)
        if len(queries[k]) >= 3 and hits[k] >= 0.95 * seen[k]
    ]
    print(len(chosen))
    (root / "brands.txt").write_text("\n".join(chosen) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
