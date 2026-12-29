# Public Python API

[All guides](README.md) · [Examples](../README.md#quick-start)

Import the names below from `speceq`. The top level exposes 15 operations,
10 classes and the `Relation` type alias. Choose by the question you need to answer.

| Question | Entry point | Output |
| --- | --- | --- |
| How can I standardize this text? | `normalize(text)` | A string |
| Which specifications occur in the input? | `extract(text)` | A tuple of `Spec` objects with original source fragments |
| What product does this title describe? | `parse(text)`, `parse_many(titles)` | A `Product` or an iterator of products. Source fragments refer to normalized text |
| Does this title meet my requirements? | `compare(query, title)`, `compare_many(query, titles)` | A `Result` or an iterator of results with `Check` evidence |
| How are two listings related? | `compare_products(left, right)` | A symmetric `ProductResult` with a `Relation` and an explanation |
| Which fields need review? | [`validate(card)`](quality.md) | A report of missing, conflicting, ambiguous, invalid and unusual fields |
| How can I fill gaps? | [`enrich(card)`](quality.md) | A copy with safe suggestions applied |
| How complete is my catalog? | [`profile(cards)`](quality.md) | Field statistics and observed ranges by category |
| Which candidates should I keep? | `filter_results(query, titles)` | A list in input order. Safe mode retains unknowns |
| Which should I show first? | `rerank(query, titles)` | All candidates, stably grouped by match, unknown and conflict |
| Which labels need review? | `audit(rows)` | An iterator of `AuditIssue` objects. An optional `AuditSummary` accumulates counts as you iterate |
| Can I find hard negatives in a catalog? | `mine_negatives(query, titles)` | A list of `Negative` objects with index and similarity |
| Can I construct hard negatives from one listing? | `generate_negatives(title)` | A list of `SyntheticNegative` objects with the changed attribute |

## One configuration across operations

Use `Parser` for [local vocabulary and units](catalog.md#custom-numeric-attributes).
Its five methods share their arguments with the corresponding top-level calls.
Use `parser.parse`, `parser.parse_many`, `parser.compare`, `parser.compare_many`
and `parser.compare_products`. Search, dataset and DataFrame functions accept
the same instance as `parser=`. Omitting it or supplying `None` selects defaults.

```python
from speceq import Parser, filter_results

parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
titles = ["pump 1 MPa", "pump 0.8 MPa", "pump"]
results = parser.compare_many("pump 8 bar", titles)
assert [r.status for r in results] == ["conflict", "match", "unknown"]
assert filter_results("pump 8 bar", titles, parser=parser, return_indices=True) == [1, 2]
```

- `ignore`, `tolerance` and `required` configure comparison rules. Both forms
  of `compare_many` accept `diagnostics` for [rule profiling](comparison.md).
- `parse_many` and `compare_many` stream in input order. Search returns lists.
  Both search functions accept `return_indices=True` for zero-based positions.
- Read `status` for the three possible outcomes. Use `is_match`, `is_unknown`
  or `has_conflict` for a single condition. A failed match can mean missing
  evidence. `Result.conflicts` retains full checks and `ProductResult.differences`
  lists their attribute names.
- `Product.get(name)` is the general accessor. The `storage`, `ram`, `vram`
  and `color` properties are shortcuts. Use `specs` for ambiguous values.

## Features and scores

Available in the 1.1 development version. Both `Result` and `ProductResult`
expose numeric evidence. The no-argument form uses existing checks. The existing verdict
and `to_dict()` output stay unchanged.

```python
from speceq import compare, compare_many

result = compare("SSD 1 TB black", "SSD 1000 GB")
assert result.is_unknown
assert result.score == result.coverage == 0.5
row = result.features()
assert row["field.storage.match"] == 1
assert row["field.color.missing"] == 1
assert "field.ram.missing" not in row

rows = [r.features() for r in compare_many("SSD 1 TB", ["SSD 500 GB", "SSD"])]
assert rows[0]["field.storage.gap"] == 0.5
```

- `score` is the matched fraction of all checks. `coverage` is the fraction
  that returned either match or conflict. Both are zero for no checks.
  A conflict can coexist with a high score. Use `status` for the decision.
- Each fresh numeric dictionary has `check_count`, `matched_count`,
  `conflict_count`, `unknown_count`, `missing_count`, `score`, `coverage`,
  `numeric_count`, `mean_gap` and `max_gap`. Missing counts only unknown
  checks lacking evidence on one or both sides. Counts include contextual
  and derived checks and reflect the settings used for comparison.
- Sparse keys use `field.<name>.<status>` with value 1 and optionally
  `field.<name>.missing`. An unchecked field contributes no keys.
  Custom attributes follow the same convention.
- `field.<name>.numeric` marks a single numeric equality reading on each
  side in the same nonempty canonical unit. Its `gap` is the absolute
  difference divided by the greater absolute magnitude, zero for two zeros.
  Gaps can reach 2 for opposite signs and remain visible within tolerance.
  Mean and maximum are zero when no eligible pairs exist.

For ML, fit the column vocabulary on training rows only. Use zero for
absent indicators and preserve the numeric flag to distinguish an exact
value from an unavailable gap. A raw score is a fraction of checks,
not a calibrated likelihood of relevance. See the [experiment](../benchmarks/ml/README.md).

### Title and identifier similarity

Pass the original pair to add 17 numeric features. The left input is the
query for directional metrics. A result does not store or validate the
original titles. Use the same pair and order that produced the result.

```python
from speceq import compare, compare_many, parse, parse_many

query = "Samsung Galaxy S23 128 GB SKU SM-S911B"
title = "Samsung Galaxy S24 128 GB SKU SM-S921B"
row = compare(query, title).features(query, title)
assert row["brand.exact"] == 1
assert row["model.exact"] == 0
assert row["sku.available"] == 1
assert 0 < row["sku.similarity"] < 1

titles = [query, title]
left = parse(query)
rows = [
    result.features(left, right)
    for result, right in zip(compare_many(query, titles), parse_many(titles), strict=True)
]
```

Strings use the default parser. Pass existing `Product` objects to avoid
parsing again or preserve custom aliases. Use `parser.parse()` on each side
for custom parsers. Text features include all normalized tokens even when
a comparison policy ignores a field.

| Keys | Meaning |
| --- | --- |
| `brand.*`, `model.*`, `sku.*` | `available` means both values exist. `exact` compares case-folded values. `similarity` is Jaccard overlap of character bigram sets. All three are zero if either value is missing. |
| `text.trigrams` | Jaccard overlap of normalized, case-folded character trigrams. |
| `text.length_ratio` | Right text length divided by left length, with a minimum denominator of one. |
| `words.*`, `numbers.*` | For distinct word or numeric tokens, `jaccard` measures intersection over union, `coverage` measures the fraction of left tokens present on the right, and `count_gap` is the absolute difference in set sizes. Empty intersections score zero. |

Number tokens include model digits and do not account for units. For
example, `1 TB` and `1000 GB` have different tokens but a zero storage gap.
SKU spelling can vary by seller. Similarity never changes a verdict.

For [product pairs](catalog.md#structured-cards), `pair.features(left, right)`
uses the shorter length divided by the longer and token intersection divided
by the larger set for coverage. Query comparisons keep the directional
definitions above. Product pairs also report `codes.available`, `codes.jaccard`,
`codes.longest_shared` and `codes.longest_unshared` for alphanumeric tokens
in titles and descriptions. These may include units or model codes.
With mappings, `gtin.*` and `mpn.*` report availability and exact agreement.
When either description is present, `description.available` and
`description.jaccard` measure joint availability and word overlap.
Mapping similarity uses the default parser for title metadata.

Listing pairs also expose seven `detail.*` features from normalized titles.

- `word_containment` and `number_containment` divide shared tokens by the
  smaller distinct set size. Empty sets score zero.
- `longest_shared` and `longest_unshared` report the maximum numeric token
  length in the intersection and symmetric difference respectively.
- `context_shared` and `context_jaccard` compare distinct word–number pairs
  such as `RX-7600` and `RX 7600`. `context_conflicts` counts words with
  unmatched numbers on both sides. These signals do not change rule verdicts.

Product-pair features also report `category.available` (both known),
`category.exact` (both known and equal) and `category.one_missing`.
Sparse `category.has.<group>` flags mark built-in groups present on either
side. Custom categories participate in equality without adding arbitrary
column names. Explicit or parsed categories take priority. For a missing
category, a single unambiguous title hint such as `mouse` or `мышь` can
supply a group for these features alone. Omitted flags are zero.

## Optional modules

- [DataFrames](usage.md#pandas-and-polars) — `speceq.integrations.compare_dataframe`
  checks query and title columns. `compare_product_dataframe` compares two listings.
  Each returns a new eager frame of the input backend.
- [Cache](development.md#caching) — prefer `speceq.cache.parse_cache_stats()`
  for a snapshot of all reported caches. `query_parse_cache_info()` and
  `title_parse_cache_info()` expose individual cache counters as named tuples.
  Use `parse_cache_config()` for limits and `clear_parse_cache()` to reset caches.
- [Command line](usage.md#command-line) — `speceq parse`, `normalize`, `compare`,
  `products` and `batch` expose a subset of the Python API.

## Input errors

| Input | Behavior |
| --- | --- |
| Wrong argument type, such as a list in place of a title, a string in place of a batch, or a non-boolean flag | `TypeError` with the argument name |
| Invalid option value, unsupported field, overlapping rules or invalid unit factor | `ValueError` |
| Empty or whitespace-only text | Accepted by parsing and comparison. Missing evidence can produce `unknown` |
| Dataset operations | Require nonblank strings. Blank text, malformed audit rows, invalid binary labels, invalid limits, seeds and replacement sequences raise `ValueError`. A non-string query or title raises `TypeError` |
| DataFrame input | Missing column names raise `KeyError`. Ambiguous or colliding columns raise `ValueError`. Blank, null or non-string cells yield `unknown` with reason `missing_input` |
| CLI batch | Duplicate headers, missing required columns and malformed CSV produce a diagnostic on stderr and exit code 2 |

Record indices in Python start at zero. In the CLI, line numbers refer to the CSV file.
Use the exception class to handle errors. The wording can change.

```python
from speceq import compare_many

results = compare_many("1 kg", ["1000 g", None])
assert next(results).is_match
try:
    next(results)
except TypeError as error:
    print(error)  # title at index 1 must be a string, got NoneType
```

- `parse_many` checks the collection at call time. Both versions of
  `compare_many` check options, query and collection on first iteration.
  Invalid titles fail at their own position, even inside a native block.
  Exceptions from the source iterator propagate to the caller.
- `audit` reads and validates bounded blocks before yielding issues from each
  block. Only consumed rows contribute to the summary.
- Search functions return complete lists. Check query and option types before
  supplying a large catalog. Negative mining can return early without reading
  candidates when the query lacks sufficient product context.

## Compatibility with 0.12.0

All 23 top-level names remain available. Pass actual booleans to
`return_indices` and `check_duplicates`. Invalid inputs that previously exposed
internal errors may now raise a different exception. Handle errors around
iteration when using `Parser.compare_many`.
The 0.13 development changes add optional diagnostics to the configured batch
method and allow explicit `None` for the DataFrame parser. Existing keyword
names and positional argument order remain supported.

Import result classes from `speceq`. Internal module paths may change. The old
paths for `Check`, `Result` and `ProductResult` still resolve. New pickles
reference their public names, which are also available in 0.12.0. Prefer
`to_dict()` on results and products for JSON exchange. Use documented fields
and status codes for decisions. Explanatory wording, cache counters and
the set of recognized attributes can evolve as rules improve.
