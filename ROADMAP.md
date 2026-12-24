# SpecEq roadmap

[Back to SpecEq](README.md#roadmap)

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

## Longer-term directions

| Target | Question to validate |
| --- | --- |
| 1.1 · Domain extensions | Can independently installed rule packs handle specialist categories such as tires and footwear? |
| 1.2 · Catalog quality | Can we flag missing fields, impossible values and disagreements between titles and structured data? |
| 1.3 · Compatibility | Does a specific accessory or replacement part fit the target device under documented rules? |
| 1.4 · Multilingual knowledge base | Can contributors maintain versioned aliases, translations and regional units with per-language tests? |
| 2.0 · Optional machine learning | Can a small CPU classifier resolve unknown categories or relationships on held-out families while preserving explicit conflicts? Measure accuracy, coverage, latency and memory against rules alone. |

## Validation before 1.0

- [x] Test Python and JSON evidence, ambiguous titles and exact boundaries.
- [x] Verify card order reversal and optional DataFrame backends.
- [ ] Review new diagonal, color and condition conflicts on independently labeled data.
- [x] Validate isolated installations with and without optional integrations.

## 0.2 · Understand shopping requirements

| Area | Implemented and tested | Next acceptance case |
| --- | --- | --- |
| Ranges | Inclusive intervals with shared or convertible units, including screen diagonals | Distinguish an operating range in a title from a list of variants |
| Limits | Inclusive and exclusive lower and upper bounds, words and symbols | Interpret postfix limits such as 16 GB+ |
| Alternatives | Two numeric choices for one field, including 512 GB or 1 TB | Three or more options and color alternatives |
| Accessories | Cases and screen protectors for selected iPhone, Galaxy S and Pixel models | Recognize multi-device compatibility lists |
| Exclusions | Explicit caffeine and sugar phrases plus negated condition, material or color | Distinguish no added sugar from sugar-free |
| Colors | Seven color labels including navy | Separate finish from color and support compound colors |
| Materials | Cotton, polyester, genuine and synthetic leather | Compare blend percentages |
| Condition | New, used, refurbished, like new, open box and Grade A/B/C | Review seller-specific grading systems |
| International sizes | Exact EU/US/UK labels and limited Nike adult US–EU shoe conversion | Add a second manufacturer with independently verified examples |
| Languages | Selected English, Russian, German, Spanish and Polish terms | Publish coverage by field and language, including missing-value tests |

See [requirement tests](tests/test_requirements.py) for executable examples.
Shoe conversion requires Nike in both strings, adult footwear context and one
unambiguous gender. The supported US ranges are 7–12 in the
[Nike men's chart](https://www.nike.com/size-fit/mens-footwear) and 6–11 in the
[Nike women's chart](https://www.nike.com/size-fit/womens-footwear), in half sizes.
Other cross-system cases return unknown when no independent conflict is found.
