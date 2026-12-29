# Matching two listings with CatBoost

We used [WDC Products](https://webdatacommons.org/largescaleproductcorpus/wdc-products/)
with 80% corner cases. The large training split has 19,835 pairs (8,471
matches). Validation and test each have 4,500 pairs (500 matches).
All 500 test product clusters are absent from training and validation.
The script checks this split and verifies identical features after swapping
each of the 28,835 pairs in separate worker pools.

## Test results

Percentages, with a separate validation F1 threshold for each ensemble.
AP is average precision. The last column averages five individual model F1
scores, each with its own validation cutoff.

| Inputs | Precision | Recall | F1 | AP | ROC AUC | Mean single F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Title text and numeric overlap | 54.11 | 60.60 | 57.17 | 55.78 | 89.02 | 56.93 |
| SpecEq title features and relation | 57.46 | 62.40 | 59.83 | 66.17 | 92.12 | 60.19 |
| Title features with code overlap | 65.92 | 53.00 | 58.76 | 67.32 | 92.40 | 59.16 |
| SpecEq titles plus structured brand | 58.02 | 62.20 | 60.04 | 66.07 | 92.21 | 60.31 |
| Brand and description overlap added to titles | 55.07 | 65.20 | 59.71 | 66.02 | 92.39 | 59.73 |
| All fields with code overlap | 69.41 | 52.20 | 59.59 | 67.81 | 93.02 | 59.15 |

Adding brand gave a small F1 difference (+0.21 points over SpecEq titles).
At its validation cutoff of 0.6733 this variant found 311 true matches
and 225 false matches. The full model at 0.7337 found 261 true matches
and 115 false matches. It ranked pairs better by AP, but missed 239 of
500 true matches. Neither operating point supports unattended merging.

Rule-only comparisons on cards returned `same` nine times (eight correct)
and `unknown` 4,420 times. An abstention leaves identity unresolved.
These data provide no direct test of structured SKU, MPN, GTIN or attribute
inputs. Only title, brand (excluding URLs) and description enter the
card experiment. The code features measure weak alphanumeric overlap.
We explored them after inspecting initial test results, so the comparison
is exploratory. Confirm gains on another catalog before deployment.

## Reproduce

Use Python 3.13 with SpecEq from this checkout, CatBoost 1.2.10,
scikit-learn 1.8.0 and NumPy. Download [80pair.zip](https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/wdc-products/80pair.zip)
into an empty directory outside the repository. Run from the repository root,
replacing `DATA` with that directory. Regenerate both feature files after
any change to SpecEq.

```sh
python -m benchmarks.ml.wdc DATA titles
python -m benchmarks.ml.wdc DATA cards
python -m benchmarks.ml.wdc DATA score
```

The vectorizer learns columns from training only. Each ensemble averages
CPU CatBoost probabilities over seeds 11, 23, 37, 53 and 71 (160 iterations,
depth 6, learning rate 0.08). The benchmark adds a one-hot relation to
`compare_products(a, b).features(a, b)`. No raw identifiers, cluster IDs,
prices or seller metadata enter the model. The script writes feature files
locally and ships no model or data with SpecEq.

## Multilingual embeddings on CPU

We added cosine similarity between title vectors, then an independent
cosine for descriptions. Both features are symmetric. A missing description
scores zero and the existing availability flag distinguishes missing text.
The encoder is frozen multilingual MiniLM-L12-v2 (384 dimensions, quantized
AVX2 ONNX, 128 tokens per field). We deduplicate nonempty texts within each
split and field, sort by length and encode batches of 64. No embedding
vectors or text IDs are passed directly to CatBoost.

The same training function, five seeds, validation protocol and test pairs
as above give the following percentages.

| Inputs | Precision | Recall | F1 | AP | ROC AUC | Mean single F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Titles and brand | 58.02 | 62.20 | 60.04 | 66.07 | 92.21 | 60.31 |
| Titles and brand + title cosine | 57.53 | 64.20 | 60.68 | 65.95 | 92.26 | 60.34 |
| Full features | 69.41 | 52.20 | 59.59 | 67.81 | 93.02 | 59.15 |
| Full + title cosine | 66.83 | 54.00 | 59.74 | 67.78 | 93.06 | 59.31 |
| Full + both cosines | 66.19 | 55.60 | 60.43 | 67.47 | 93.07 | 61.07 |

At the validation-selected thresholds, both cosines on full features
recover 17 additional matches (261 to 278) and add 27 false positives
(115 to 142). The title-only cosine on the simpler model recovers 10
matches and adds 12 false positives. AP falls slightly in both cases.
These are exploratory results on the previously used WDC test set. They
do not establish an improvement on cross-language pairs specifically.

### CPU timing

Ryzen 9 7900X, six ONNX threads and two CatBoost threads. Each run processes
all 4,500 test pairs, including SpecEq feature extraction, vectorization,
optional cosine lookup and prediction with five models. Cold runs rebuild
the embedding index once per batch. Cached runs reuse vectors in RAM.
SpecEq is warmed in both cases. Timings exclude loading data and models,
training and disk I/O. MiniLM initialization took another 0.66 s.

| Full features | Median seconds | Range (s) | Pairs/s |
| --- | ---: | ---: | ---: |
| No embeddings | 3.66 | 2.81–3.89 | 1,230 |
| Cached titles | 3.46 | 2.66–3.70 | 1,302 |
| Cached titles and descriptions | 3.65 | 2.59–3.76 | 1,234 |
| Cold titles | 6.82 | 4.17–6.93 | 660 |
| Cold titles and descriptions | 12.82 | 8.41–13.63 | 351 |

Seven runs per warm configuration and three per cold configuration.
The warm ranges overlap. The apparent speedup is within run-to-run
variation. Cold throughput fell about 46% for titles and 71% for both.
These estimates depend on machine load and repetition. The 9,000 card
occurrences share 1,000 title strings and 740 nonempty description strings,
requiring 2.55 MiB for float32 vector payloads alone. An all-unique catalog
will have fewer opportunities for reuse.

### Reproduce the embedding comparison

Generate `cards.json.gz` as above. Install `onnxruntime==1.32.0` and
`tokenizers==0.22.2` and place the [pinned MiniLM files](multilingual/README.md#reproduce-the-embedding-comparison)
in the same DATA directory. Run in order. The score step saves the five
models per full configuration locally for timing.

```sh
python -m benchmarks.ml.wdc_embeddings DATA prepare
python -m benchmarks.ml.wdc_embeddings DATA score
python -m benchmarks.ml.wdc_embeddings DATA time
```

## Lightweight card features

We retrained the five CatBoost models on full cards with and without
[seven extra title signals](../../docs/api.md). Both variants use the
same WDC splits and hyperparameters. There is no encoder, vocabulary
training or extra model at prediction time.

| Test metric | Original | Extended |
| --- | ---: | ---: |
| Precision | 69.41% | 64.94% |
| Recall | 52.20% | 62.60% |
| F1 | 59.59% | 63.75% |
| Mean individual F1 | 59.15% | 63.81% |
| Average precision | 67.81% | 70.90% |
| ROC AUC | 93.02% | 93.42% |
| True positives | 261 | 313 |
| False positives | 115 | 169 |

The validation F1 cutoffs were 0.7337 and 0.6802 respectively. The new
model finds 52 more matches at the cost of 54 more false positives.
Validation AP rose only from 67.49% to 67.82%. This is a repeated test
on WDC. Check transfer to another catalog before relying on the gain.

### Feature importance

For each group we jointly permuted its columns across validation rows
five times and measured the mean decrease in ensemble AP in percentage
points. Correlated signals can substitute for each other. These drops
are neither additive nor estimates of gains after retraining.

| Feature group | Original | Extended |
| --- | ---: | ---: |
| New title details | — | 22.16 |
| Rule checks, aggregates, relation and identifiers | 18.01 | 14.35 |
| Numeric tokens | 13.95 | 0.25 |
| Alphanumeric codes | 12.56 | 10.60 |
| Words | 7.94 | 4.22 |
| Text trigrams and length | 3.23 | 2.31 |
| Brand | 1.31 | 0.87 |
| SKU | 1.30 | 1.17 |
| Description | 0.65 | 0.55 |
| Model | 0.29 | 0.21 |

Mean CatBoost PredictionValuesChange ranked word coverage (11.36),
word Jaccard (10.34) and number Jaccard (9.76) highest before the change.
Numeric containment (9.96) led the extended model, followed by word
coverage (7.84) and word Jaccard (7.61). A short title with just
`7600` and a longer one with `7600` and `8` have numeric containment
1 and numeric Jaccard 0.5. Both views are available to the trees.

### Throughput and reproduction

On the same Ryzen 9 7900X, median wall time over six alternating runs
after warm-up went from 3.507 s to 3.616 s for 4,500 pairs, or 1,283
to 1,245 pairs/s (−3.0%). Ranges overlapped (3.16–3.64 and 3.25–3.67 s).
The timer includes SpecEq, vectorization and five-model inference.
The baseline skips the new helper and uses the original columns.
Each timed feature matrix is checked against the offline one.

Run from the root with the WDC archive and CatBoost environment above.
Rebuild the cards file first. The second command writes local models
for the timing run. The older WDC and MiniLM comparisons exclude the
new columns for comparability.

```sh
python -m benchmarks.ml.wdc DATA cards
python -m benchmarks.ml.wdc_features DATA
python -m benchmarks.ml.wdc_features DATA time
```

## Hard negative mining

We partitioned the 500 training products into four folds (seed 42).
For each fold combination we fit a smaller CatBoost classifier on pairs
outside both folds. This excludes both endpoints of every scored pair.
The 1,137 highest-scoring examples among 11,364 labeled negatives received
1.5× or 2× training weight. We kept every other pair at weight 1.
The mining models never see validation or test rows. Cluster IDs only
define folds. Neither cluster IDs nor WDC difficulty labels enter the
features. Mining is an offline step with no extra model at inference.

Category agreement uses parsed categories and unambiguous title hints.
Coverage on both sides rose from 196 to 841 of 4,500 test pairs. This
measures availability, not category accuracy. The category helper alone
took about 5.4 ms per 4,500 pairs on precomputed tokens (median of five
batches of ten runs). This timing excludes parsing and prediction.

We kept the previous five seeds and selected each threshold by validation
F1. The last column reads precision from the test PR curve at the 313th
true match (62.6% recall). This is a ranking diagnostic only. We never
deploy a threshold from the test curve. The baseline curve excludes one
false positive just below the 313th match that the validation cutoff accepts.

| Inputs | Weight | Cutoff | Precision | Recall | F1 | AP | P at 62.6% R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Extended | 1 | .6802 | 64.94 | 62.6 | 63.75 | 70.90 | 65.07 |
| Extended | 1.5 | .6182 | 66.11 | 63.2 | 64.62 | 71.11 | 66.31 |
| Extended | 2 | .5665 | 66.67 | 64.4 | 65.51 | 70.83 | 68.49 |
| With categories | 1 | .6864 | 64.86 | 62.4 | 63.61 | 71.41 | 64.80 |
| With categories | 1.5 | .5860 | 62.98 | 65.0 | 63.98 | 71.50 | 67.46 |
| With categories | 2 | .6247 | 69.81 | 59.2 | 64.07 | 71.16 | 67.31 |

At the original validation F1 protocol, double weight without categories
recovered nine matches and removed eight false positives. At matched
test recall, false positives fell from 168 to 144. Precision remained
below the earlier 69.41% target. The categorical model with double
weight exceeded that target only at lower recall.

We also tried maximizing validation precision subject to the original
validation recall of 67.2%. Double weight without categories then reached
65.85% precision and 64.8% recall on test. With categories it reached
64.14% and 64.4%. This experiment reuses the same test set. Recheck
thresholds and any selected variant on a new catalog.

```sh
python -m benchmarks.ml.wdc DATA cards
python -m benchmarks.ml.wdc_mining DATA
```

## Token rarity and description evidence

The new experiments use the same five CatBoost seeds, full extended
features without category flags and 2× weight for the same 1,137 mined
negatives. We selected each ensemble threshold by validation F1. Metrics
are percentages on the same 4,500 test pairs. The final precision column
is descriptive, read at the 322nd true match on the test PR curve. The
test curve was not used to select a deployment threshold.

| Extra features | Precision | Recall | F1 | AP | P at 64.4% R | Extra ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| None | 66.67 | 64.4 | 65.51 | 70.83 | 67.08 | — |
| IDF | 61.79 | 69.2 | 65.28 | 71.20 | 64.92 | 12.9 |
| Description evidence | 70.31 | 63.0 | 66.46 | 73.63 | 68.37 | 48.2 |
| Evidence + IDF | 62.05 | 72.6 | 66.91 | 73.85 | 68.08 | 55.3 |
| Evidence + uniform weights | 69.18 | 62.4 | 65.62 | 73.87 | 67.51 | 56.4 |
| Evidence + capped length | 68.63 | 65.2 | 66.87 | 73.30 | 68.66 | 56.9 |

**Recommended for a fresh evaluation:** evidence plus capped length.
At the validation cutoff of 0.5961, this variant found 326 true matches
and 149 false positives, compared with 322 and 161 for the baseline.
It needs no frequency dictionary. Evidence plus IDF produced higher recall
at its validation cutoff but flagged 222 false positives. A 0.04 point F1
difference is too small to establish superiority. The controls were added
after inspecting initial results on this already reused test set.

**Token weighting.** Case-folded alphanumeric tokens count once per title.
For 2,841 training card IDs we fitted 3,349 weights using
`1 + ln((N + 1) / (df + 1))`. Unknown tokens receive the singleton weight.
Of the distinct-per-title token occurrences, 604/9,759 in validation and
3,051/9,140 in test were unseen. This shift may limit the usefulness of
IDF. Controls give every token weight one or use `min(length, 12)`.
The five features are weighted Jaccard, containment, highest shared weight,
shared weight after removing the strongest common token, and the lower
unmatched weight of the two titles.

**Description evidence.** Look for tokens unique to one title in the
opposite description. Count tokens explained this way, then measure the
smaller remaining mismatch count, the shorter of the two longest residual
tokens and shared code patterns among those differences (AX10 and AX11
both yield AX#). Also count tokens present in both titles and both
descriptions. These are weak signals. Descriptions can mention accessories.

**Cost.** Extra milliseconds are median extraction time alone over seven
runs on 4,500 pairs, with a fresh per-run card cache. They exclude training,
IDF fitting, model prediction and the existing SpecEq pipeline. All extra
feature matrices were identical after swapping both sides on 28,835 pairs.
No new model or dictionary ships with the library.

```sh
python -m benchmarks.ml.wdc DATA cards
python -m benchmarks.ml.wdc_rarity DATA
```

## Partial matches, model codes and catalog frequencies

We tested two settings for a lightweight CatBoost matcher. Both keep
HNM ×2 and the capped-length and description features above. No neural
model or language-specific dictionary is required.

- **Pair** works on two cards in isolation. It measures overlap of
  compact character 4-grams, adjacent words and alphabetic/numeric runs.
  It also checks whether codes like RX-7800 occur as RX7800 or RX 7800
  in the other title or description, plus agreement of multi-digit numbers.
  These are weak signals. A partial code can also match a longer identifier.
- **Catalog** adds five IDF features fitted on the distinct (title,
  description) records available in each split. The same card appearing
  in many pairs counts once. This is transductive: the unlabeled target
  catalog influences the features. In production, freeze the frequency
  table per catalog snapshot. A single pair or arbitrary mini-batches
  cannot reproduce catalog scores.

These experiments draw on [model words in product matching](https://repub.eur.nl/pub/40749)
and [partial matching with q-grams](https://repub.eur.nl/pub/86179).
The feature definitions and numbers here come from our own experiments.

### Selecting features

Validation AP on WDC with seeds 11, 23 and 37, 160 trees and depth 6
was 70.58 for the earlier capped-length baseline. Adding fragments alone
gave 71.07, model codes alone 72.78 and catalog IDF alone 73.27.
Fragments and codes together reached 73.11, and all three reached 74.64.

### Frozen comparison

We retained the two combined variants and repeated the comparison with
the original five seeds. Thresholds maximize WDC validation F1. The
[DeepMatcher Abt-Buy](https://github.com/anhaidgroup/deepmatcher/blob/master/Datasets.md)
test split contains 1,916 pairs with 206 matches. We used name and
description only. We did not train on Abt-Buy or change the thresholds
for it. Catalog IDF uses the unlabeled cards in the target split.
The two datasets have different candidate distributions. Compare variants
within the same dataset.

| Test | Variant | Cutoff | Precision | Recall | F1 | AP | TP | FP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| WDC | Previous | .59612 | 68.63 | 65.20 | 66.87 | 73.30 | 326 | 149 |
| WDC | Pair | .62762 | 71.05 | 64.80 | 67.78 | 76.07 | 324 | 132 |
| WDC | Catalog | .58764 | 72.73 | 70.40 | 71.54 | 79.43 | 352 | 132 |
| Abt-Buy | Previous | .59612 | 85.02 | 85.44 | 85.23 | 91.34 | 176 | 31 |
| Abt-Buy | Pair | .62762 | 86.83 | 86.41 | 86.62 | 92.38 | 178 | 27 |
| Abt-Buy | Catalog | .58764 | 86.26 | 88.35 | 87.29 | 93.74 | 182 | 29 |

For a stricter operating point, maximizing validation precision subject to
at least 66.8% validation recall gave a catalog threshold of 0.64893.
WDC precision was 77.64% at 64.6% recall. Abt-Buy precision was 88.50%
at 85.92% recall. This WDC recall falls below the previous 65.2%.

On 4,500 WDC pairs the median time over nine runs for the experimental
feature blocks alone was 56.6 ms for the previous variant, 116.6 ms
for pair and 130.5 ms for catalog. This includes building per-run card
caches and catalog statistics, excluding the existing SpecEq pipeline
and prediction. Feature vectors were identical under pair reversal.

### CatBoost size

We screened depths 4, 6 and 8 with 80, 160 and 240 trees per model using
three seeds. Validation AP peaked at 76.16 with depth 8 and 240 trees.
The depth-6 model with 80 trees scored 72.74 versus 74.64 with 160.
The larger setting improved WDC test AP to 79.82 across five seeds but
test F1 was 71.14, below the original catalog setting. A single depth-8
model (seed 11) reached 71.23 F1 at 67.81 precision and 75.0 recall.
Prediction alone took 5.4 ms for one versus 28.0 ms for five depth-8
models on 4,500 precomputed rows (median of 15 runs). We did not test
this follow-up sweep on Abt-Buy. The WDC results remain exploratory.

### Reproduce the search

Follow the WDC setup above and save [the Abt-Buy archive](https://pages.cs.wisc.edu/~anhai/data1/deepmatcher_data/Textual/Abt-Buy/abt_buy_exp_data.zip)
as `DATA/abt.zip`. Only the `final` command requires this archive.

```sh
python -m benchmarks.ml.wdc DATA cards
python -m benchmarks.ml.wdc_search DATA sweep
python -m benchmarks.ml.wdc_search DATA final
python -m benchmarks.ml.wdc_search DATA tune
python -m benchmarks.ml.wdc_search DATA tuned
python -m benchmarks.ml.wdc_search DATA time
```

## Catalog context

This offline experiment uses all distinct listing IDs available in each
WDC split as one deduplication pool. Abt-Buy uses both full source tables
(1,081 and 1,092 cards), searching only across stores. WDC pools come
from a benchmark sample, not the original stores' full inventories.
Candidate lists never use annotated edges, labels, cluster IDs or CatBoost
predictions. Only annotated pairs enter the classification metrics,
including those missing from the shortlist. These are not end-to-end
metrics over every possible pair.

```python
from benchmarks.ml.catalog_context import CatalogContext

left = ["Acme AX12 red", "Acme AX12 blue"]
right = ["Acme AX12 blue", "Acme AX12 red", "Acme AX99 black"]
context = CatalogContext(left, right)
assert context.features(0, 1)["mutual.best"] == 1
```

Build once per snapshot. Omit the right list for deduplication. Use
zero-based row indices on each side. The index searches by cosine of
binary word and character-trigram TF-IDF vectors. It retains up to 32
positive neighbors, excluding self and groups tied across the cutoff.
Scores outside the retained set count as zero. Sparse multiplication
uses blocks of 128 rows. Common terms can still cause quadratic work
on large, dense catalogs.

- Competition measures the gap to the best alternative and counts
  retained candidates within 80% of the leading score on each side.
- Mutual ranking uses both reciprocal ranks and a strict mutual winner
  flag. Ties share a rank and cannot create a strict winner.
- Local IDF averages the two neighborhood weights per token. Each
  neighborhood uses 1 + log((size + 1) / (document frequency + 1)).
  Weighted Jaccard, containment, highest shared weight and unmatched
  weight supplement global IDF. The neighborhood approximates a product
  family without requiring brand metadata or a category classifier.

### Five-seed comparison

We retained HNM ×2, 160 trees, depth 6, the same splits and WDC validation
F1 thresholds per variant. Abt-Buy thresholds were frozen. Its baseline
now fits global IDF on both entire tables, so use the new baseline for
this comparison. The earlier experiment used only cards present in
the test pairs. No Abt-Buy labels were used for training or thresholds.

| Context added | WDC P | WDC R | WDC F1 | WDC AP | Abt-Buy P | Abt-Buy R | Abt-Buy F1 | Abt-Buy AP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| None | 72.73 | 70.40 | 71.54 | 79.43 | 84.40 | 89.32 | 86.79 | 93.48 |
| Competition | 70.34 | 74.00 | 72.12 | 79.89 | 83.04 | 90.29 | 86.51 | 94.76 |
| Mutual | 69.05 | 75.40 | 72.08 | 79.84 | 83.56 | 91.26 | 87.24 | 93.94 |
| Local IDF | 73.72 | 69.00 | 71.28 | 78.54 | 85.12 | 88.83 | 86.94 | 93.21 |
| Competition + mutual | 68.44 | 74.60 | 71.39 | 80.27 | 82.02 | 90.78 | 86.18 | 95.08 |
| All three | 71.08 | 69.80 | 70.43 | 78.90 | 86.85 | 89.81 | 88.31 | 94.54 |

Competition plus mutual ranking had the highest validation AP (75.82%)
and the highest test AP on both benchmarks. Use it as a ranking candidate.
For automatic decisions, the same combination with a stricter threshold
(maximum validation precision at validation recall of at least 66.8%)
gave 77.70% precision and 63.4% recall on WDC, and 92.15% precision
and 85.44% recall on Abt-Buy. None of the variants consistently improved
both precision and recall over the baseline across the two datasets.

### Shortlist coverage and cost

At least one direction recovered 497/500 positives on WDC and 206/206
on Abt-Buy at top 32. Requiring both sides to rank each other first,
including ties, would retain only 180/500 and 169/206. Keep mutual
ranking as evidence. These figures measure known positives only.

Median context-only times over seven runs were 87 ms for indexing 1,000
WDC titles plus 55 ms for exporting 4,500 feature rows. Abt-Buy took
174 ms for 2,173 titles and 30 ms for 1,916 rows. No runtime dependency
or public API change is required for the library.

```sh
python -m benchmarks.ml.wdc_context DATA sweep
python -m benchmarks.ml.wdc_context DATA final
python -m benchmarks.ml.wdc_context DATA time
```

## Product graphs and duplicate groups

There are two distinct experiments. One adds neighborhood features to a
binary decision. The other builds a partition from scored candidate
edges. Their datasets and F1 denominators differ.

### Pair prediction

Each card is a node in a joint title index. Even for Abt-Buy, the graph
includes within-store neighbors so a cross-store pair can have a common
neighbor. Existing competitive ranks still use the opposite store only.
No labels or preselected edges enter graph construction. Four graph
features measure common neighbors, weighted overlap excluding the two
endpoints, the strongest two-hop path (minimum of the two edge weights)
and its advantage over direct similarity. Four more compare support
among reciprocal neighbors within 65% or more of both endpoints' best
similarity. All features were checked under pair reversal.

| Extra features over catalog IDF | WDC P | WDC R | WDC F1 | Abt-Buy P | Abt-Buy R | Abt-Buy F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Competition and mutual rank | 68.44 | 74.60 | 71.39 | 82.02 | 90.78 | 86.18 |
| Same plus graph | 72.35 | 67.00 | 69.57 | 84.40 | 89.32 | 86.79 |
| Same plus graph and reciprocal support | 72.86 | 59.60 | 65.57 | 90.37 | 82.04 | 86.01 |
| Graph and reciprocal support alone | 69.50 | 67.00 | 68.23 | 88.77 | 80.58 | 84.48 |

Five CatBoost seeds, HNM ×2 and validation F1 cutoffs were unchanged
in procedure. No consistent improvement supports enabling these features
by default. The official WDC validation and test pools contain exactly
two cards per product. A third card can represent a similar variant.

### Multi-card deduplication

The WDC training pool contains 2,841 cards for 500 products with 3–11
listings each. We shuffled product IDs with seed 42 into five folds of
100 products. In each run all pairs touching the held-out products were
excluded from training, including mining. We rebuilt the title index,
IDF, graph, vectorizer and five-model ensemble independently. Each test
pool contained only its own 100 products. Catalog IDs and labels were
used for splitting and scoring, never as graph features.

We scored the union of both top-32 lists with competition, mutual rank,
graph and reciprocal support. This recovered 8,434 of 8,471 true pairs
in 56,202 candidates across the five pools. Every product contributed
to evaluation once. Missing true links count as false negatives.
Direct decisions and all group methods use the same scores.

Pair counts are pooled over the five folds at threshold 0.60. Each
predicted group implies every pair of members. Exact groups require
all cards of one product with no extras. Direct decisions can overlap
and do not define groups.

| Method | Precision | Recall | F1 | TP | FP | Exact groups / 500 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct scores | 89.63 | 84.72 | 87.11 | 7,177 | 830 | — |
| Connected components | 58.50 | 97.26 | 73.06 | 8,239 | 5,845 | 317 |
| Complete linkage | 97.83 | 62.28 | 76.11 | 5,276 | 117 | 261 |
| Average linkage | 96.27 | 85.92 | 90.80 | 7,278 | 282 | 371 |
| Average with rule veto | 96.30 | 66.32 | 78.55 | 5,618 | 216 | 259 |

Connected components added 5,015 false links through chains. Complete
linkage requires every cross score to clear the threshold. Average
linkage requires every cross score to exist and compares their mean
with the threshold. Among its 458 additional true and 72 additional
false links below threshold, the net change also reflects direct links
discarded when groups were incompatible. It still produced 29 mixed
groups. The veto blocked any specification conflict, variant or
incompatible pair. Its recall penalty was large.

Median average-link clustering time was 8.64 ms per fold after scoring.
At threshold 0.80 its precision rose to 98.40% and recall fell to 60.94%.
These absolute numbers describe small, duplicate-rich pools. Average
linkage was explored after inspecting fold zero. Validate on new
catalogs with singletons before using it for unattended merging.

```python
from benchmarks.ml.product_graph import duplicate_groups

scores = {(0, 1): 0.99, (1, 2): 0.93, (0, 2): 0.70}
assert duplicate_groups(3, scores, 0.8, linkage="average") == [(0, 1, 2)]
assert duplicate_groups(3, scores, 0.8, linkage="complete") == [(0, 1), (2,)]
```

Use the same WDC cards and Abt-Buy archives as above. Sum TP, FP and
FN across the five group runs before calculating metrics.

```sh
python -m benchmarks.ml.wdc_context DATA graph
python -m benchmarks.ml.wdc_groups DATA 0
python -m benchmarks.ml.wdc_groups DATA 1
python -m benchmarks.ml.wdc_groups DATA 2
python -m benchmarks.ml.wdc_groups DATA 3
python -m benchmarks.ml.wdc_groups DATA 4
```
