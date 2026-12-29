"""Synthetic identity probe. Run with python -m benchmarks.ml.listings."""

import numpy as np
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from benchmarks.ml.coverage import predict, variants_for
from speceq import compare_products, parse

# Each position is a different synthetic catalog record. Descriptions and
# identifiers are fixtures, not a reference catalog of actual configurations.
FAMILIES = [
    ("Phone", "Смартфон", "Apple", "Apple", "iPhone 14", "iPhone 15", "128 GB", "256 GB"),
    (
        "Smartphone",
        "Teléfono",
        "Samsung",
        "Samsung",
        "Galaxy S22",
        "Galaxy S23",
        "128 GB",
        "256 GB",
    ),
    ("Phone", "Smartfon", "Google", "Google", "Pixel 7", "Pixel 8", "128 GB", "256 GB"),
    (
        "Smartphone",
        "Handy",
        "Xiaomi",
        "Xiaomi",
        "Redmi Note 11",
        "Redmi Note 12",
        "64 GB",
        "128 GB",
    ),
    ("SSD", "накопитель SSD", "Samsung", "Samsung", "980 PRO", "990 PRO", "1 TB", "2 TB"),
    ("SSD", "Disco SSD", "WD", "WD", "SN770", "SN850X", "500 GB", "1 TB"),
    ("Graphics card", "Видеокарта", "ASUS", "MSI", "RTX 4060", "RTX 4070", "8 GB", "8 GB"),
    ("GPU", "Grafikkarte", "ASUS", "Gigabyte", "RX 7600", "RX 7700 XT", "8 GB", "8 GB"),
    (
        "Laptop",
        "Ноутбук",
        "Lenovo",
        "HP",
        "Ryzen 5 5600U",
        "Ryzen 7 5800U",
        "16 GB RAM",
        "16 GB RAM",
    ),
    ("Notebook", "Portátil", "ASUS", "Acer", "i5-1240P", "i7-1260P", "16 GB RAM", "16 GB RAM"),
    ("Monitor", "Bildschirm", "LG", "Samsung", "IPS", "OLED", "27 inch", "27 inch"),
    ("TV", "Telewizor", "Sony", "LG", "LED", "OLED", "55 inch", "55 inch"),
    ("Headphones", "Наушники", "Sony", "JBL", "Air Mini", "Air Max", "black", "black"),
    ("Keyboard", "Tastatur", "Logitech", "HP", "Nova", "Nova Plus", "USB", "USB"),
    ("Camera", "Cámara", "Canon", "Sony", "Alpha", "Alpha II", "24 MP", "24 MP"),
    ("Mouse", "Mysz", "Logitech", "ASUS", "Pulse", "Pulse Pro", "USB", "USB"),
]


def pairs():
    for group, (en, local, a, b, m, n, x, y) in enumerate(FAMILIES):
        products = [(a, m, x), (a, n, x), (b, m, y), (b, n, y)]
        assert len(set(products)) == 4
        for mode in ("none", "shared", "seller"):
            left, right = [], []
            for i, (brand, model, spec) in enumerate(products):
                code = f"XQ-{group:02d}{i}"
                suffix = "" if mode == "none" else f" SKU {code}"
                left.append(f"{brand} {model} {en} {spec}{suffix}")
                if mode == "seller":
                    # Seller IDs can coincide across stores for different products.
                    suffix = f" SKU XQ-{group:02d}{(i + 1) % 4}"
                right.append(f"{local} {spec} {brand.upper()} {model.lower()}{suffix}")
            for i, query in enumerate(left):
                for j, title in enumerate(right):
                    features = compare_products(query, title).features(parse(query), parse(title))
                    yield dict(group=group, mode=mode, y=int(i == j), features=features)


def main():
    rows = list(pairs())
    y = np.array([r["y"] for r in rows])
    groups = [r["group"] for r in rows]
    modes = np.array([r["mode"] for r in rows])
    data = variants_for(rows)
    variants = {"previous": data["fields+text"], "words+numbers": data["both"]}
    for field in ("brand", "model", "sku"):
        print(field, "comparable", sum(r["features"][field + ".available"] for r in rows))
        variants["add " + field] = [
            base | {k: v for k, v in full.items() if k.startswith(field + ".")}
            for base, full in zip(data["both"], data["all"], strict=True)
        ]
    variants["previous+ids"] = [
        base | {k: v for k, v in full.items() if k.startswith(("brand.", "model.", "sku."))}
        for base, full in zip(data["fields+text"], data["all"], strict=True)
    ]
    variants["all"] = data["all"]
    print(len(rows), "pairs. AUC overall / without SKU / shared SKU / seller SKU")
    for name, features in variants.items():
        p = np.zeros(len(rows))
        for train, test in GroupKFold(n_splits=4).split(rows, groups=groups):
            p[test] = predict(features, y, train, test)
        print(
            name,
            *(
                f"{roc_auc_score(y[idx], p[idx]):.4f}"
                for idx in [slice(None), modes == "none", modes == "shared", modes == "seller"]
            ),
        )


if __name__ == "__main__":
    main()
