# Search and evaluation

[SpecEq](../README.md) · [All guides](README.md) · [Search results](#search-results) · [Comparison quality](#comparison-quality)

## Search results

Pass titles in the order returned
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
  [comparison](comparison.md#comparison-settings). Iterators are materialized.

A match only confirms the checked specifications. Use `compare_many()` for
evidence. With the Rust extension, supported comparisons return a single
status byte per title without constructing Python `Check` or `Result` objects.
Unsupported cases use the regular comparison path automatically.

### Search quality

The [multilingual benchmark](../benchmarks/relevance/README.md)
contains 60 synthetic queries with eight ranked candidates each. On these
pools, standalone `rerank()` raised mean Recall@3 from **46.0% to 64.7%**
in SpecEq 0.11.0. Tire season and paint finish checks removed two more
irrelevant listings than in 0.10 without increasing relevant losses.

| Filter | Relevant items lost | Irrelevant items removed |
| --- | ---: | ---: |
| `safe` | 6 / 185 (3.2%) | 199 / 295 (67.5%) |
| `strict` | 51 / 185 (27.6%) | 213 / 295 (72.2%) |

Strict mode discards incomplete matches. If retaining relevant items matters
most, consider reranking first. These synthetic judgments have no independent
review. Check your own catalog before adopting either mode.
Run `python benchmarks/relevance/evaluate.py` from the repository root for
per-language results.

## Comparison quality

The [synthetic benchmark](../benchmarks/quality/README.md) contains 5,000 pairs
in five languages across ten categories. All 4,000 development decisions now
agree with the synthetic labels, including 1,600 conflicts and 800 unknowns.
These examples guided rule changes and serve as regression tests.
The remaining 1,000 pairs cover separate product families reserved for final evaluation.
These template-based labels still need independent review.
See [coverage gaps](../benchmarks/quality/README.md#domain-probes) for examples
where matching one attribute can hide a difference in another.

Run `python benchmarks/quality/evaluate.py` with SpecEq installed to see
per-category and per-language scores. [Baseline and confusion matrix](../benchmarks/quality/baseline.md).

For example, `Smartphone 32 GB` conflicts with `Smartfon 128 GB`.
Without device context, `32 GB` versus `128 GB` remains unknown because
the smaller capacity could describe RAM. See the [storage heuristic](../benchmarks/quality/README.md#portable-storage).
