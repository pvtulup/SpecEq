# Catalog quality

[All guides](README.md) · [Card format](catalog.md) · [API](api.md)

Available in SpecEq 1.2. Use a title string or a mapping with
`title`, `description`, `category`, `brand`, `model`, `sku`, `gtin`, `mpn`
and an `attributes` mapping. All fields are optional. Values are strings
or `None`. Put measurements under `attributes` with their units.
Pass the same `parser=Parser(...)` to all three operations for local
aliases and units. Results are JSON-friendly dictionaries.

```python
from speceq import enrich, profile, validate

reference = profile(["phone 150 g", "phone 200 g"])
card = {
    "title": "Apple iPhone 15 Pro 256GB Black",
    "brand": "Samsung",
    "attributes": {"storage": "128 GB", "mass": "15 kg"},
}

report = validate(card, required=["color", "storage"], reference=reference)
assert report["missing"] == ["color"]
assert report["conflicts"]["storage"] == {"title": "256 GB", "card": "128 GB"}
assert report["outliers"] == ["mass"]

filled = enrich(card, reference=reference)
assert filled["attributes"]["color"] == "black"
assert filled["attributes"]["storage"] == "128 GB"
assert "color" not in card["attributes"]
```

## Validate a card

- `missing` tracks required structured fields, even when the title
  suggests a value. Require individual attributes by name, e.g. `"mass"`.
  Include `"title"` to require a nonblank title.
- `conflicts` shows normalized values by source. Equivalent measurements
  agree. A discrepancy invites review, particularly when a description
  mentions related products. A model code alone never supplies a seller SKU.
- `invalid` includes failed GTIN checksums, unreadable explicit attributes
  and zero storage, memory, mass, volume, diagonal, pack count or battery
  capacity. Unrecognized free text alone provides no evidence.
- `ambiguous` covers multiple distinct readings or non-exact constraints.
- `quality_score` is the fraction of detected or required fields without
  the four issues above. Each field counts once. With no evidence and no
  requirements the score is `None`. A sparse card may score 1.0, so set
  `required` for completeness checks.
- `outliers` lists unusual numeric values for the same known category and
  canonical unit in `reference`. These warnings do not reduce the score.
  See [automatic checks](#automatic-checks) for the sample-size rules.

Some expressions for alternatives, included items, compatible models and
supported maxima are excluded from quality evidence. This is heuristic.
Descriptions mixing several components or net and shipping weights may
still trigger review. Seller-specific codes in descriptions can be missed.
See the [independent LLM review and measurements](../benchmarks/quality/1.2.md).

## Fill missing values

`enrich()` returns a new mapping with a separate attributes dictionary.
It applies the same `suggestions` returned by validation. A field must be
blank, exact, consistent across sources, and readable as a standalone
structured value. Reference outliers are excluded. Existing nonempty
values are preserved even when invalid. Review conflicts separately.

## Profile a catalog

`profile(cards)` reads an iterable once in blocks of up to 1,024 cards.
The output is keyed by case-folded category. The empty key holds unknown
or conflicting categories. Each group has a card `count` and a `fields`
mapping. For example, `reference["phone"]["fields"]["mass"]` contains

- `filled` for nonempty structured entries, including invalid ones
- `count` and `coverage` for usable values from any source and the fraction
  of category cards they cover
- `invalid`, `ambiguous` and `conflicts` for issue counts
- `ranges` for observed numeric bounds per canonical unit, such as
  `{"g": [150.0, 200.0]}`
- `bounds` for robust limits when enough usable measurements exist

## Automatic checks

```python
from speceq import profile, validate

catalog = [f"phone {n} g" for n in range(150, 190)] + ["phone 15 kg"]
ref = profile(catalog, min_samples=30, required_coverage=0.90)
assert ref["phone"]["required"] == ["mass"]
assert validate("phone", reference=ref)["missing"] == ["mass"]
assert validate("phone 5 kg", reference=ref)["outliers"] == ["mass"]
assert validate("phone", reference=ref, required=[])["missing"] == []
```

By default a known category needs 30 cards. Its `required` list contains
fields with usable evidence on at least 90% of all cards, including text
evidence. Category, SKU, MPN and GTIN are excluded. This estimates common
fields, not a seller's contractual requirements. `validate` uses that list
when `required` is omitted or `None`. Passing your own list replaces it.
An empty list disables inferred requirements while keeping anomaly checks.
Missing refers to the structured field even when text could fill the gap.

Each field and unit separately needs `min_samples` usable measurements
(integer, at least 4). Below that threshold, or with an older profile,
validation falls back to the observed min/max. This fallback can flag
legitimate variants in small samples. Unknown categories do not trigger
automatic checks.

For positive quartiles, limits are Tukey fences on a logarithmic scale.
With Q1 and Q3 the 25th and 75th percentiles, divide Q1 and multiply Q3
by `(Q3 / Q1) ** 1.5`. For equal positive quartiles use a factor of two
to tolerate small variations. For nonpositive Q1 use ordinary additive
fences of 1.5 interquartile ranges. Boundaries are inclusive. These are
review hints. Mixtures of product families may hide real errors, and
legitimate rare variants can fall outside the limits.

The counts and min/max are exact. Quartiles use up to 2,048 measurements
per category, field and unit. Beyond that size a seeded reservoir sample
keeps memory bounded per group. Reordering a large input can change the
estimated limits. Use representative data and the same parser for both
profiling and validation.

No results are stored per listing. Memory scales with the block and the
number of distinct categories, fields and units. The native parser
extracts exact values directly and parallelizes blocks. Rust also computes
coverage decisions and quartile bounds in one call per category. Python handles
source reconciliation, reporting and unsupported inputs. No ML inference
is involved.

For a reproducible speed and output check run
`python benchmarks/catalog_quality.py` with the current wheel installed,
then repeat with `SPECEQ_DISABLE_NATIVE=1`. The benchmark uses 5,000
unique synthetic multilingual titles, clears parse caches between three
passes and reports median throughput and a digest of sorted JSON.
It also compares observed ranges and quartile limits on seeded log-normal
phone and laptop weights. Each reference has 1,000 normal draws and 30
hundredfold errors. Each evaluation has 1,000 fresh normal draws and 200
tenfold errors in both directions combined. These synthetic probes do
not estimate a real catalog's false alarm rate.
