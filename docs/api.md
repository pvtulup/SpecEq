# Public Python API

[All guides](README.md) · [Examples](../README.md#quick-start)

Import the names below from `speceq`. The top level exposes 12 operations,
10 classes and the `Relation` type alias. Choose by the question you need to answer.

| Question | Entry point | Output |
| --- | --- | --- |
| How can I standardize this text? | `normalize(text)` | A string |
| Which specifications occur in the input? | `extract(text)` | A tuple of `Spec` objects with original source fragments |
| What product does this title describe? | `parse(text)`, `parse_many(titles)` | A `Product` or an iterator of products. Source fragments refer to normalized text |
| Does this title meet my requirements? | `compare(query, title)`, `compare_many(query, titles)` | A `Result` or an iterator of results with `Check` evidence |
| How are two listings related? | `compare_products(left, right)` | A symmetric `ProductResult` with a `Relation` and an explanation |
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
