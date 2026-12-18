# SpecCheck

Explain specification and model mismatches between a shopping query and a product title.
Pure Python 3.10+, no runtime dependencies. Selected terms in English, Russian,
German, Spanish and Polish.

**[Roadmap and release goals](ROADMAP.md)** · [Changelog](CHANGELOG.md)

A search engine can rank a 128 GB phone highly for a 256 GB query. SpecCheck
shows which requested fields disagree and quotes the evidence for each decision.
Use it after retrieval, before ranking or manual review.

## Quick start

From a checkout, run `python -m pip install .`.

```python
from speccheck import compare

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

## Shopping requirements

```python
from speccheck import compare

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
from speccheck import compare_many

titles = ["1 kg", "500 g", "coffee"]
results = list(compare_many("coffee 1 kg", titles))
assert [r.is_match for r in results] == [True, False, False]
assert [r.has_conflict for r in results] == [False, True, False]
assert results[2].is_unknown
```

Pass a dictionary as `compare_many(query, titles, diagnostics=stats)` to
accumulate calls, hits and elapsed seconds for the contextual rules that run.
Each iterator reuses the 256 most recently evaluated titles. Cache hits and
conflicts resolved by explicit fields skip contextual rule evaluation.

### Caching

The process keeps separate LRU caches of parsed queries and titles. Configure
`SPECCHECK_QUERY_PARSE_CACHE_SIZE` (512), `SPECCHECK_TITLE_PARSE_CACHE_SIZE`
(5000) and `SPECCHECK_PARSE_CACHE_MAX_TEXT_LENGTH` (1024 characters) before
import. Set both sizes to zero to disable retention between calls. Inspect
`speccheck.cache.parse_cache_stats()` or call `speccheck.cache.clear_parse_cache()`
after importing `speccheck.cache`.

## Decision rules

- `match` means every extracted query field has one matching value in the title.
- `conflict` means a field disagrees or a contextual rule detects a mismatch.
  A conflict takes priority over missing evidence.
- `unknown` covers missing fields, multiple distinct values for one field,
  and queries without recognized specifications. Keep these candidates for further review.

The comparison is directional. Extra title attributes are ignored unless they trigger a contextual conflict.

```python
from speccheck import compare_many, extract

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
| Packs | 6x500ml, 500 мл × 6, 12 pcs, 12 шт | explicit multipliers preserve unit size, count and total |
| Dimensions | 20×30 см, 200x300x10 mm | ordered axes, one trailing unit, millimeters |
| Tires and oil | 205/55R16, 5W-30 | compare the whole designation |
| Power, frequency, battery | 2 кВт, 120 Hz, 5000 mAh | W, Hz, mAh |
| Diagonal | до 15 дюймов, 17.3", 24 Zoll | inches |
| Attributes | refurbished, navy blue, натуральная кожа | selected condition, color and material labels |
| Ingredients | decaf, без сахара, sin cafeína | explicit presence or absence |
| Accessories | iPhone 15 case, защитное стекло Pixel 8 | type and target model |
| Footwear | Nike men's shoes EU 42, Nike US 8.5 | limited [size tables](ROADMAP.md) |

### Scope and limitations

SpecCheck checks recognized fields only. Two unrelated products with the same
capacity can match. Model and accessory rules cover selected families only.
Model-only queries with no detected conflict can return unknown. A small
unlabelled memory capacity may be RAM instead of storage. Arbitrary logical
expressions, unitless model numbers, thousands separators, binary storage
units and bundles with several different products are outside the supported
grammar. A decimal comma and a decimal point have the same meaning. Explicit
fields use exact equality unless constrained. Validate on your own catalog before
automatically discarding results.

## Command line

```console
speccheck compare "6 x 500 ml" "3 x 1 L"
speccheck batch examples/pairs.csv
```

The first command prints JSON. Batch mode reads UTF-8 CSV with a header
containing `query,title` and streams one JSON object per row with the CSV line
number. A conflict is a valid result. Input errors exit with code 2.
Earlier rows may already have been written when a malformed row is encountered.

## Development

Create and activate a virtual environment. With pip 25.1 or later run

```console
python -m pip install -e . --group dev
python -m pytest
ruff check .
ruff format --check .
mypy src
python -m build
twine check --strict dist/*
```

The tests use synthetic examples. Regression tests measure expected behavior on
those cases and do not estimate accuracy on a production catalog.

MIT licensed. See LICENSE.
