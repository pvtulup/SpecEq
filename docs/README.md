# SpecEq documentation

[Quick start](../README.md#quick-start) · [Roadmap](../ROADMAP.md) · [Changelog](../CHANGELOG.md)

| Task | Guide |
| --- | --- |
| Validate and enrich cards or profile a catalog | [Catalog quality](quality.md) |
| Find duplicate listings | [CatBoost catalog matching](ml.md) |
| Choose a public entry point | [Python API and compatibility](api.md) |
| Install and run SpecEq | [Installation](usage.md#installation), [command line](usage.md#command-line), [pandas and Polars](usage.md#pandas-and-polars) |
| Check a search query against a title | [Decision rules](comparison.md#decision-rules), [evidence](comparison.md#reading-the-result), [settings](comparison.md#comparison-settings) |
| Check which attributes are recognized | [Supported inputs](comparison.md#supported-inputs), [interfaces and sizes](comparison.md#interfaces-panels-and-letter-sizes), [limitations](comparison.md#scope-and-limitations) |
| Parse a catalog | [Normalization](catalog.md#parse-and-normalize), [SKU detection and dictionaries](catalog.md#skus-and-local-dictionaries), [custom units](catalog.md#custom-numeric-attributes) |
| Compare two listings | [Relationships](catalog.md#product-relationships), [bundles](catalog.md#bundles-and-condition), [identifier priority](catalog.md#identifier-priority) |
| Improve search results | [Filtering and reranking](search.md#search-results), [search quality](search.md#search-quality), [comparison benchmark](search.md#comparison-quality) |
| Prepare training data | [Label audits](datasets.md#review-binary-labels), [contradictions](datasets.md#find-contradictory-labels-and-summarize-a-dataset), [hard negatives](datasets.md#mine-hard-negatives-from-a-catalog), [synthetic examples](datasets.md#generate-synthetic-hard-negatives) |
| Build and tune the library | [Development](development.md#development), [Rust acceleration](development.md#rust-acceleration), [caching](development.md#caching) |
