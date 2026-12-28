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
| 0.11 · Domain coverage | Implemented | [Electronics, lenses, lighting, appliances, fasteners, tires, finishes and sizes](docs/comparison.md#specialized-product-fields). Check explicit values, missing data and ambiguous model codes in both engines. |
| 0.12 · Search quality | Implemented | Review false conflicts and ambiguous requirements in five languages. Track relevant items lost, irrelevant items removed and Recall@3 on fresh examples. |
| 0.13 · API stability | Implemented | Audit public types, exceptions and compatibility. Check Python and Rust parity and benchmark cold and warm runs, memory use and large batches. |
| 1.0 · Stable release | Release candidate | Document blind LLM label review and its limitations, evaluate held-out families and publish quality and throughput results. Ship a demo, versioned docs and a verified PyPI package. |

## 0.13 · API stability

- [x] [Audit the public Python API](docs/api.md), align parser signatures and verify runtime type hints.
- [x] [Standardize input errors](docs/api.md#input-errors) and test when streaming calls report them.
- [x] [Compare Python and Rust](docs/development.md#python-and-rust-parity) on shared examples, including evidence, ordering and JSON output.
- [x] [Measure cold and repeat scans, peak memory and large batches](benchmarks/performance.md#0130-vs-0120) against 0.12.0.

## 0.12 · Search quality

- [x] [Audit the six false conflicts](benchmarks/relevance/README.md#012-development) in the original five-language search pools.
- [x] Compare explicit card formats, drive placement, carbonation and coffee forms. Preserve stable ordering within each status.
- [x] Distinguish a requested product from accessories and alternatives with the same specifications.
- [x] Compare regular coffee, lighting tones and localized litre units.
- [x] Report Precision@3, Recall@3/5, MRR, NDCG@5 and timings on [500 new search pools](benchmarks/relevance/v2/README.md).
- [x] Resolve all 54 safe losses on v2 and expand size, material and networking coverage.
- [x] Compare IP camera optics, flour grains, pet food flavors and power supply form factors. Review ranking changes on v2.
- [x] [Measure cold and repeat searches](benchmarks/relevance/v2/README.md#native-query-preparation--012-development) and verify native query preparation against the previous results.
- [x] [Audit 1,730 synthetic judgments in blind LLM sessions](benchmarks/relevance/README.md#blind-llm-audit) and measure sensitivity to wording.

## 0.11 · Domain coverage

- [x] Compare fixed and zoom focal lengths and advertised f-numbers.
- [x] Extract lamp bases, color temperatures and luminous flux.
- [x] Compare explicit appliance energy classes alongside volume and mass.
- [x] Separate metric thread designation, pitch and fastener length.
- [x] Compare tire seasons, load indices and speed ratings separately.
- [x] Distinguish surface finishes and protective coatings.
- [x] Support W/L jeans labels and adult shoe conversions for Nike and adidas.
- [x] Compare memory, CPU sockets, board and drive formats and M.2 sizes.

Keep the 1,000 reserved pairs untouched while tuning rules. Use the development
split, separate domain probes and search pools to measure each change.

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
- [x] Document public API compatibility and check the same examples in both engines.
- [x] [Review diagonal, color and condition conflicts in blind LLM sessions](benchmarks/quality/attributes.md).
- [x] [Check generalization on 150 fresh pairs](benchmarks/quality/attributes.md#fresh-generalization-check) with two blind LLM votes per pair. Document the lack of human validation.
- [x] Validate isolated installations with and without optional integrations.
- [x] Freeze rules and record the [one-time assessment](benchmarks/quality/1.0.md) and [performance](benchmarks/performance.md).
- [x] Build and test the [browser playground and versioned documentation](playground/README.md) locally.
- [ ] Deploy the versioned site to GitHub Pages.
- [ ] Verify installation from PyPI across supported platforms for the stable release.

## 0.2 · Understand shopping requirements

| Area | Implemented and tested | Next acceptance case |
| --- | --- | --- |
| Ranges | Inclusive intervals with shared or convertible units, including screen diagonals | Distinguish an operating range in a title from a list of variants |
| Limits | Inclusive and exclusive lower and upper bounds, words and symbols | Interpret postfix limits such as 16 GB+ |
| Alternatives | Two numeric choices for one field, including 512 GB or 1 TB | Three or more options and color alternatives |
| Accessories | Cases and screen protectors for selected iPhone, Galaxy S and Pixel models | Recognize multi-device compatibility lists |
| Exclusions | Explicit caffeine and sugar phrases plus negated condition, material or color | Distinguish no added sugar from sugar-free |
| Colors | 15 base colors and 13 shades | Separate finish from color and support compound colors |
| Materials | Cotton, polyester, genuine and synthetic leather | Compare blend percentages |
| Condition | [Sale grade, operation, damage and wear](docs/comparison.md#condition-and-wear), plus Grade A/B/C | Review seller-specific grading systems |
| International sizes | EU/US/UK labels for Nike and adidas adult footwear, plus W/L jeans | Check other manufacturers against their own charts |
| Languages | Selected English, Russian, German, Spanish and Polish terms | Publish coverage by field and language, including missing-value tests |

See [requirement tests](tests/test_requirements.py) for executable examples.
Shoe conversion requires the same brand on both sides, footwear context
and one unambiguous adult size chart. Coverage spans US 7–12 for men and
US 6–11 for women, including half sizes. Sources include the
[Nike men's chart](https://www.nike.com/size-fit/mens-footwear),
[Nike women's chart](https://www.nike.com/size-fit/womens-footwear)
and [adidas adult chart](https://www.adidas.com/us/help/size_charts/men-shoes).
Nike men's UK 6 maps to multiple rows and is excluded from conversion.
Unsupported conversions return unknown when no independent conflict is found.
