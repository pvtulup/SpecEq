"""Sample ESCI search pools and matched cross-market titles, without using labels."""

import hashlib
import sys
from pathlib import Path

import pandas as pd

DIGESTS = {
    "examples": "4a735b693b4a424a6fc67f5be6e4c811495c488bbf66d02a602d308b2744263a",
    "products": "25124442d064d64b26f74082d6fa09438d679efc0c183cf28d19064a2b65a265",
}


def load(root, name, columns):
    path = root / f"esci-{name}.parquet"
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGESTS[name]:
            raise ValueError(f"Unexpected {name} file")
    return pd.read_parquet(path, columns=columns)


def key(series):
    return series.str.casefold().str.split().str.join(" ")


def main(root):
    keys = ["product_id", "product_locale"]
    examples = load(
        root, "examples", keys + ["query", "query_id", "small_version", "split", "esci_label"]
    )
    products = load(root, "products", keys + ["product_title"]).dropna()
    products = products.rename(columns={"product_title": "title"})
    df = examples.loc[examples.small_version == 1].merge(products, on=keys, validate="m:1")
    df = df.rename(columns={"product_locale": "market", "query_id": "pool", "esci_label": "label"})
    df["q"] = key(df["query"])
    df["t"] = key(df.title)
    df = df[(df.q != "") & (df.t != "")].drop_duplicates(["market", "pool", "t"])
    df = df.sample(frac=1, random_state=2027)
    test = df[df.split == "test"]
    us = products.loc[products.product_locale == "us", ["product_id", "title"]].rename(
        columns={"title": "alternate"}
    )
    paired = test[test.market != "us"].merge(us, on="product_id", validate="m:1")
    paired = paired[(key(paired.alternate) != paired.t) & (key(paired.alternate) != "")]

    def pools(frame, n):
        parts = []
        for market in ("es", "jp", "us"):
            rows = frame[frame.market == market]
            counts = rows.groupby("pool", sort=False).size()
            ids = counts[counts >= 10].sample(n=n, random_state=614).index
            parts.append(rows[rows.pool.isin(ids)].groupby("pool").head(10))
        return pd.concat(parts).sort_values(["market", "pool"], kind="stable")

    held = pools(test, 500)
    blocked = pd.concat([held, paired])
    texts = set(blocked.q) | set(blocked.t) | set(key(paired.alternate))
    train = pools(
        df[
            (df.split == "train")
            & ~df.product_id.isin(blocked.product_id)
            & ~df.q.isin(texts)
            & ~df.t.isin(texts)
        ],
        1000,
    )
    assert not set(train.product_id) & set(blocked.product_id)
    assert not (set(train.q) | set(train.t)) & texts
    data = pd.concat([train, held])
    assert data.groupby("pool").size().eq(10).all() and len(data) == 45000
    assert data.groupby("pool").q.nunique().eq(1).all()
    cols = ["pool", "market", "query", "product_id", "title", "label", "split"]
    data[cols].to_csv(root / "esci45.csv", index=False, lineterminator="\n")
    paired[cols + ["alternate"]].to_csv(root / "paired.csv", index=False, lineterminator="\n")
    print(pd.crosstab([data.split, data.market], data.label))
    print(
        "queries", data.q.nunique(), "titles", data.t.nunique(), "ASINs", data.product_id.nunique()
    )
    print("paired", paired.market.value_counts())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
