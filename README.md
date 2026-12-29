# SpecEq

[![Active development](https://img.shields.io/badge/status-active%20development-brightgreen)](https://github.com/pvtulup/SpecEq#roadmap)
[![PyPI version](https://img.shields.io/pypi/v/speceq)](https://pypi.org/project/speceq/)
[![Last commit](https://img.shields.io/github/last-commit/pvtulup/SpecEq/main)](https://github.com/pvtulup/SpecEq/commits/main/)
[![CI](https://github.com/pvtulup/SpecEq/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/pvtulup/SpecEq/actions/workflows/ci.yml)
[![PyPI downloads per month](https://badgen.net/pypi/dm/speceq)](https://pypistats.org/packages/speceq)

**SpecEq extracts product specifications from text and explains where they disagree.**

A search for a 256 GB phone can return the right model with 128 GB of storage.
SpecEq identifies the conflicting field, quotes both values and lets you
decide whether to remove the result, move it down or flag it for review.

Use it for e-commerce search, catalog matching and training data review.
The rules run offline and recognize selected terms in English, Russian,
German, Spanish and Polish.

[Quick start](#quick-start) · [Playground](https://pvtulup.github.io/SpecEq/v1.0.0/) · [Documentation](https://github.com/pvtulup/SpecEq/tree/v1.0.0/docs) · [Benchmarks](#benchmarks) · [Roadmap](#roadmap)

## What's New

<!-- whats-new:start -->
**[SpecEq 1.1.0](https://github.com/pvtulup/SpecEq/releases/tag/v1.1.0)**

SpecEq 1.1 compares structured product cards, exports numeric comparison
features and suggests duplicate listings with a CPU CatBoost matcher.
The model runs offline and supports expanded candidate retrieval.
<!-- whats-new:end -->

[All releases](https://github.com/pvtulup/SpecEq/releases) · Get updates on GitHub via **Watch → Custom → Releases**.

## Installation

```bash
python -m pip install speceq
```

[SpecEq on PyPI](https://pypi.org/project/speceq/) requires Python 3.10+.
Native wheels include Rust acceleration and install pandas and Polars.
On Windows x64, macOS and glibc Linux (x64 and ARM64), the same command
also installs CatBoost for offline catalog matching. Alpine and Windows
ARM64 retain rule-based matching. The portable Python wheel has no required dependencies.

[Installation and integrations](https://github.com/pvtulup/SpecEq/blob/main/docs/usage.md#installation) · [Platform support](https://github.com/pvtulup/SpecEq/blob/main/docs/development.md#rust-acceleration)

## Quick start

`compare(query, title)` checks the requirements in the query against a listing.
Each result includes a decision and the evidence behind it.

```python
from speceq import compare

result = compare("Pixel 8 256 ГБ", "Pixel 8 128 GB")
assert result.has_conflict

issue = result.conflicts[0]
print(issue.attribute, issue.expected[0].source, issue.actual[0].source)
# storage 256 ГБ 128 GB

assert compare("coffee 1 kg", "кофе 1000 г").is_match
assert compare("coffee 1 kg", "coffee").is_unknown
```

| Decision | Query | Listing | Reason |
| --- | --- | --- | --- |
| `match` | 6 × 500 ml | 0,5 л × 6 | Same count and volume per item |
| `conflict` | 6 × 500 ml | 3 × 1 L | Same total, different pack |
| `unknown` | 8/256 GB | 256 GB | RAM is missing |

A match confirms the recognized requirements. Two products can share those
specifications and still have different SKUs. Missing or ambiguous evidence
produces `unknown` unless another field establishes a conflict.

## Parse and normalize

Use `normalize()` to standardize spelling and units, `parse()` for a product
card, or `extract()` for individual specifications with their original text.

```python
from speceq import normalize, parse

title = "Айфон15про 256гб черн."
assert normalize(title) == "iPhone 15 Pro 256 GB Black"

phone = parse(title)
assert (phone.brand, phone.model) == ("Apple", "iPhone 15 Pro")
assert (phone.storage, phone.color) == ("256 GB", "black")
```

`parse_many()` streams products in input order. For catalog-specific vocabulary,
create a `Parser` with brand aliases, category names or custom units.

```python
from speceq import Parser

parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
assert parser.parse("Compressor 0.8 MPa").get("pressure") == "8 bar"
```

[Parsing, SKU detection and custom dictionaries](https://github.com/pvtulup/SpecEq/blob/main/docs/catalog.md#parse-and-normalize)

## Compare product cards

`compare_products()` accepts titles, parsed products or [structured cards](docs/catalog.md#structured-cards). It checks both directions and estimates
how they are related, for example as variants, bundles or accessories.

```python
from speceq import compare_products

pair = compare_products("iPhone 15 128GB", "iPhone 15 256GB")
assert pair.relation == "variant"
assert pair.differences == ["storage"]
assert pair.relation_reason == "Same model, different storage."
```

An explicit SKU, GTIN or manufacturer part number can help distinguish
similar listings. [Relationships and identifier priority](https://github.com/pvtulup/SpecEq/blob/main/docs/catalog.md#product-relationships)

## Find duplicate listings with CatBoost

SpecEq 1.1 includes an experimental CPU matcher for duplicate listings.
The models load only when you call the matcher.

```python
from speceq.ml import match_catalog

pairs = match_catalog(["Canon EOS R6 Mark II", "Canon EOS R6 Mark II", "Sony A7 IV"])
# [(0, 1)]
```

Use `expand=True` to search beyond the five closest titles. Review the
returned pairs before merging records. [ML guide and evaluation](https://github.com/pvtulup/SpecEq/blob/main/docs/ml.md)

## Search results

Apply SpecEq after retrieval. `filter_results()` removes conflicts while
keeping incomplete listings by default. `rerank()` keeps every result and
places matches first, then unknowns, then conflicts. Ties retain their
original order.

```python
from speceq import filter_results, rerank

query = "SSD 256 GB"
titles = ["SSD 512 GB", "SSD", "SSD 256 GB", "SSD 256 GB black"]

assert filter_results(query, titles) == titles[1:]
assert filter_results(query, titles, mode="strict") == titles[2:]
assert rerank(query, titles, return_indices=True) == [2, 3, 1, 0]
```

Use `compare_many()` for per-title explanations. With `return_indices=True`,
you can keep prices, scores and IDs attached to the original search results.

[Search examples and evaluation](https://github.com/pvtulup/SpecEq/blob/main/docs/search.md)

## Comparison settings

The rules cover quantities, ranges, packs, dimensions, phone variants,
computer hardware, tire specifications, colors, materials and condition.
Use `ignore` to skip a field, `tolerance` for numeric differences and
`required` to flag missing information.

```python
from speceq import compare

assert compare("от 500 г до 1 кг", "750 g").is_match
assert compare("coffee 1 kg", "coffee 995 g", tolerance={"mass": 5}).is_match
assert compare("SSD 1 TB", "SSD 1 TB", required=["color"]).is_unknown
```

[Supported inputs and limitations](https://github.com/pvtulup/SpecEq/blob/main/docs/comparison.md#supported-inputs) · [Settings and evidence](https://github.com/pvtulup/SpecEq/blob/main/docs/comparison.md#comparison-settings)

## Dataset audit and negative mining

- `audit()` flags suspicious or contradictory labels for review.
- `mine_negatives()` finds similar catalog titles with one reported conflict.
- `generate_negatives()` changes one explicit attribute to create synthetic examples.

```python
from speceq import audit

rows = [("DDR4", "DDR5", 1), ("SSD 1 TB", "SSD 1000 GB", 0)]
issues = list(audit(rows))
assert [issue.result.status for issue in issues] == ["conflict", "match"]
```

[Audit summaries, hard negatives and training pairs](https://github.com/pvtulup/SpecEq/blob/main/docs/datasets.md)

## Pandas and Polars

Both integrations preserve
row order and input columns. Use `compare_dataframe()` for query–title pairs
and `compare_product_dataframe()` for pairs of listings.

```python
import pandas as pd
from speceq.integrations import compare_dataframe

df = pd.DataFrame({"query": ["1 kg", "1 kg"], "title": ["1000 g", "500 g"]})
assert compare_dataframe(df)["status"].tolist() == ["match", "conflict"]
```

[DataFrame examples and output columns](https://github.com/pvtulup/SpecEq/blob/main/docs/usage.md#pandas-and-polars)

## Command line

Run these commands from a checkout to use the included sample CSV.

```bash
speceq parse "Samsung Galaxy S24 8/256 GB"
speceq compare "6 x 500 ml" "3 x 1 L"
speceq batch examples/pairs.csv
```

[CLI and CSV format](https://github.com/pvtulup/SpecEq/blob/main/docs/usage.md#command-line)

## Benchmarks

SpecEq 1.0 agreed with **993 of 1,000** synthetic pairs from [held-out product families](https://github.com/pvtulup/SpecEq/blob/v1.0.0/benchmarks/quality/1.0.md).
The sets share templates. The score does not estimate accuracy on merchant data.

On [60 synthetic search queries](https://github.com/pvtulup/SpecEq/blob/main/docs/search.md#search-quality) in five languages,
reranking raised mean Recall@3 from **46.0% to 97.9%** in SpecEq 1.0.0.
On 500 additional queries it rose from **31.2% to 73.0%**. The default filter
kept all 1,750 relevant listings in that set and removed 2,631 of 3,250 irrelevant
ones. Both sets guided rule development. Check performance on your own catalog.

[500 additional search queries](https://github.com/pvtulup/SpecEq/tree/main/benchmarks/relevance/v2) · [Comparison benchmark](https://github.com/pvtulup/SpecEq/tree/main/benchmarks/quality) · [Speed and memory measurements](https://github.com/pvtulup/SpecEq/blob/main/benchmarks/performance.md)

## Roadmap

| Milestone | Focus |
| --- | --- |
| 0.9 · Released | Faster native parsing, broader Unicode coverage and lower cache overhead |
| 0.10 · Released | Multilingual quality checks, computer interfaces, display panels, clothing sizes and connectivity standards |
| 0.11 · Released | [Electronics, lenses, lighting, appliances, fasteners, tires, finishes and sizes](https://github.com/pvtulup/SpecEq/blob/main/docs/comparison.md#specialized-product-fields) |
| 0.12 · Released | Fewer false conflicts and better search results across languages |
| 0.13 · Released | Stable API, Python and Rust parity, speed and memory checks |
| 1.0 · Released | Stable API, blind LLM reviews, held-out evaluation, browser playground and versioned guides |
| 1.1 · Released | [Comparison features and scores](https://github.com/pvtulup/SpecEq/blob/main/docs/api.md#features-and-scores), [experimental CatBoost catalog matching](https://github.com/pvtulup/SpecEq/blob/main/docs/ml.md) |
| 1.2 · Implemented | [Validate, enrich and profile catalog cards](https://github.com/pvtulup/SpecEq/blob/main/docs/quality.md) |
| 1.3 · Planned | ML search ranking for incomplete listings |
| 1.4 · Planned | Compatibility checks and specialist rule packs |
| 1.5–1.6 · Proposed | Cross-catalog matching and incremental indexing |
| 1.7–1.8 · Proposed | Custom model training and product families |
| 2.0 · Proposed | Hybrid matching across catalogs with explicit conflict safeguards |

[Full roadmap](https://github.com/pvtulup/SpecEq/blob/main/ROADMAP.md) · [Changelog](https://github.com/pvtulup/SpecEq/blob/main/CHANGELOG.md) · [Development guide](https://github.com/pvtulup/SpecEq/blob/main/docs/development.md) · [MIT license](https://github.com/pvtulup/SpecEq/blob/main/LICENSE)
