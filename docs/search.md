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
pools, standalone `rerank()` raised mean Recall@3 from **46.0% to 97.9%**
in SpecEq 1.0.0. Both datasets were used to refine the rules.

| Filter | Relevant items lost | Irrelevant items removed |
| --- | ---: | ---: |
| `safe` | 0 / 185 (0%) | 289 / 295 (98.0%) |
| `strict` | 46 / 185 (24.9%) | 295 / 295 (100%) |

On the [v2 pools](../benchmarks/relevance/v2/README.md), the first evaluation
gave 57.4% Recall@3 and 82.3% Recall@5. After refining the rules on these
examples, reranking raised Recall@3 from 31.2% to 73.0% and Recall@5 from
50.1% to 95.8%. Safe filtering retained all 1,750 relevant titles. Run
`python benchmarks/relevance/evaluate.py --dataset v2` to reproduce.

An explicit product type conflict can outweigh matching specifications.
For example, a 65 W cable conflicts with a 65 W charger query. An adapter
for microSD conflicts with a microSD card query, and vice versa. A missing
type label alone has no effect. The rule skips recognized bundle wording
such as “monitor with stand”. These checks cover selected pairs of types
and do not classify every product.

Strict mode discards incomplete matches. If retaining relevant items matters
most, consider reranking first. A [blind LLM audit](../benchmarks/relevance/README.md#blind-llm-audit)
covered a sample. Human review remains pending. Check your own catalog before adopting either mode.
Run `python benchmarks/relevance/evaluate.py` from the repository root for
per-language results.

## Comparison quality

The [synthetic benchmark](../benchmarks/quality/README.md) contains 5,000 pairs
in five languages across ten categories. All 4,000 development decisions now
agree with the synthetic labels, including 1,600 conflicts and 800 unknowns.
These examples guided rule changes and serve as regression tests.
The [one-time evaluation](../benchmarks/quality/1.0.md) on 1,000 pairs
from separate product families yielded 99.3% accuracy and 99.13% macro F1.
It shares templates and unit conventions with the development set.
These template-based labels still need independent review.
See [coverage gaps](../benchmarks/quality/README.md#domain-probes) for examples
where matching one attribute can hide a difference in another.

Run `python benchmarks/quality/evaluate.py` with SpecEq installed to see
per-category and per-language scores. [Baseline and confusion matrix](../benchmarks/quality/baseline.md).

For example, `Smartphone 32 GB` conflicts with `Smartfon 128 GB`.
Without device context, `32 GB` versus `128 GB` remains unknown because
the smaller capacity could describe RAM. See the [storage heuristic](../benchmarks/quality/README.md#portable-storage).
