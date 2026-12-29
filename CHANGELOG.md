# Changelog

## Unreleased

## 1.2.0

SpecEq 1.2 checks catalog cards for missing fields and conflicts, fills
unambiguous gaps and profiles categories in a single pass. All three
operations run offline without training a model.

- Skip common accessory, compatibility and alternative clauses in catalog
  quality checks. Recognize additional French and Ukrainian terms for black.

- Infer required fields from category coverage and detect numeric outliers
  with bounded quartile samples in Python and Rust. Explicit requirements
  take precedence and older min/max profiles remain usable.

- Add `validate()`, `enrich()` and `profile()` for catalog quality, with a
  compact Rust extraction path and a Python fallback.
- Accept canonical diagonal and pack total values in structured cards.

## 1.1.0

SpecEq 1.1 compares structured product cards, exports numeric comparison
features and suggests duplicate listings with a CPU CatBoost matcher.
The model runs offline and supports expanded candidate retrieval.

- Add optional CPU duplicate detection through `speceq.ml.match_catalog()`
  with packaged CatBoost models, adaptive thresholds, Average Linkage and
  optional expanded candidate retrieval. Native wheels install
  pandas and Polars automatically, plus ML dependencies on macOS, glibc
  Linux and Windows x64. Alpine and Windows ARM64 omit ML dependencies.

- Add category agreement and bounded category flags to optional listing
  features. Evaluate hard-negative weighting offline with CatBoost.

- Compare structured product cards and parsed titles with `compare_products()`.
  Add symmetric pair features and an offline WDC Products benchmark.
- Fix unit boundaries in dimension normalization so a model suffix such as
  the X in `2600X 3.6GHz` stays consistent across Python processes.

- Expand catalog brand recognition with a local prefix dictionary. Parse
  more model families and labeled part numbers, and skip common interface
  and voltage specifications when inferring SKUs.
- Speed up native batch parsing of multilingual titles. Fall back to
  Python when the installed extension has an incompatible binding version.

- Add on-demand numeric `features()`, `score` and `coverage` to comparison
  results. Existing decisions, JSON and search ordering are unchanged.
- Pass two titles or parsed products to `features()` for brand, model, SKU,
  word, character and number comparisons.
- Compare optional CatBoost models on synthetic search pools with known
  and unseen categories. No additional runtime dependencies.

## 1.0.0

SpecEq 1.0 keeps the public Python API from 0.13 and improves how the
parser distinguishes a product from its components. Try your own titles
in the browser playground and inspect the evidence behind each decision.

- Reuse query checks across titles in Rust for faster batch comparison,
  filtering and stable reranking.

- Keep bundled monitor and case sizes separate from the main screen.
  Recognize TV diagonals in centimeters, compact inch labels, Polish
  screen units and natural furniture finishes.

- Compare [condition and wear](docs/comparison.md#condition-and-wear) across
  five languages. Keep compatible evidence such as prior use and working
  order together and identify conflicting seller descriptions.

- Expand the shared color vocabulary to 15 base colors and 13 shades.
  Handle shade exclusions, linked accessories and component modifiers
  in English, Russian, German, Spanish and Polish.

- Keep accessory colors and conditions out of the main product's attributes
  in phrases such as "blue shoes with red laces" and "camera with a new battery".

- Recognize more multilingual condition phrases, color shades and screen sizes.
  Broad color queries accept specific shades. Screen comparisons distinguish
  labeled diagonals in centimeters from unrelated wattages.

- Reduce native batch overhead for lists and tuples and skip dimension
  searches for model names without a left operand. Report performance and
  [fresh multilingual results](benchmarks/quality/attributes.md#fresh-generalization-check).

## 0.13.0

SpecEq now reports invalid batch inputs with their row positions. The release
keeps all 23 public names and adds automatic checks that Python and Rust
produce identical comparison evidence and search order.

- Measure cold and repeat scans against 0.12.0 on up to 100,000 distinct
  listings and track memory over a million streamed titles. Fuse validation
  and cache lookup for iterators. Duplicate-heavy generators still pay a
  small per-row cost for indexed validation.

- Check Python and Rust in separate processes on 10,027 pairs. Verify
  ordered evidence, JSON output, batch results and stable search ordering
  in the Linux x86-64 wheel job.

- Report invalid text arguments and zero-based batch positions before hashing
  or native dispatch. Require boolean flags and reject duplicate CSV headers.
  Configured and default `compare_many` now validate options on first iteration.
  DataFrame adapters retain missing rows as unknown.

- Support `diagnostics` on `Parser.compare_many()` and explicit `parser=None`
  in both DataFrame adapters. Honor parser instances even when they evaluate
  to false. Resolve runtime type hints for product comparisons and cache info.
- Group result types internally. Import them from `speceq` as before. Older
  import paths remain available for reading existing serialized objects.

## 0.12.0

SpecEq now detects product and accessory mismatches, handles more multilingual
search constraints and speeds up searches over large catalogs with unique titles.

- Add a blind LLM audit of 1,730 search judgments. Correct Spanish, Polish
  and Russian wording in 84 benchmark rows while preserving labels and ranks.

- Speed up cold scans of large catalogs. Native search processes uncached
  blocks on workers and skips unused model checks for one-off comparisons.
  Batch parsing now cleans supported titles in Rust.

- Prepare supported batch and search queries in Rust. Reuse the same
  parsers as candidate titles, with Python fallback for unsupported inputs.
  Add cold and repeat measurements to the relevance benchmark.

- Compare IP camera megapixels, decimal focal lengths, zoom ranges and
  aperture. Distinguish flour grains, pet food flavors and PSU form factors.
  The new built-in names are `megapixels`, `flour_grain`, `pet_food_flavor`
  and `psu_form_factor`.

- Support Spanish and Polish upper limits, pack count bounds and ranges,
  and contextual measurements for cookware, lens filters, fans and hoses.
- Extend material labels and compare 3D printing filaments. Recognize
  port counts, link speeds and managed or unmanaged network devices.
- Cache immutable built-in query evidence within the configured query
  cache limits. Custom unit tables bypass this cache.

- Recognize localized litre units, regular coffee in context and the new
  built-in `light_tone` attribute for warm, neutral and cool white lighting.
- Add 500 synthetic search queries and 5,000 listings in five languages.
  Report Precision@3, Recall@3/5, MRR and NDCG@5 in CI.

- Interpret German lower bounds, German and Polish RAM labels, equivalent
  power and volume units, and Russian paper multipacks more accurately.
- Compare `card_format`, `drive_location`, `carbonation` and `coffee_form`.
  These field names are reserved for built-in rules. Expand multilingual
  color and decaf labels.
- Flag explicit incompatible products and accessories as `product_type` conflicts
  in both Python and Rust. Missing type labels alone keep the previous verdict.
- Report lost relevant titles and irrelevant top-three listings with
  `python benchmarks/relevance/evaluate.py --errors`.

## 0.11.0

SpecEq now explains differences in memory, CPU sockets, SSD sizes, tires,
finishes and clothing sizes. It also compares lenses, lighting, appliances
and fasteners, with batch support in Rust.

- Compare DDR, LPDDR and GDDR labels, memory data rates, module formats,
  buffering, ECC, CPU sockets, motherboard and drive formats, and M.2 sizes.
  Explicit DDR conflicts now use `memory_type`. Keep the contextual `ddr`
  rule for compact slot counts. Bind capacities next to DDR and DIMM to RAM.

- Compare tire seasons, surface finishes, protective coatings and W/L jeans.
  Standard tire labels such as 91V now report `tire_load_index` and
  `tire_speed_rating` separately in place of the generic `tire_index` conflict.
- Compare EU, US and UK labels for selected adult Nike and adidas footwear
  in both engines, including fractional EU sizes. Rust handles batch shoe comparisons.

- Compare lens aperture and focal length, lamp bases, color temperature,
  luminous flux, appliance energy classes and metric fasteners in Python and Rust.
  The [field names](https://github.com/pvtulup/SpecEq/blob/v0.11.0/docs/comparison.md#specialized-product-fields) and lumen
  aliases are now reserved for built-in rules.

## 0.10.0

SpecEq now catches differences such as NVMe vs SATA, IPS vs OLED and Wi-Fi 6 vs 6E.
A new benchmark covers 5,000 product pairs in five languages.

- Treat unlabelled 32 GB as storage in matching portable device families when comparing against at least 64 GB without RAM or computer hints.
- Add a five-language synthetic benchmark and check the 4,000 development decisions in CI.
- Compare drive interfaces, panel labels, apparel letter sizes, connectors and advertised standard versions in Python and Rust. The new field names are reserved for built-in comparisons.
- Bind RAM and drive labels to a single capacity, preserving model conflicts and avoiding false SKU matches.
- Exclude refresh rates from screen diagonal guesses and compare explicit monitor pixel resolutions.
- Distinguish like-new from new in German, Spanish and Polish. Expand Spanish and Polish leather terms.
- Recognize German, Spanish and Polish piece counts on their own and after pack multipliers.
  These built-in count units are now reserved in custom parser configurations.

## 0.9.0

- Normalize dimensions, multipacks, numeric slashes and the Russian abbreviation for black in Rust.
- Combine normalization and built-in product parsing in one native call per title or block.
- Allocate detailed comparison data on demand and compact cached readings and phone signatures.

- Expand Rust title processing to accented Latin letters, including Polish and German text.
- Preserve the native cache prefix on oversized scans and reduce concurrent regex memory in pools above eight workers.

## 0.8.0

- Publish 60 synthetic ranked search pools in five languages and a reproducible evaluation of filtering losses and Recall@3.
- Accelerate built-in `parse()` and `parse_many()` with Rust. Parse catalog batches in parallel and compile shared rule patterns on first use.
- Speed up cold comparisons with attribute and model prefilters. Defer rule-specific parsing until explicit checks pass or need more evidence.
- Filter search results with `filter_results()` and group them stably with `rerank()`. Both can return original indices.
- Skip detailed result construction for supported search comparisons in Rust.

## 0.7.0

- Detect contradictory labels across batches with `check_duplicates=True`. Collect an `AuditSummary` during the same pass.
- Exclude known positives from both negative samplers and set a minimum similarity for mining.
- Generate reproducible synthetic negatives with `generate_negatives()`. Verify the single changed field against the original title and comparison settings.
- Flag suspect query relevance labels with `audit()` and retrieve ranked hard negatives from catalog titles with `mine_negatives()`.

## 0.6.1

- Bundle Rust acceleration in platform wheels for standard CPython on Windows, macOS, Linux and Alpine, including ARM64 builds for Windows and Linux. Keep the portable Python wheel and existing API.
- Process supported batches in parallel and cache long titles separately. Reuse category checks across queries.

## 0.6.0

- Report applied settings in Python and JSON, and accept a configured parser in both DataFrame adapters.
- Match custom unit symbols exactly and distinguish milliwatts from megawatts.
- Reuse parsed titles across symmetric comparisons and skip unnecessary scans for model families. Add a local throughput benchmark.

- Define local numeric attributes and unit conversion factors with `Parser(attributes=...)`. Use them in title parsing, query comparisons, batches and product comparisons.
- Add optional `ignore`, `tolerance` and `required` settings to query, batch, product and DataFrame comparisons and the CLI.
- Validate field names and absolute deviations before evaluating a batch. Keep the existing defaults.

## 0.5.0

- Identify simple phone bundles, distinguish open-box and like-new offers, compare Grade A/B/C labels and defer ambiguous target models.

- Explain product decisions in `relation_reason` in Python, CLI and product DataFrames. Compare labeled GTIN, MPN and SKU values in priority order.

- Extend `compare_products()` and the products CLI with eight symmetric relationships and confirmed differences.
- Add `relation` and `differences` columns to product comparisons in pandas and Polars. Use `prefix=` if these names already exist.

### Parsing and normalization (0.4 milestone, first shipped in 0.5.0)

- Extract a candidate SKU from the original title and expose it in JSON.
- Support local brand and category dictionaries with `Parser` and stream titles through `parse_many()`.

- Add offline title normalization and structured product parsing in Python and the CLI.
- Separate device and accessory identities and distinguish RAM, storage and graphics memory.
- Expand the roadmap through the public benchmark and optional machine learning experiments.

## 0.3.0 (alpha)

- Rename the distribution, CLI and Python namespace to `speceq`. Use the `SPECEQ_` prefix for cache settings.

- Add symmetric product title comparisons in Python and the products CLI command.
- Add optional pandas and Polars integrations for query and product pairs.
- Move the milestone roadmap into the README. Catalog comparisons precede custom rules.

## 0.2.0 (baseline)

- Compare numeric ranges, boundaries and pairs of alternatives. Explicit query
  alternatives can now match a single title value.
- Include the comparison operator in extracted specifications and JSON.
- Recognize selected accessory models, exclusions, colors, materials, condition
  labels and shoe sizes. Add German, Spanish and Polish vocabulary.
- Document coverage, sizing sources and release criteria in [the roadmap](ROADMAP.md).

## 0.1.0 (baseline)

- Integrate 39 ordered catalog rules into single and batch comparisons.
- Expose `is_match`, `has_conflict` and `is_unknown` in Python and JSON in place of numeric flags and `compatible`.
- Compare explicit product attributes using English and Russian aliases.
- Explain matches, conflicts and missing evidence for each requested field.
- Stream comparisons through a Python iterator or a UTF-8 CSV command.
