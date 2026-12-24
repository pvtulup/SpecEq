# SpecEq

[![PyPI downloads per month](https://badgen.net/pypi/dm/speceq)](https://pypistats.org/packages/speceq)

**Because similar doesn't mean compatible.**

Normalize product titles, extract specifications and explain mismatches in e-commerce search and catalogs.
Python 3.10+, no required third-party runtime dependencies. Selected terms in English, Russian,
German, Spanish and Polish.

**[Installation](#installation)** · [Quick start](#quick-start) · [Search](#search-results) · [Parsing](#parse-and-normalize) · [Product cards](#compare-product-cards) · [Datasets](#dataset-audit-and-negative-mining) · [Pandas and Polars](#pandas-and-polars) · [Roadmap](#roadmap)

A search engine can rank a 128 GB phone highly for a 256 GB query. SpecEq
shows which requested fields disagree and quotes the evidence for each decision.
Use it after retrieval, before ranking or manual review.

## Installation

Install [SpecEq from PyPI](https://pypi.org/project/speceq/) with Python 3.10 or later.

```bash
python -m pip install speceq
```

Starting with 0.6.1, the same command installs a wheel with Rust acceleration
on supported platforms. No compiler, separate package or code changes are
needed. See [Rust acceleration](#rust-acceleration) for the build targets.

For [DataFrame support](#pandas-and-polars), choose the command for your setup.

| Integration | Install from PyPI |
| --- | --- |
| pandas | `python -m pip install "speceq[pandas]"` |
| Polars | `python -m pip install "speceq[polars]"` |
| Both | `python -m pip install "speceq[pandas,polars]"` |

Verify the installation and list the available commands.

```bash
python -m speceq --help
```

## Quick start

The Python import and command-line executable are both named `speceq`.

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

| Query | Title | Status | Evidence |
| --- | --- | --- | --- |
| 6 × 500 ml | 0,5 л × 6 | match | 6 units, 500 ml each, 3000 ml total |
| 6 × 500 ml | 3 × 1 L | conflict | same total, different count and unit volume |
| 8/256 GB | 256 GB | unknown | missing RAM |
| 205/55 R16 | 205/60 R16 | conflict | different tire profile |
| 1 TB | 1000 GB | match | decimal storage units |
| 128 GB | 128 GB or 256 GB | unknown | multiple storage values |
| iPhone 15 Pro | iPhone 15 Pro Max | conflict | phone variant |
| RTX 4060 | RTX 4060 Ti | conflict | graphics card series |
| DDR4 | DDR5 | conflict | memory generation |

## Comparison quality

The [synthetic benchmark](benchmarks/quality/README.md) contains 5,000 pairs
in five languages across ten categories. All 4,000 development decisions now
agree with the synthetic labels, including 1,600 conflicts and 800 unknowns.
These examples guided rule changes and serve as regression tests.
The remaining 1,000 pairs cover separate product families reserved for final evaluation.
These template-based labels still need independent review.
See [coverage gaps](benchmarks/quality/README.md#domain-probes) for examples
where matching one attribute can hide a difference in another.

Run `python benchmarks/quality/evaluate.py` with SpecEq installed to see
per-category and per-language scores. [Baseline and confusion matrix](benchmarks/quality/baseline.md).

For example, `Smartphone 32 GB` conflicts with `Smartfon 128 GB`.
Without device context, `32 GB` versus `128 GB` remains unknown because
the smaller capacity could describe RAM. See the [storage heuristic](benchmarks/quality/README.md#portable-storage).

## Search results

Available since 0.8.0. Pass titles in the order returned
by your search engine. Both helpers preserve duplicates and leave the input unchanged.

```python
from speceq import filter_results, rerank

query = "SSD 256 GB"
titles = ["SSD 512 GB", "SSD", "SSD 256 GB", "SSD 256 GB black"]

# Keep missing information by default. Only the 512 GB drive conflicts.
assert filter_results(query, titles) == ["SSD", "SSD 256 GB", "SSD 256 GB black"]
assert filter_results(query, titles, mode="strict") == ["SSD 256 GB", "SSD 256 GB black"]

# Keep IDs, scores and other metadata attached to the original rows.
ids = [41, 12, 73, 15]
order = rerank(query, titles, return_indices=True)
assert [ids[i] for i in order] == [73, 15, 12, 41]
```

- `filter_results()` keeps the original order. The default `mode="safe"` removes
  conflicts. Use `mode="strict"` to also drop unknowns.
- `rerank()` places matches first, then unknowns, then conflicts. Within each
  group the original ranking is preserved. It takes linear time and keeps every row.
- Both return a list of titles or, with `return_indices=True`, zero-based positions.
  They accept the same `parser`, `ignore`, `tolerance` and `required` settings as
  [comparison](#comparison-settings). Iterators are materialized.

A match only confirms the checked specifications. Use `compare_many()` for
evidence. With the Rust extension, supported comparisons return a single
status byte per title without constructing Python `Check` or `Result` objects.
Unsupported cases use the regular comparison path automatically.

### Search quality

The [multilingual benchmark](https://github.com/pvtulup/SpecEq/tree/main/benchmarks/relevance)
contains 60 synthetic queries with eight ranked candidates each. On these
pools, standalone `rerank()` raised mean Recall@3 from **46.0% to 64.2%**.

| Filter | Relevant items lost | Irrelevant items removed |
| --- | ---: | ---: |
| `safe` | 6 / 185 (3.2%) | 197 / 295 (66.8%) |
| `strict` | 51 / 185 (27.6%) | 211 / 295 (71.5%) |

Strict mode discards incomplete matches. If retaining relevant items matters
most, consider reranking first. These synthetic judgments have no independent
review. Check your own catalog before adopting either mode.
Run `python benchmarks/relevance/evaluate.py` from the repository root for
per-language results.

## Parse and normalize

These APIs ship in **0.5.0**. Upgrade with `python -m pip install -U speceq`.

```python
from speceq import normalize, parse

title = "Айфон15про 256гб черн."
assert normalize(title) == "iPhone 15 Pro 256 GB Black"
phone = parse(title)
assert (phone.brand, phone.model) == ("Apple", "iPhone 15 Pro")
assert (phone.storage, phone.color) == ("256 GB", "black")

case = parse("Case for Apple iPhone 15 Pro")
assert case.category == "accessory"
assert case.compatible_with == phone.model
assert case.brand is None

pc = parse("ASUS TUF Gaming 15.6 FHD Ryzen 7 7735HS 16GB DDR5 SSD 1TB RTX 4060 8GB")
assert (pc.ram, pc.storage, pc.vram) == ("16 GB", "1000 GB", "8 GB")
assert pc.get("gpu") == "RTX 4060"
assert pc.get("diagonal") == "15.6 in"
```

`normalize(text)` standardizes whitespace, selected brand spellings, colors,
model suffixes and units. Keyboard layout corrections require an exact vocabulary
match. Display units are preserved where possible. For example, `0,5 литра`
becomes `0.5 L` and `parse("0,5 литра").get("volume")` returns `"500 ml"`.

`parse(text)` returns an immutable `Product`. It keeps `original`, `normalized`,
`category`, `brand`, `model`, `series`, `compatible_with` and a tuple of `specs`.
Each spec quotes the **normalized** title. Use `extract(text)` for evidence in
the original input. The comparison APIs still operate on their supplied inputs.

Use `get(field)` for one exact value. Missing fields, conflicting values and
constraints such as `at least 128 GB` return `None`. Inspect `specs` for the
individual values and operators or serialize everything with `to_dict()`.
The built-in vocabulary focuses on phones, cases and computer hardware.
Inferred brands and categories are hints. Unknown brands and ambiguous memory
labels may need catalog-specific review. All rules run offline.

### SKUs and local dictionaries

```python
from speceq import Parser, parse

phone = parse("Samsung Galaxy S23 Ultra SM-S918B/DS 256GB")
assert phone.sku == "SM-S918B/DS"
assert phone.model == "Galaxy S23 Ultra"
assert parse("Case for Galaxy S23 SKU: 00123").sku == "00123"

parser = Parser(
    brands={"Xiaomi": ["шаоми", "сяоми"]},
    categories={"laptop": ["ноут", "ноутбук"]},
)
item = parser.parse("ноут шаоми 16GB RAM")
assert (item.brand, item.category) == ("Xiaomi", "laptop")

titles = ["ноут шаоми 16GB RAM", "Apple iPhone 15"]
assert [p.brand for p in parser.parse_many(titles)] == ["Xiaomi", "Apple"]
```

`sku` preserves spelling and leading zeros. Explicit labels such as `SKU`,
`артикул` and `P/N` take priority and require a digit in the code.
Without a label, SpecEq looks for a single uppercase alphanumeric code
of 6–64 characters with at least two letters and two digits. This heuristic
can also pick up manufacturer model numbers. Missing or competing candidates
return `None`. Verify inferred codes before using them as catalog keys.

Each parser matches canonical names and aliases against the original text,
ignoring case and repeated whitespace. Longer aliases win at the same
position. Local matches take priority over built-ins for that field.
Assigning one alias to different names raises `ValueError`. Multiple distinct
local matches in a title return `None` for that field. Dictionaries stay local
to the parser and leave `normalize()` unchanged.

Use `from speceq import parse_many` for the default dictionaries.
Both versions accept an iterable of strings and yield one product per input
in order, including duplicates. Use `list(parse_many(titles))` to collect results.

### Custom numeric attributes

Available since **0.6.0**. Define a base `unit` for each field. Each entry
in the optional `units` mapping multiplies the input by a constant to get the
base value. The base unit itself always has factor 1.

```python
from speceq import Parser

parser = Parser(
    attributes={
        "pressure": {"unit": "bar", "units": {"бар": 1, "kPa": 0.01, "MPa": 10}},
        "voltage": {"unit": "V", "units": {"В": 1, "mV": 0.001, "kV": 1000}},
    }
)

item = parser.parse("Компрессор 0,8 MPa 220 В")
assert item.get("pressure") == "8 bar"
assert item.get("voltage") == "220 V"
assert parser.compare("7-9 bar", "800 kPa").is_match

pair = parser.compare_products(
    "Компрессор 8 бар 220 В",
    "Компрессор 790 kPa 110 V",
    ignore=["voltage"],
    tolerance={"pressure": 0.1},
    required=["pressure"],
)
assert pair.is_match
assert pair.relation == "unknown"
```

The same configuration applies to `parser.parse_many()` and `parser.compare_many()`.
Tolerances use the base unit. A matching custom field can establish specification
agreement without a known category. Product identity still requires separate
evidence. The module-level functions keep their built-in vocabulary.

Use unique field names and positive finite numeric factors. Custom unit symbols
are case-sensitive. Register each accepted spelling explicitly. Built-in power
units distinguish `mW` from `MW` and `мВт` from `МВт`. Common catalog spellings
such as `kg` and `KG` remain interchangeable.

```python
from speceq import Parser

parser = Parser(attributes={"voltage": {"unit": "V", "units": {"mV": 0.001, "MV": 1000000}}})
assert parser.compare("1000 mV", "1 V").is_match
assert parser.compare("1 mV", "1 MV").has_conflict
```

The parser rejects conflicting definitions and attempts to redefine built-in
fields or unit aliases. Only multiplication is supported. Conversions requiring
an offset, such as Celsius to Fahrenheit, are outside this API.

## Compare product cards

Use `compare_products(left, right)` with two listing titles. It checks both
directions. Reversing the inputs preserves the decision and swaps the evidence
in `expected` (left) and `actual` (right).

```python
from speceq import compare_products

a = "Apple iPhone 15 Pro 256GB Natural Titanium"
b = "Смартфон Apple iPhone 15 Pro 256 ГБ Titanium"
assert compare_products(a, b).is_match
assert compare_products("SSD 1 TB", "HDD 1 TB").has_conflict
assert compare_products("iPhone 15", "iPhone 15 128 GB").is_unknown
```

A detected conflict wins. Otherwise missing fields on either side give
`unknown`. With the built-in vocabulary, a match requires a recognized model or a shared category with a
substantive specification. A shared capacity alone gives `unknown`. Category
rules cover selected phones, drives, monitors, laptops, TVs, headphones,
coffee and tea. Unsupported attributes may go unnoticed. A match means the
recognized specifications agree, not a guarantee of identical SKUs.

### Product relationships

Starting in **0.5.0**, `compare_products()` returns a
`ProductResult` with the usual specification checks and three additional fields.

```python
from speceq import compare_products

pair = compare_products("iPhone 15 128GB", "iPhone 15 256GB")
assert pair.has_conflict
assert pair.relation == "variant"
assert pair.relation_reason == "Same model, different storage."
assert pair.differences == ["storage"]

pair = compare_products("SSD 1 TB", "SSD 1000 GB")
assert pair.is_match
assert pair.relation == "unknown"
```

`status` describes specification agreement. `relation` estimates how the
listings are connected. Both are symmetric. `relation_reason` explains the
decision in English. Use `relation` for branching. `differences` lists the names
of conflicting checks in sorted order. Missing specifications are excluded.
For bundles, the comparison uses the accessories explicitly listed in each title.
The same values are included in `to_dict()` and `speceq products` JSON.

| Relation | Left | Right | Interpretation |
| --- | --- | --- | --- |
| `same` | iPhone 15 128GB | Айфон 15 128ГБ | Matching recognized model and details, or a shared code with consistent checks |
| `variant` | iPhone 15 black | iPhone 15 white | Same model with a different configuration, condition or grade |
| `bundle` | iPhone 15 | iPhone 15 + charger | Same phone with different listed accessories |
| `related` | iPhone 15 | iPhone 15 Pro | Different models in a recognized family |
| `accessory` | iPhone 15 | Case for iPhone 15 | The named target matches the phone |
| `incompatible` | Galaxy S24 Ultra | Case for Galaxy S24 | The named target differs from the phone |
| `unrelated` | iPhone 15 | Galaxy S24 | Distinct brands or categories |
| `unknown` | Смартфон Apple | iPhone 15 | Insufficient or ambiguous identity evidence |

These are rule-based suggestions for review. Model recognition covers selected
phones and computer hardware. SKU candidates can be manufacturer codes shared
by different listings. Accessory checks compare model names only and cannot
verify physical fit. Two cases for the same phone can be different products.

#### Bundles and condition

```python
from speceq import compare_products, parse

offer = parse("iPhone 15 + чехол + зарядка")
assert offer.category == "phone"
assert offer.get("bundle") == "case + charger"
assert compare_products("iPhone 15", offer.original).relation == "bundle"
assert compare_products("iPhone 15", "Чехол для iPhone 15").relation == "accessory"
assert compare_products("iPhone 15 new", "iPhone 15 open box").differences == ["condition"]
assert compare_products("iPhone 15 Grade A", "iPhone 15 Grade B").relation == "variant"
assert compare_products("iPhone 15", "Case for iPhone 15/16").relation == "unknown"
```

Parsing and product comparison recognize simple add-on lists after a supported
phone model, including cases, chargers, cables and screen protectors. Order
doesn't matter. A bundle difference describes what the sellers mention.
Check the package contents before assuming an unlisted item is absent.
Grades A, B and C are compared literally, without inferring a seller's grading scale.

#### Identifier priority

The strongest identifier present on both sides takes priority for identity.

1. **GTIN** includes EAN and UPC. Use a labeled, uninterrupted number.
   SpecEq checks the length and [GS1 check digit](https://ref.gs1.org/standards/genspecs/10.0.0/#page=410)
   and compares 14-digit representations. This does not verify registration.
2. **MPN** includes `P/N`, `Part No.` and `Part Number`. Letter case is ignored.
3. **SKU** includes `артикул` and `арт.`. Case and leading zeros matter.
   Only use SKU matches within a shared catalog namespace.

Codes must contain a digit. Invalid barcodes are ignored. Multiple distinct
codes at the deciding level give `unknown`. A weaker code cannot override a
disagreement. Different codes can still describe variants of one model.
Matching GTIN or MPN with conflicting product details gives `unknown` for review.
An accessory and its target are checked separately before identity matching.

```python
from speceq import compare_products

pair = compare_products("EAN 4006381333931 SKU 01", "GTIN 04006381333931 SKU 02")
assert pair.relation == "same"
assert pair.relation_reason == "Matching GTIN."

pair = compare_products("MPN AB-12 128GB", "P/N ab-12 256GB")
assert pair.relation == "unknown"
assert pair.relation_reason == "Matching MPN conflicts with storage."
```

Only the relationship calculation separates labeled codes from the titles.
The original specification checks still see the full input, so `status` and
`differences` can reflect code differences even when a stronger identifier matches.

## Dataset audit and negative mining

Available since 0.7.0. These functions use the same
directional checks as `compare()`. All three accept `parser=`, `ignore=`,
`tolerance=` and `required=`.

### Review binary labels

Pass triples of query, title and relevance label. Use integer 1 or `True`
for relevant, 0 or `False` for irrelevant. Convert CSV label strings to
integers first. The iterator yields only rows that need review.

```python
from speceq import audit

rows = [
    ("DDR4", "DDR5", 1),
    ("SSD 1TB", "SSD 1000GB", 0),
    ("SSD 1TB", "SSD", 1),
]
issues = list(audit(rows))
assert [(i.index, i.result.status) for i in issues] == [(0, "conflict"), (1, "match")]
assert issues[0].result.conflicts[0].attribute == "ddr"
```

A positive with a conflict or a negative with matching requirements is
flagged. A match can leave other reasons for irrelevance, so review the
evidence before changing labels. Unknown results are skipped. Each
`AuditIssue` retains the zero-based row index, query, title, boolean label
and full `Result`. Repeated queries are grouped within blocks of up to
256 rows. Input order and duplicates are preserved.

For pandas, pass `df[["query", "title", "label"]].itertuples(index=False, name=None)`.
For Polars, pass `df.select("query", "title", "label").iter_rows()`.

### Find contradictory labels and summarize a dataset

Enable `check_duplicates` to catch the same query and title labeled both
ways, even when SpecEq cannot decide whether they match.

```python
from dataclasses import asdict
from speceq import AuditSummary, audit

rows = [
    ("SSD 1TB", "SSD", 1),  # missing capacity
    ("DDR4", "DDR5", 1),  # positive with a conflict
    ("SSD 1TB", "SSD", 0),  # contradicts row 0
    ("coffee 1 kg", "coffee 1000 g", 0),  # negative with matching specs
]
summary = AuditSummary()
for issue in audit(rows, check_duplicates=True, summary=summary):
    if issue.conflicts_with is not None:
        print("Review both rows", issue.conflicts_with, issue.index)

assert asdict(summary) == {
    "total": 4,
    "flagged": 3,
    "unknown": 2,
    "positive_conflicts": 1,
    "negative_matches": 1,
    "contradictory_pairs": 1,
    "conflicts_by_attribute": {"ddr": 1},
}
```

Counters update as you consume the iterator. Use a fresh summary per dataset.
`flagged` counts each reported row once even when both reasons apply.
The attribute breakdown counts conflicting checks on positive rows, so one
row can contribute to multiple fields.

Duplicate tracking is off by default to keep memory bounded. Enabling it
stores one entry per distinct, exact `(query, title)` pair for the duration
of the scan. The first opposite label points to the first occurrence via
`conflicts_with`. Further repeats still undergo the ordinary label check.

### Mine hard negatives from a catalog

```python
from speceq import mine_negatives

titles = ["SSD 256 GB black", "SSD 512 GB black", "SSD 512 GB white", "SSD black"]
negatives = mine_negatives("SSD 256 GB black", titles, limit=5)
assert [n.index for n in negatives] == [1]
assert negatives[0].result.conflicts[0].attribute == "storage"
```

Candidates must share a product word with the query after removing its
recognized specifications. A query containing only a capacity or color
returns no candidates. Each selected title has one reported conflict and
no unknown checks. Rules may stop at the first conflict, so other differences
can still exist.

`mine_negatives()` returns up to `limit` (default 10) distinct original titles.
Each `Negative` includes the zero-based index, title, similarity and full
`Result`. Similarity is the Jaccard overlap of the two sets of case-folded
words and numbers, with letters and digits split into separate tokens.
Use `min_similarity` to set an inclusive threshold from 0 to 1 (default 0).
Ties favor earlier rows. The scan keeps one candidate block and the top
results in memory. Use `python benchmarks/datasets.py` to compare repeated
and unique query workloads.

### Generate synthetic hard negatives

Start with a single product title. Each candidate changes one explicit
characteristic and preserves the rest of the text.

```python
from speceq import generate_negatives

title = "iPhone 15 Pro 128GB Black"
variants = generate_negatives(title, seed=7, limit=2)
for variant in variants:
    change = variant.result.conflicts[0]
    print(variant.attribute, change.expected[0].source, change.actual[0].source)

# Restrict edits to complete source fragments from your own catalog.
only_storage = generate_negatives(title, replacements={"storage": ["256GB"]})
assert only_storage[0].title == "iPhone 15 Pro 256GB Black"
```

The default limit is three per title. The same title, integer `seed`
(default 0) and options reproduce the same choices regardless of input order.
The generator tries different fields first. Built-in alternatives cover
storage, RAM, mass, volume, count, power, battery capacity, frequency,
diagonal, grade and common English and Russian terms for color, condition,
material, sugar and caffeine. Numeric substitutions keep
the original unit spelling. In a memory pair such as `8/256 GB`, only the
second number can change.

Supply `replacements` to replace the defaults entirely, including for fields
defined with `Parser(attributes=...)`. Each value is an ordered sequence of
strings including the units where applicable. Equivalent values such as
`1 TB` and `1000 GB` cannot produce a negative.

Every variant is parsed again. The recognized fields must stay the same,
exactly one normalized value must change and only that check may conflict.
Every other active check must match. Ambiguous values, ranges and edits
that also change a pack total are skipped. The result can be shorter than
`limit` or empty. A synthetic example may describe a configuration
that the manufacturer has never sold.

### Prepare training pairs

Start with reviewed positives for a query. Mine from the training split,
then exclude known positives and selected titles when generating examples.
Both functions accept `exclude` as exact title strings. Use a set for
repeated calls. Excluded titles do not consume the limit.

```python
from speceq import generate_negatives, mine_negatives

query = "SSD 256 GB black"
positives = {query, "SSD 256GB black"}
catalog = [query, "SSD 512 GB black", "SSD 256 GB white", "SSD 512 GB black with case"]
mined = mine_negatives(query, catalog, min_similarity=0.5, exclude=positives)
synthetic = generate_negatives(
    query,
    seed=7,
    exclude=positives | {n.title for n in mined},
    replacements={"storage": ["512 GB", "1 TB"]},
)
training = [(query, title, 1) for title in sorted(positives)]
training += [(query, n.title, 0) for n in mined + synthetic]
assert [n.title for n in synthetic] == ["SSD 1 TB black"]
assert len(training) == 5
```

Here the query is itself a complete product title. For shorter search
queries, compare each generated title against the actual query before
assigning a label. A change to an unrequested field can still be relevant.

## Pandas and Polars

[Install the optional integration](#installation) for the library you use.

Both functions accept eager DataFrames from either library. Use
`compare_dataframe` for directional search and `compare_product_dataframe`
for symmetric comparisons. Each returns a new frame of the same type,
preserving row order, source columns and the pandas index.

```python
import pandas as pd
from speceq.integrations import compare_dataframe

df = pd.DataFrame(
    {
        "search_query": ["1 kg", "1 kg", "1 kg"],
        "product_name": ["1000 g", "500 g", None],
    }
)
out = compare_dataframe(df, query="search_query", title="product_name")
assert out["status"].tolist() == ["match", "conflict", "unknown"]
```

```python
import polars as pl
from speceq.integrations import compare_product_dataframe

cards = pl.DataFrame(
    {
        "catalog": ["SSD 1 TB", "Galaxy S23"],
        "supplier": ["HDD 1 TB", "Samsung Galaxy S23"],
    }
)
out = compare_product_dataframe(cards, left="catalog", right="supplier", prefix="spec_")
assert out["spec_status"].to_list() == ["conflict", "match"]
assert out["spec_relation"].to_list() == ["unrelated", "same"]
```

Both adapters add `status`, `is_match`, `has_conflict`, `is_unknown` and
`reason`. Starting in 0.5, product comparisons also add `relation`, `relation_reason` and
`differences` (comma-separated names, empty for no conflicts).
Reasons list conflicting or unresolved fields, or
`insufficient_evidence` when nothing was recognized. Matches have a null reason.
Blank, null or non-string inputs give `unknown` with `missing_input`. Use
`prefix=` to avoid overwriting existing names. The adapters evaluate aligned
rows in Python, caching up to 256 repeated pairs per call. They do not generate
a Cartesian product or require conversion between DataFrame libraries.

Both adapters accept `parser=` to reuse a configured parser across all rows.
Supply tolerances in the parser's base units.

```python
import pandas as pd
from speceq import Parser
from speceq.integrations import compare_product_dataframe

parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"kPa": 0.01}}})
df = pd.DataFrame({"left": ["8 bar"], "right": ["790 kPa"]})
out = compare_product_dataframe(df, parser=parser, tolerance={"pressure": 0.1})
assert out["status"].tolist() == ["match"]
```

## Comparison settings

Available since **0.6.0**. The same optional keywords work
with `compare`, `compare_many`, `compare_products`, `compare_dataframe` and
`compare_product_dataframe`.

```python
from speceq import compare, compare_products

pair = compare_products(
    "Monitor 23.8 inch Black",
    "Monitor 24 inch White",
    ignore=["color"],
    tolerance={"diagonal": 0.2},
    required=["diagonal"],
)
assert pair.is_match and pair.differences == []
assert pair.applied_rules == {
    "ignored": ["color"],
    "tolerance": {"diagonal": 0.2},
    "required": ["diagonal"],
}
assert compare("coffee 1 kg", "coffee 995 g", tolerance={"mass": 5}).is_match
assert compare("coffee", "coffee", required=["mass"]).is_unknown
assert compare_products("iPhone 15", "iPhone 15", required=["storage"]).is_unknown
```

Python results expose `applied_rules`. It includes ignored fields encountered,
required checks and tolerances evaluated for unequal readings, including those
outside the limit. The CLI and `to_dict()` include the field when nonempty.

- `ignore` removes fields from the checks. Product relationships use the same
  settings, so two color variants can count as `same` when color is ignored.
  Model and identifier checks remain active. Ignoring all available evidence gives `unknown`.
- `tolerance` accepts an inclusive absolute difference between two single exact
  values after unit conversion. Limits, ranges and alternatives keep their usual
  meaning. A pack total is skipped when a component is ignored or accepted by
  tolerance, unless the total has its own tolerance or is required.
- `required` requires a field in the candidate for search and on both sides for
  product comparisons. A missing or ambiguous value gives `unknown`. An explicit
  conflict still wins. An ignored field cannot be required or given a tolerance.

Use the following numeric fields and units for all three settings.

| Fields | Unit |
| --- | --- |
| `diagonal` | inches |
| `mass`, `total_mass` | g |
| `volume`, `total_volume` | ml |
| `storage`, `ram` | GB |
| `battery`, `frequency`, `power`, `count` | mAh, Hz, W, pieces respectively |

`ignore` and `required` also accept `color`, `material`, `condition`, `grade`,
`caffeine`, `sugar`, `shoe_size`, `tire`, `dimensions` and `viscosity`.
Pass one field name or an iterable of names. Unknown fields, conflicting
settings and negative or non-finite tolerances raise an error.

### Interfaces, panels and letter sizes

The 0.10 development version exposes these fields through `extract()`,
`parse().get()`, comparison checks, `ignore` and `required`.

| Field | Examples | Canonical values |
| --- | --- | --- |
| `storage_interface` | NVMe, Serial ATA, SAS | NVMe, SATA, SAS |
| `sata_version`, `pcie_version` | SATA III, PCI-E Gen 4, PCIe 4.0 | 3, 4, 4 |
| `panel_type` | IPS, VA, TN, OLED, QD-OLED, AMOLED, QLED | QD-OLED and WOLED map to OLED |
| `clothing_size` | T-shirt 2XL, Куртка XXL, talla M | XXS through 5XL, including XXL and XXXL |
| `usb_connector` | Type-C, USB-A, USB-B, Micro-USB, Mini-USB | USB-C, USB-A, USB-B, Micro-USB, Mini-USB |
| `video_connector` | HDMI, DP, DVI, VGA | HDMI, DisplayPort, DVI, VGA |
| `usb_version`, `hdmi_version`, `displayport_version` | USB 3.2, HDMI 2.1, DP 1.4 | 3.2, 2.1, 1.4 |
| `wifi_generation`, `bluetooth_version`, `thunderbolt_version` | Wi-Fi 6E, BT 5.3, Thunderbolt 4 | 6E, 5.3, 4 |

```python
from speceq import compare, parse

assert parse("SSD NVMe PCIe Gen4").get("pcie_version") == "4"
assert compare("T-shirt XXL", "Koszulka 2XL").is_match
assert compare('Monitor 27" IPS', 'Monitor 27" OLED').has_conflict
assert compare("USB 3.2", "USB-C").is_unknown
assert compare("HDMI", "HDMI + DisplayPort").is_unknown
```

Versions are exact advertised requirements. A difference does not establish
physical incompatibility. Multiple values of one field leave that check
unknown. SpecEq does not infer a storage protocol from M.2, a USB version
from the connector, or a numeric size from an apparel label. Letter sizes
require a recognized clothing or size term or a standalone size code.

## Shopping requirements

```python
from speceq import compare

assert compare("от 500 г до 1 кг", "750 g").is_match
assert compare("128 или 256 ГБ", "512 GB").has_conflict
assert compare("не менее 500 Вт", "0.6 kW").is_match
assert compare("кофе без кофеина", "coffee").is_unknown
assert compare("чехол iPhone 15", "case for iPhone 16").has_conflict
assert compare("black", "czarny").is_match
assert compare("EU 42", "US 9").is_unknown
```

In Python and JSON, each specification has an `operator`. Exact values use
`eq`, exclusions use `ne`, inclusive bounds use `ge` and `le`, and strict bounds
use `gt` and `lt`. A range produces two bounds with the original phrase as
evidence. Two numeric alternatives use `any`. A title offering multiple values
remains ambiguous even when one option satisfies the query.

## Reading the result

Use `compare` for field-level evidence and a three-way decision. It combines
explicit unit checks with 39 ordered catalog rules. These cover phone variants,
SIM types, electronics, brands and model codes, apparel sizes, tire indices,
optical powers, packaging and more. Contextual conflicts quote the entire pair
and identify the rule in `Check.attribute`. The first rule to fire wins.

Exactly one of these boolean properties is true. The same fields appear in CLI JSON.

| status | is_match | has_conflict | is_unknown |
| --- | --- | --- | --- |
| match | True | False | False |
| conflict | False | True | False |
| unknown | False | False | True |

Use `result.is_match` to select confirmed matches. Use `not result.has_conflict`
to keep both matches and candidates that need review.

```python
from speceq import compare_many

titles = ["1 kg", "500 g", "coffee"]
results = list(compare_many("coffee 1 kg", titles))
assert [r.is_match for r in results] == [True, False, False]
assert [r.has_conflict for r in results] == [False, True, False]
assert results[2].is_unknown
```

Pass a dictionary as `compare_many(query, titles, diagnostics=stats)` to
accumulate calls, hits and elapsed seconds for the contextual rules that run.
Each iterator reuses the 256 most recently evaluated titles. Diagnostics
use the sequential reference rules to keep per-rule counts and timings
meaningful. Cache hits and explicit conflicts skip these checks.

### Caching

The process keeps separate LRU caches of parsed queries and titles. Configure
`SPECEQ_QUERY_PARSE_CACHE_SIZE` (512), `SPECEQ_TITLE_PARSE_CACHE_SIZE`
(5000) and `SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH` (1024 characters) before
import. Set both sizes to zero to disable retention between calls. Inspect
`speceq.cache.parse_cache_stats()` or call `speceq.cache.clear_parse_cache()`
after importing `speceq.cache`.

Since 0.9, native `compare_many()`, `filter_results()`
and `rerank()` limit cache admission to the beginning of each scan. At the
default limit a scan of 6,000 distinct short titles caches the first 5,000.
The remaining titles bypass the cache and its hit/miss counters.

For native `compare_many()`, a separate LRU keeps up to 64 titles of
1,025–4,096 characters by default. Its capacity is capped at one sixteenth
of the title cache size, rounded down. Longer titles are processed in full
without retaining their native evidence. Setting
`SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH` explicitly disables the extra LRU and
uses your limit for all titles. Check `native_title` and `native_long_title`
in `parse_cache_stats()` for hits, misses and entry counts.

Product comparisons use the title cache for both inputs and share intermediate
rule results only within one pair. To measure local throughput, run
`python benchmarks/throughput.py` from a checkout with the desired version
installed. Optionally add `--csv pairs.csv` for a UTF-8 file with `query,title`
columns. The script reports the first pass after clearing parse caches and
the median of five subsequent passes, excluding CSV loading.

### Rust acceleration

Standard CPython 3.10–3.14 wheels are built for the following platforms.

| Platform | Architectures |
| --- | --- |
| Linux (glibc 2.28+) | x86-64, ARM64 |
| Alpine Linux (musl 1.2+) | x86-64, ARM64 |
| Windows | x86-64, ARM64 |
| macOS | Intel, Apple Silicon |

Use a current pip version so Alpine can select the musllinux wheel.
The platform wheels bundle the extension. A universal Python wheel remains
available when a compatible platform wheel is missing.

`compare_many()` prepares the query once in Python. Rayon workers process
raw titles outside the GIL, extracting attributes, quantities, ranges,
dimensions and model variants. They check explicit requirements and
evaluate up to 39 ordered conflict rules, stopping at the first conflict.
Since 0.8.0, prefilters narrow down candidate attribute
and model patterns. The original patterns verify each hit. When explicit
specifications already conflict, the comparison skips model and code parsing.
Later queries can still request those details for the same cached title.

The extension reuses identical frozen checks and results within each block,
preserving the exact source text. Creating Python objects requires the GIL.

Plain lists and tuples of at least 32 items are processed in blocks of up
to 256, in input order. Iterators remain lazy. Custom units and diagnostics
use the sequential comparison path.

Since 0.8.0, `parse()` and `parse_many()` use Rust for
built-in product metadata, SKU detection and specification extraction.
`parse_many()` parallelizes both normalization and product parsing. The first
call has a one-time cost to compile patterns. Python handles Unicode cleanup,
custom vocabularies and units, and unsupported rows. Both paths return the
same `Product` and `Spec` types. Run `python benchmarks/throughput.py` to
compare the first pass with repeated runs on the same inputs.

Some inputs, including ambiguous phone models and unsupported Unicode
characters, use the Python comparator for individual rows.

See the [performance report](benchmarks/performance.md) for reproducible CPU and memory measurements and an optional CUDA experiment.

The pool defaults to four workers capped by available CPUs. Set
`SPECEQ_THREADS=1` before starting Python for a single-threaded baseline.
Run the benchmark in a new process for each thread count. Since 0.9,
pools larger than eight workers use coarser tasks to limit memory
usage per block. The thread count is an upper bound.
Use `python benchmarks/throughput.py --batch` to measure a single query
after clearing the parse caches, then six queries with warm caches.
The cold measurement excludes one-time initialization. Two additional warm
runs compare synthetic SSD titles with repeated or distinct capacities.
Each title has a unique SKU and the same color. The separate native timing
measures the raw batch call, including conversion to intermediate rows.

Set `SPECEQ_DISABLE_NATIVE=1` before starting Python to compare the same
installation in pure Python mode. Add `--callers 4` to the batch benchmark
to measure four independent queries sharing one Rayon pool.

## Decision rules

- `match` means every extracted query field has one matching value in the title.
- `conflict` means a field disagrees or a contextual rule detects a mismatch.
  A conflict takes priority over missing evidence.
- `unknown` covers missing fields, multiple distinct values for one field,
  and queries without recognized specifications. Keep these candidates for further review.

The comparison is directional. Extra title attributes are ignored unless they trigger a contextual conflict.

```python
from speceq import compare_many, extract

titles = ["8/128 GB", "8/256 GB", "phone"]
print([r.status for r in compare_many("256 GB", titles)])
# ['conflict', 'match', 'unknown']
print(extract("12 × 0,33 л"))
```

`compare_many` parses the query once and yields results in order.
`extract` returns immutable Spec objects. Each contains attribute, normalized
value as a string, canonical unit and exact source text. Use `result.to_dict()`
for JSON serialization.

## Supported inputs

| Field | Examples | Convention |
| --- | --- | --- |
| Storage and RAM | 8/256 GB, 16 GB RAM, ОЗУ 8 ГБ, 1 ТБ | unlabelled GB means storage, 1 TB = 1000 GB |
| Mass and volume | 250 g, 0,25 кг, 750 мл, 1.5 L | grams and milliliters |
| Packs | 6x500ml, 500 мл × 6, 12 pcs, 12 шт, 12 Stück, 12 uds, 12 szt | explicit multipliers preserve unit size, count and total |
| Dimensions | 20×30 см, 200x300x10 mm | ordered axes, one trailing unit, millimeters |
| Tires and oil | 205/55R16, 5W-30 | compare the whole designation |
| Power, frequency, battery | 2 кВт, 120 Hz, 5000 mAh | W, Hz, mAh |
| Diagonal | до 15 дюймов, 17.3", 24 Zoll | inches |
| Attributes | refurbished, wie neu, como nuevo, jak nowy, navy blue, cuero auténtico, skóra syntetyczna | selected condition, color and material labels |
| Ingredients | decaf, без сахара, sin cafeína | explicit presence or absence |
| Accessories | iPhone 15 case, защитное стекло Pixel 8 | type and target model |
| Footwear | Nike men's shoes EU 42, Nike US 8.5 | limited adult Nike size tables |

### Scope and limitations

SpecEq checks recognized fields only. Two unrelated products with the same
capacity can match. Model and accessory rules cover selected families only.
Model-only queries with no detected conflict can return unknown. A small
unlabelled memory capacity may be RAM instead of storage. Arbitrary logical
expressions, unitless model numbers, thousands separators, binary storage
units and mixed bundles beyond the phone add-ons above are outside the supported
grammar. A decimal comma and a decimal point have the same meaning. Explicit
fields use exact equality unless constrained. Validate on your own catalog before
automatically discarding results.

## Command line

```console
speceq compare "6 x 500 ml" "3 x 1 L"
speceq products "SSD 1 TB" "HDD 1 TB"
speceq products "Monitor 23.8 inch Black" "Monitor 24 inch White" --ignore color --tolerance diagonal=0.2 --required diagonal
speceq normalize "Айфон15про 256гб"
speceq parse "Samsung Galaxy S24 8/256 GB"
speceq batch examples/pairs.csv
```

`normalize` prints plain text. `parse`, `compare` and `products` print JSON.
Batch mode reads UTF-8 CSV with a header
containing `query,title` and streams one JSON object per row with the CSV line
number. A conflict is a valid result. Input errors exit with code 2.
Earlier rows may already have been written when a malformed row is encountered.

## Roadmap

Versions track engineering milestones. The core stays usable offline without model downloads.

| Milestone | Status | Goal and completion criteria |
| --- | --- | --- |
| 0.1 · Core | Implemented | Explain match, conflict and unknown outcomes through Python, CLI and CSV. Run 39 ordered catalog rules. |
| 0.2 · Search requirements | Implemented | Recognize ranges, limits, alternatives, accessory models, exclusions, colors, materials, condition, selected shoe sizes and terms in five languages. |
| 0.3 · Catalog comparison | Implemented | Compare two titles symmetrically. Support optional pandas and Polars integrations with missing-value, order and index tests. |
| 0.4 · Parsing and normalization | Implemented | Parse titles, memory roles and candidate SKUs. Support local dictionaries and streaming batches. Test repeated normalization and ambiguous inputs. |
| 0.5 · Product relationships | Implemented | Explain eight symmetric relationships, prioritize identifiers and compare bundles, condition and grades. Flag ambiguous targets in Python, CLI and DataFrames. |
| 0.6 · Custom rules and policies | Implemented | Explain applied comparison settings and reuse custom attributes, unit aliases and conversions in Python and DataFrames. |
| 0.7 · Dataset audit and generation | Implemented | Audit labels, find contradictions, summarize issues, mine real titles and generate reproducible synthetic negatives with one verified field change. |
| 0.8 · Search filtering and reranking | Implemented | Safe and strict filtering, stable reranking and lightweight Rust decisions. Measured filtering losses and Recall@3 on 60 synthetic search pools in five languages. |
| 0.9 · Performance | Implemented | Combine native normalization and parsing, support more Latin characters, limit cache churn and allocate comparison data on demand. [Performance measurements](benchmarks/performance.md) cover latency, throughput and memory. |
| 0.10 · Comparison quality | Implemented | [5,000 synthetic pairs and automatic scoring](benchmarks/quality/README.md). Check development decisions in CI. Improve comparisons of PCs, displays, portable storage, interfaces and apparel sizes. |
| 1.0 · Stable release | Planned | Independently review labels, evaluate held-out families and publish quality and throughput results. Ship a demo, versioned docs and a verified PyPI package. |

### Longer-term directions

| Target | Question to validate |
| --- | --- |
| 1.1 · Domain extensions | Can independently installed rule packs handle specialist categories such as tires and footwear? |
| 1.2 · Catalog quality | Can we flag missing fields, impossible values and disagreements between titles and structured data? |
| 1.3 · Compatibility | Does a specific accessory or replacement part fit the target device under documented rules? |
| 1.4 · Multilingual knowledge base | Can contributors maintain versioned aliases, translations and regional units with per-language tests? |
| 2.0 · Optional machine learning | Can a small CPU classifier resolve unknown categories or relationships on held-out families while preserving explicit conflicts? Measure accuracy, coverage, latency and memory against rules alone. |

### Validation before 1.0

- [x] Test Python and JSON evidence, ambiguous titles and exact boundaries.
- [x] Verify card order reversal and optional DataFrame backends.
- [ ] Review new diagonal, color and condition conflicts on independently labeled data.
- [x] Validate isolated installations with and without optional integrations.

The source archive includes ROADMAP.md with field-level goals and shoe sizing sources.

## Development

Create and activate a virtual environment. With pip 25.1 or later run

```console
python -m pip install -e ".[pandas,polars]" --group dev
python -m pytest
ruff check .
ruff format --check .
mypy src
python -m build
twine check --strict dist/*
```

Run `python benchmarks/search.py` to compare both search helpers against
equivalent operations with `compare_many()` on cold and warm parse caches.
Use `--csv pairs.csv` to include a local UTF-8 dataset with `query,title` columns.

Hatchling builds the portable Python distribution. To build a local
platform wheel with Rust, use a stable Rust toolchain and a linker, then run
the following commands in the repository root.

```console
python -m pip install "maturin>=1.8,<2"
maturin build --release --locked --out dist -i python
python -m pip install --no-index --find-links dist --force-reinstall speceq
python -c "from speceq import speceq_native; print(speceq_native.__file__)"
```

The tests use synthetic examples. Regression tests measure expected behavior on
those cases and do not estimate accuracy on a production catalog.

MIT licensed. See LICENSE.
