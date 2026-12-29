"""Compare ordered public output in separate Python-only and accelerated processes."""

import csv
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from importlib import import_module
from importlib.util import find_spec
from itertools import zip_longest
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def pools():
    source = ROOT / "quality" / "pairs.csv"
    relevance = ROOT / "relevance"
    paths = [
        source,
        *sorted(source.parent.glob("attributes*.csv")),
        *sorted(relevance.glob("*.csv")),
        *sorted((relevance / "v2").glob("*.csv")),
    ]
    for path in paths:
        groups = defaultdict(list)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if path == source and row["split"] != "dev":
                    continue
                groups[row["query"]].append(row["title"])
        for query, titles in groups.items():
            yield query, titles, {}

    for _, query, title in run_path(str(ROOT / "quality" / "domains.py"))["CASES"]:
        yield query, [title], {}
    yield (
        "SSD 256 GB black",
        [f"SSD {128 if i % 3 else 256} GB blue SKU X{i}" for i in range(513)]
        + ["SSD", "SSD 256 GB", "SSD"],
        {"ignore": "color", "required": ["storage", "condition"]},
    )
    yield (
        "2 x 500 ml",
        ["2 × 495 мл", "2x510 ml", "1L", "500 ml", "2 x 500 ml"],
        {"tolerance": {"volume": 5}},
    )
    yield (
        "500 g",
        [
            "",
            "Café 500 g",
            "Café 500g",
            "茶 ５００ г",
            "500g 📦",
            "very long " * 450 + "500 g",
            "Straße 0,5 kg",
            "1 kg",
        ],
        {},
    )
    yield "iPhone 15", ["iPhone 15 Pro", "case for iPhone 15", "iPhone 15", "iPhone"], {}


def extra_records():
    import speceq as s

    reference = s.profile(f"phone {150 + i % 45} g" for i in range(3100))
    yield "profile", "phone", reference
    for name in ("cards.psv", "holdout.psv"):
        with (ROOT / "quality" / name).open(encoding="utf-8") as file:
            for record in csv.DictReader(file, delimiter="|"):
                card = {"title": record["title"], "description": record["description"]}
                key, value = record["field"], record["value"]
                if key in {"brand", "sku", "gtin", "mpn", "model"}:
                    card[key] = value
                else:
                    card["attributes"] = {key: value}
                yield "validate", record["id"], s.validate(card, reference=reference)
                yield "enrich", record["id"], s.enrich(card, reference=reference)

    query = "SSD 256 GB black"
    titles = ["SSD 128 GB black", "SSD 256 GB black", "SSD", "SSD 256 GB white"] * 9
    rows = [(query, title, i % 2) for i, title in enumerate(titles)]
    rows.append((query, titles[0], 1))
    summary = s.AuditSummary()
    issues = [asdict(x) for x in s.audit(rows, summary=summary, check_duplicates=True)]
    yield "audit", query, [issues, asdict(summary)]
    yield "mine", query, [asdict(x) for x in s.mine_negatives(query, titles)]
    yield "generate", query, [asdict(x) for x in s.generate_negatives(query, seed=7)]
    parser = s.Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
    pumps = ["pump 1 MPa", "pump 0.8 MPa", "pump"] * 12
    yield "custom", "8 bar", [r.to_dict() for r in parser.compare_many("8 bar", pumps)]
    yield from frame_records(query, titles)
    for args in [
        ("normalize", "Айфон15про 256гб"),
        ("parse", "Айфон15про 256гб"),
        ("compare", query, titles[0]),
        ("products", "Pixel 9 black", "Pixel 9 white"),
        ("batch", str(ROOT.parent / "examples" / "pairs.csv")),
    ]:
        output = subprocess.check_output([sys.executable, "-I", "-m", "speceq", *args])
        yield "cli", args[0], output.decode("utf-8")


def frame_records(query, titles):
    from speceq.integrations import compare_dataframe, compare_product_dataframe

    for lib in ("pandas", "polars"):
        if find_spec(lib) is None:
            continue
        values = [*titles, None, ""]
        frame = import_module(lib).DataFrame({"a": [query] * len(values), "b": values})
        for func in (compare_dataframe, compare_product_dataframe):
            result = func(frame, "a", "b")
            rows = result.to_dict("records") if lib == "pandas" else result.to_dicts()
            yield lib, func.__name__, rows


def records():
    import speceq as s

    priority = {"match": 0, "unknown": 1, "conflict": 2}
    for query, titles, options in pools():
        # Force short pools through the native batch threshold. Keep duplicates.
        block = titles * max(1, (32 + len(titles) - 1) // len(titles))
        results = list(s.compare_many(query, block, **options))
        products = list(s.parse_many(block))
        for i, title in enumerate(titles):
            pair = (query, title)
            yield "normalize", pair, s.normalize(title)
            yield "extract", pair, [asdict(spec) for spec in s.extract(title)]
            parsed = s.parse(title)
            single = s.compare(*pair, **options)
            if parsed != products[i] or single != results[i]:
                raise AssertionError(f"scalar vs batch: {pair!r}, {options!r}")
            yield "parse", pair, parsed.to_dict()
            yield "parse_many", pair, products[i].to_dict()
            yield "compare", pair, single.to_dict()
            yield "compare_many", pair, results[i].to_dict()
            yield "compare_products", pair, s.compare_products(*pair, **options).to_dict()
        if len(results) != len(block) or len(products) != len(block):
            raise AssertionError(f"batch length: {query}")
        if results != results[: len(titles)] * (len(block) // len(titles)):
            raise AssertionError(f"compare_many repeated rows: {query}")
        if products != products[: len(titles)] * (len(block) // len(titles)):
            raise AssertionError(f"parse_many repeated rows: {query}")
        for name, func, kwargs in [
            ("safe", s.filter_results, {}),
            ("strict", s.filter_results, {"mode": "strict"}),
            ("rerank", s.rerank, {}),
        ]:
            indices = func(query, block, return_indices=True, **kwargs, **options)
            if name == "rerank":
                expected = sorted(range(len(block)), key=lambda i: priority[results[i].status])
            else:
                cutoff = 2 if name == "safe" else 1
                expected = [i for i, r in enumerate(results) if priority[r.status] < cutoff]
            if indices != expected:
                raise AssertionError(f"{name} vs compare_many: {query}")
            if func(query, block, **kwargs, **options) != [block[i] for i in indices]:
                raise AssertionError(f"{name} title order: {query}")
            yield name, query, indices
    yield from extra_records()


def snapshot():
    from speceq import _batch, _native

    native = os.environ["SPECEQ_DISABLE_NATIVE"] == "0"
    if native != (_native._backend is not None) or (native and not _batch.available):
        raise RuntimeError("Requested backend unavailable")
    for record in records():
        # No key sorting. Include all JSON fields and original source fragments.
        print(json.dumps(record))


def main():
    with TemporaryDirectory() as tmp:
        paths = [Path(tmp) / name for name in ("python", "native")]
        for path in paths:
            env = dict(
                os.environ,
                SPECEQ_DISABLE_NATIVE="1" if path == paths[0] else "0",
                SPECEQ_TITLE_PARSE_CACHE_SIZE="256",
            )
            with path.open("wb") as out:
                subprocess.run(
                    [sys.executable, "-I", __file__, "--worker"], env=env, stdout=out, check=True
                )
        mismatches = Counter()
        counts = Counter()
        with paths[0].open(encoding="utf-8") as a, paths[1].open(encoding="utf-8") as b:
            for left, right in zip_longest(a, b):
                name = json.loads(left or right)[0]
                counts[name] += 1
                if left != right:
                    if not mismatches[name]:
                        print("Python:", left, "Rust:", right)
                    mismatches[name] += 1
        print(f"Records per operation: {dict(counts)}")
        print(f"{sum(counts.values())} records, mismatches: {dict(mismatches)}")
        return int(bool(mismatches))


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        snapshot()
    else:
        sys.exit(main())
