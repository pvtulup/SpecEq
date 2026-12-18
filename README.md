# SpecCheck

Explain numeric mismatches between a shopping query and a product title.
Pure Python 3.10+, no runtime dependencies, English and Russian unit aliases.

A search engine can rank a 128 GB phone highly for a 256 GB query. SpecCheck
shows which requested fields disagree and quotes the evidence for each decision.
Use it after retrieval, before ranking or manual review.

## Quick start

From a checkout, run `python -m pip install .`.

```python
from speccheck import compare

result = compare("Pixel 8 256 ГБ", "Pixel 8 128 GB")
assert result.status == "conflict"
issue = result.conflicts[0]
print(issue.attribute, issue.expected[0].source, issue.actual[0].source)
# storage 256 ГБ 128 GB

assert compare("coffee 1 kg", "кофе 1000 г").compatible is True
assert compare("coffee 1 kg", "coffee").compatible is None
```

| Query | Title | Status | Evidence |
| --- | --- | --- | --- |
| 6 × 500 ml | 0,5 л × 6 | match | 6 units, 500 ml each, 3000 ml total |
| 6 × 500 ml | 3 × 1 L | conflict | same total, different count and unit volume |
| 8/256 GB | 256 GB | unknown | missing RAM |
| 205/55 R16 | 205/60 R16 | conflict | different tire profile |
| 1 TB | 1000 GB | match | decimal storage units |
| 128 GB | 128 GB or 256 GB | unknown | multiple storage values |

## Decision rules

- `match` means every extracted query field has one matching value in the title.
- `conflict` means at least one field has a single, different value on each side.
  A conflict takes priority over missing evidence.
- `unknown` covers missing fields, multiple distinct values for one field,
  and queries without recognized specifications. Keep these candidates for further review.

The comparison is directional. Extra title attributes are ignored. The
`compatible` property maps these outcomes to True, False and None.
Use `result.compatible is False` when filtering explicit conflicts.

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

### Scope and limitations

SpecCheck checks recognized fields only. Two unrelated products with the same
capacity can match. Use separate category, model and accessory checks. Free-form
ranges, negations, unitless model numbers, thousands separators, binary storage
units and bundles with several different products are outside the supported
grammar. A decimal comma and a decimal point have the same meaning. The parser
uses exact equality, without tolerances. Validate on your own catalog before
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
