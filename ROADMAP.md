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
| 1.0 · Stable release | Released | [Quality report](benchmarks/quality/1.0.md), browser playground, versioned guides and verified installations. |
| 1.1 · Features, scoring and ML matching | Released | Export numeric evidence and ship an optional offline CatBoost matcher for duplicate listings. |

## 1.2 · Catalog quality

- [x] [Validate](docs/quality.md) required fields, ambiguous values, GTINs and conflicts between a title, description and structured attributes.
- [x] Fill missing fields conservatively with `enrich()`. Preserve the input and existing values.
- [x] Stream `profile()` by category, count usable and supplied values, and compare measurements against observed ranges.
- [x] Compare Python and Rust results and throughput on [multilingual titles](benchmarks/catalog_quality.py).
- [x] [Evaluate false alarms](benchmarks/quality/1.2.md) on synthetic cards with blind LLM labels, incomplete descriptions and seller-specific codes.
- [x] [Infer required fields and robust ranges](docs/quality.md#automatic-checks) and test on skewed synthetic measurements.
- [x] [Measure peak memory and throughput](benchmarks/quality/1.2.md#streaming-catalogs) on 100,000 to one million structured listings.

## 1.1 · Features, scoring and ML matching

- [x] Package CPU inference, two-stage model weights and optional expanded retrieval behind [speceq.ml.match_catalog](docs/ml.md).
- [x] Evaluate hard positives, adaptive thresholds, linkage and [frozen retrieval policies](benchmarks/ml/sparse.md#frozen-threshold-evaluation).
- [x] Test native wheel dependencies in CI and document [model provenance and distribution limits](docs/ml.md#installation).

- [x] Add [score, coverage and per-field features](docs/api.md#features-and-scores) to existing results, including custom fields and normalized numeric gaps.
- [x] [Compare CatBoost inputs](benchmarks/ml/README.md) on known and unseen categories. Measure coverage, false decisions and Recall@3.
- [x] Add optional [title, number and identifier similarities](docs/api.md#title-and-identifier-similarity) to the same feature export.
- [x] Compare brand, model and SKU signals on [synthetic listing pairs](benchmarks/ml/README.md#listing-identity-probe) split by family.
- [x] [Expand brand, model and labeled code recognition](docs/catalog.md#skus-and-local-dictionaries) and [audit US and Spanish titles](benchmarks/ml/esci/README.md#catalog-identity-audit).
- [x] [Build a prefix brand dictionary](benchmarks/ml/esci/README.md#prefix-brand-dictionary) from training metadata and benchmark batch parsing.
- [x] Compare structured cards and evaluate CatBoost on [unseen WDC products](benchmarks/ml/wdc.md).
- [x] [Evaluate hard negatives and category features](benchmarks/ml/wdc.md#hard-negative-mining) at matched recall.
- [x] [Compare candidate competition, mutual ranking and local IDF](benchmarks/ml/wdc.md#catalog-context) on WDC and Abt-Buy.
- [x] [Test graph features and group consistency](benchmarks/ml/wdc.md#product-graphs-and-duplicate-groups) with entity-disjoint folds.
- [x] [Measure false merges and throughput](benchmarks/ml/sparse.md) with 80–99% singleton products.
- [x] [Evaluate sparse retraining, hard negatives and no-match calibration](benchmarks/ml/sparse.md#sparse-retraining-and-no-match).
- [ ] Validate a singleton error budget across catalog sizes and candidate pool shifts.
- [ ] Validate listing similarity on independently labeled pairs with seller-specific SKU conventions.
- [ ] Check gaps for ranges, multiple values and units using real comparison cases.
- [x] [Evaluate thresholds and full-pool ranking on 40,000 multilingual pairs](benchmarks/ml/multilingual/README.md) with missing evidence and unseen families. No fallback threshold passed validation.
- [x] [Compare lightweight cross-language features, word and title embeddings](benchmarks/ml/multilingual/README.md#multilingual-features-and-cpu-cost) with CatBoost.
- [x] [Evaluate real search queries, cross-market title changes and cache reuse](benchmarks/ml/esci/README.md) on 45,000 ESCI pairs.
- [ ] Validate cross-language ranking with independently judged translated pools.
- [x] Benchmark feature extraction and optional CPU inference on large batches. Keep inference out of the default rule path.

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

The 1.0 holdout has been scored. Use development families, domain probes and
search pools for iteration. Reserve a fresh set for future independent tests.

## Longer-term directions

| Target | Question to validate |
| --- | --- |
| 1.3 · ML search ranking | Validate calibration, abstention and latency for ranking incomplete query results across languages. |
| 1.4 · Compatibility and domain extensions | Can independently installed rule packs handle device compatibility, tires, footwear and multilingual unit aliases? |
| 1.5 · Cross-catalog matching | Match two supplier catalogs, explain candidate choices and allow unmatched items. |
| 1.6 · Catalog index | Reuse a saved index and update it incrementally. Measure memory at a million listings. |
| 1.7 · Custom ML | Train and evaluate lightweight models on user labels with separate product families for validation. |
| 1.8 · Product families | Group related variants while keeping distinct SKUs separate. |
| 2.0 · Hybrid product matching | Can rules and learned similarity improve product identity and relationships across catalogs while preserving explicit conflicts? |

## Validation before 1.0

- [x] Test Python and JSON evidence, ambiguous titles and exact boundaries.
- [x] Verify card order reversal and optional DataFrame backends.
- [x] Document public API compatibility and check the same examples in both engines.
- [x] [Review diagonal, color and condition conflicts in blind LLM sessions](benchmarks/quality/attributes.md).
- [x] [Check generalization on 150 fresh pairs](benchmarks/quality/attributes.md#fresh-generalization-check) with two blind LLM votes per pair. Document the lack of human validation.
- [x] Validate isolated installations with and without optional integrations.
- [x] Freeze rules and record the [one-time assessment](benchmarks/quality/1.0.md) and [performance](benchmarks/performance.md).
- [x] Build and test the [browser playground and versioned documentation](playground/README.md) locally.
- [x] Deploy the [versioned site](https://pvtulup.github.io/SpecEq/v1.0.0/) to GitHub Pages.
- [x] Verify installation from PyPI across supported platforms for the stable release.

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
