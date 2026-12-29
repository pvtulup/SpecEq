"""Audit catalog identity fields on US and Spanish ESCI titles."""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

import pandas as pd

from speceq import parse_many


def key(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def main(root):
    data = pd.read_csv(root / "esci45.csv", dtype=str, keep_default_na=False)
    products = pd.read_parquet(
        root / "esci-products.parquet", columns=["product_id", "product_locale", "product_brand"]
    )
    data = data[data.market != "jp"].merge(
        products,
        left_on=["product_id", "market"],
        right_on=["product_id", "product_locale"],
        validate="m:1",
    )
    titles = data.title.tolist()
    list(parse_many(titles[:100]))
    times = []
    for _ in range(5):
        start = perf_counter()
        parsed = list(parse_many(titles))
        times.append(perf_counter() - start)
    print("seconds", times, "titles/s", len(titles) / median(times))
    for field in ("brand", "model", "sku"):
        data[field] = [getattr(p, field) or "" for p in parsed]
    data["truth"] = data.product_brand.fillna("").map(key)
    data["found"] = data.brand.map(key)
    data["visible"] = [bool(b and b in key(t)) for b, t in zip(data.truth, titles, strict=True)]
    for name, group in data.groupby("split"):
        visible = group[group.visible]
        print(
            name,
            len(visible),
            "correct",
            sum(visible.truth == visible.found),
            "wrong",
            sum((visible.found != "") & (visible.truth != visible.found)),
            "model and sku counts",
            sum(group.model != ""),
            sum(group.sku != ""),
        )
        if name == "train":
            print(
                visible.loc[visible.found == "", "product_brand"].value_counts().head(45).to_dict()
            )
    if "--parity" in sys.argv:
        from speceq import Parser

        reference = Parser(brands={"ExampleUnused": []}).parse_many(titles)
        for actual, expected in zip(parsed, reference, strict=True):
            assert (actual.brand, actual.model, actual.sku) == (
                expected.brand,
                expected.model,
                expected.sku,
            ), actual.original
        print("Identity fields agree on", len(titles), "rows.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
