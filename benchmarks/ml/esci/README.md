# Real product search with ESCI

This local benchmark samples the [Amazon Shopping Queries Dataset](https://github.com/amazon-science/esci-data/tree/7916cdf6ab75a462e77f20ab40428a10923998d5).
See the upstream [license](https://github.com/amazon-science/esci-data/blob/7916cdf6ab75a462e77f20ab40428a10923998d5/LICENSE)
and [notice](https://github.com/amazon-science/esci-data/blob/7916cdf6ab75a462e77f20ab40428a10923998d5/NOTICE).
Source labels and titles come from the public corpus. No employer data,
generated titles, model labels or translations enter the main sample.
The repository contains scripts and results. The generated data stays local.

## Sampling

[Build](build.py) uses the small ranking subset and retains the original
train/test assignment. Each of the US, Spanish and Japanese marketplaces
contributes 1,000 training and 500 test queries. Shuffle offers without
looking at labels, deduplicate titles per pool and take ten per query.
Remove from training any test or paired product ID and any matching query
or title after case folding and whitespace normalization. Eligible queries
must have ten candidates left. This is a custom balanced sample, so the
numbers do not reproduce the official full-pool leaderboard.

| Split | Queries | Exact | Substitute | Complement | Irrelevant |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train | 3,000 | 13,414 | 10,095 | 1,806 | 4,685 |
| Test | 1,500 | 6,629 | 5,155 | 876 | 2,340 |

The 45,000 rows cover 44,435 distinct ASINs and 44,416 normalized titles.
A separate paired probe keeps 2,151 Spanish and 1,040 Japanese test rows
whose ASIN also has a different US title. Evaluate each query twice with
the same upstream label, changing only the title. This can overlap the
main test. Market is a proxy for language. Localized titles can also differ
in detail, so this measures cross-market robustness, not translation alone.

## Evaluation

[Evaluate](evaluate.py) fits three four-class CatBoost models with fixed
settings from the [synthetic benchmark](../multilingual/README.md).
Each model sees only numeric features of the query and title.
XL adds folded words, transliteration, prefixes, script changes and
canonical specification overlap. Words adds bidirectional minimum and mean
best-token cosine similarities from frozen 384-dimensional MiniLM embeddings.
All candidates are scored. Accuracy uses all four labels. AUC separates
Exact from the other three classes. Ranking uses P(Exact) and stable ties.
Recall@3 and nDCG@3 use binary Exact relevance and average over queries
with at least one Exact result. These targets differ from the synthetic task.

## Results

All metrics below are percentages. Of 1,500 test queries, 1,422 had at
least one Exact candidate. All 15,000 pairs contribute to accuracy and AUC.

| Inputs | Four-class accuracy | Exact AUC | Recall@3 | nDCG@3 |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 46.77 | 64.54 | 43.55 | 65.76 |
| Baseline + XL | 48.05 | 65.42 | 44.12 | 66.38 |
| Baseline + XL + Words | 48.27 | 66.00 | 45.03 | 67.18 |

| Market | Baseline Recall@3 | XL | XL + Words |
| --- | ---: | ---: | ---: |
| Spain | 43.38 | 44.66 | 45.18 |
| Japan | 43.53 | 43.83 | 43.99 |
| US | 43.75 | 43.89 | 45.93 |

| Paired probe | Local Exact AUC | US title Exact AUC | US title four-class accuracy |
| --- | ---: | ---: | ---: |
| Baseline | 68.77 | 62.46 | 43.65 |
| XL | 69.86 | 62.26 | 41.77 |
| XL + Words | 70.32 | 64.61 | 43.65 |

Word embeddings improve ranking most on US queries. For the paired probe,
switching to US titles still lowers AUC. The full model's four-way
accuracy on alternate titles ties the baseline despite better Exact AUC.
These results support evaluating reranking separately from automatic filtering.

Paired bootstrap over 1,422 eligible queries, 2,000 resamples and seed 614,
gives these 95% intervals in percentage points. This measures query sampling
uncertainty for fixed models and pools. It excludes training variance.

| XL + Words compared with | Recall@3 change | nDCG@3 change |
| --- | ---: | ---: |
| Baseline | +1.47 [0.42, 2.51] | +1.42 [0.30, 2.50] |
| XL | +0.90 [0.01, 1.88] | +0.80 [−0.14, 1.76] |

### CPU timing

Ryzen 9 7900X, native SpecEq, two CatBoost threads. Three timed passes
after one prediction pass, from raw input strings through probabilities.
Training, disk reads, model loading and embedding preparation are separate.

| Inputs | Seconds for 15,000 pairs, min / median / max | Median pairs/s |
| --- | ---: | ---: |
| Baseline | 12.66 / 12.69 / 12.70 | 1,182 |
| XL | 13.26 / 14.17 / 14.48 | 1,058 |
| XL + Words, resident vectors | 13.43 / 13.68 / 16.40 | 1,096 |

The warm full model took about 8% longer than baseline at the median.
The XL and XL + Words ranges overlap. The timings do not establish that
adding word similarity speeds up XL. Summing separate stages gives about
35.63 s with an empty word cache, 26.25 s with training words and 13.76 s
on replay including the vocabulary scan. These are estimates for this batch.

## Cache and memory

[Cache construction](cache.py) uses the same case-folded alphabetic tokens as
the first experiment. Encode each missing string once in length-sorted
batches of 64. Digits remain available to SpecEq. Japanese runs without
spaces can span whole phrases. There is no Japanese morphological tokenizer.

The full sample covers 88,310 token types against 500 in the synthetic
benchmark. The training cache contains 66,621 entries and took 36.34 s to
build. On test, 40,756 distinct tokens account for 221,993 occurrences,
counting the query once per pool. Of these occurrences, 86.24% were already
covered before processing any test rows. A further 21,689 unique vectors
were needed. With isolated market caches the corresponding coverage was
90.67% for Spain, 63.72% for Japan and 91.20% for the US.

| Initial state | New vectors on test | Cache preparation |
| --- | ---: | ---: |
| Empty | 40,756 | 21.95 s |
| Training vocabulary | 21,689 | 12.57 s |
| Repeated test | 0 | 0.075 s |

These are single batch preparation measurements, separate from scoring.
They exclude the 0.54 s model load. The cold run overlapped CPU work for
another fit. MiniLM uses six CPU threads. The 88,310 float32 vectors
occupy 135.6 MB, about 156 MB including estimated Python dictionary,
string and array overhead. This excludes the encoder, CatBoost, temporary
batches and an extra 4,118 tokens for the paired probe.

[LRU replay](reuse.py) counts token lookups in file order after training.
It simulates eviction without running inference. Hits include tokens seen
earlier in the same pass. These rates are workload-specific, especially
because rows are grouped by market and query.

| Capacity | Vector payload | Test hits | Repeat hits |
| ---: | ---: | ---: | ---: |
| 4,096 | 6 MiB | 74.72% | 74.72% |
| 16,384 | 24 MiB | 81.60% | 81.55% |
| 32,768 | 48 MiB | 83.36% | 83.73% |
| 65,536 | 96 MiB | 89.68% | 100% |
| Unlimited | 129.36 MiB for this sample | 90.23% | 100% |

## Reproduce

Use Python 3.13 and the [pinned ONNX model and dependencies](../multilingual/README.md#reproduce-the-embedding-comparison).
Place the model and tokenizer in the same local directory as the source
files. The following shell commands use an ignored directory. Allow space
for 1.16 GB of source parquet files, the model and derived files. Rebuild
the word cache whenever changing the corpus or encoder.

```sh
python -m pip install -e . pandas==2.3.2 pyarrow==22.0.0 catboost==1.2.10 scikit-learn==1.8.0 tokenizers==0.22.2 onnxruntime==1.32.0 pytest
d=benchmarks/ml/esci/data
mkdir -p "$d"
model=https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42
curl -fL "$model/tokenizer.json" -o "$d/tokenizer.json"
curl -fL "$model/onnx/model_quint8_avx2.onnx" -o "$d/model_quint8_avx2.onnx"
source_url=https://media.githubusercontent.com/media/amazon-science/esci-data/7916cdf6ab75a462e77f20ab40428a10923998d5/shopping_queries_dataset/shopping_queries_dataset_
for name in examples products
do
  curl -fL "$source_url$name.parquet" -o "$d/esci-$name.parquet"
done
export TOKENIZERS_PARALLELISM=false
python -m benchmarks.ml.esci.build "$d"
python -m benchmarks.ml.esci.cache "$d"
python -m benchmarks.ml.esci.evaluate "$d"
python -m benchmarks.ml.esci.reuse "$d"
python -m pytest benchmarks/ml/esci benchmarks/ml/multilingual
```

The generated files are `esci45.csv` and `paired.csv`. The builder verifies
upstream hashes. The evaluation log prints accuracy, Exact AUC, Recall@3
and nDCG@3 in that order. The paired probe prints only the first two.

## Catalog identity audit

Run `python -m benchmarks.ml.esci.identifiers "$d" --parity` after building
the CSV. This separate parser audit covers the US and Spanish rows only.
The ranking tables above predate these parser changes.

On 10,000 test rows, the catalog brand was present as an alphanumeric
substring after case folding in 7,176 titles. This proxy can include
accidental short matches, aliases, parent brands and compatibility targets.
The dictionary was expanded using training examples. Test counts were
inspected during development, so this is a regression audit.

| Visible brand subset | Before | After |
| --- | ---: | ---: |
| Matches metadata | 384 | 844 |
| Differs from metadata | 131 | 132 |
| No prediction | 6,661 | 6,200 |
| Agreement among predictions | 74.56% | 86.48% |
| Share of visible rows correctly identified | 5.35% | 11.76% |

Across all 10,000 test rows, model output increased from 38 to 69 and SKU
output changed from 815 to 797. These are counts only. There are no matching
gold fields for those outputs. The Python and native parsers agreed on all
three fields across 30,000 training and test rows.

In six interleaved local passes per version with four Rayon threads, median
time to parse 30,000 titles rose from 1.96 s to 2.16 s. Background CPU
load varied substantially, so treat this as an approximate cost.

## Prefix brand dictionary

[Build the list](brands.py) with `python -m benchmarks.ml.esci.brands "$d"`
after downloading the two pinned source files. Compare the output
`brands.txt` with `src/speceq/_brand_names.txt`. The shipped data includes
the [upstream notice](../../../src/speceq/ESCI-NOTICE.txt) and
[license](../../../src/speceq/ESCI-LICENSE.txt).

The builder uses the full US and Spanish training split, excluding product
IDs appearing in either market's test set. It counts each product ID once.
A candidate must be 4–32 characters long with at least four letters, start
at least eight distinct product titles as a complete name, appear in the
metadata for at least three queries, and agree with the brand metadata in
at least 95% of titles starting with that name. The most frequent spelling
wins. The list contains 10,051 names. Existing dictionaries already cover 53,
leaving 9,998 additional names. No product titles or IDs are bundled with it.

The fallback checks the first 32 characters and the following boundary.
It leaves stronger signals and custom aliases intact. Later mentions do not
count. For ambiguous brands and categories use catalog-specific overrides.

### Repeat audit

The same 7,176 visible-brand test rows were used for this regression check.
The score is agreement with the catalog, not human-verified precision.

| Visible brand subset | Before prefix list | With prefix list |
| --- | ---: | ---: |
| Matches metadata | 844 | 3,053 |
| Differs from metadata | 132 | 138 |
| No prediction | 6,200 | 3,985 |
| Agreement among predictions | 86.48% | 95.68% |
| Correct share of visible rows | 11.76% | 42.54% |

On the remaining 2,824 rows where the brand was absent or not literally
visible, predictions increased from 73 to 90. Aliases and inferred brands
cannot be evaluated reliably by literal matching on those rows.

We timed six interleaved passes of `parse_many` per local build on the
same Ryzen 9 7900X with four SpecEq workers. Each pass materialized all
products. Data loading and initialization were excluded.

| Build | 30,000 US and Spanish rows | 19,248 ASCII-only rows |
| --- | ---: | ---: |
| Before the identifier changes | 716 ms | 118 ms |
| Previous identifier parser | 804 ms | 126 ms |
| Prefix dictionary and optimizations | 492 ms | 123 ms |

Native fallbacks dropped from 542 to 191 rows after adding support for
common punctuation and ordinal indicators. Phone and bundle rules run
only when the title has a candidate family. The ASCII-only subset benefits
less and remains around 4% slower than the earliest build. Individual
timings vary with machine load. The full product dictionaries agreed for
all 30,000 rows between native and pure Python.

## CatBoost after the identity changes

This comparison uses three local parser snapshots and a fixed ESCI split.
The primary experiment excludes Japan from both training and scoring.
There are 20,000 training pairs, 10,000 test pairs and 942 test queries
with at least one Exact result. The same frozen token vectors and
training settings are reused. CatBoost is refitted for every configuration.
No metadata brand, identifier or marketplace is supplied to the model.

To score the installed parser on this slice, run
`python -m benchmarks.ml.esci.evaluate "$d" --es-us --seed 11`.
Omit `--es-us` for the previous three-market protocol. Historical rows
require the corresponding local code snapshots.

### US and Spain, mean of five fits

These models use XL and word embeddings. Seeds were 11, 23, 37, 53 and 71.
All metrics are percentages. Means use unrounded scores.

| Parser | Accuracy | Exact AUC | Recall@3 | nDCG@3 |
| --- | ---: | ---: | ---: | ---: |
| Before the identifier changes | 47.472 | 65.706 | 44.685 | 65.861 |
| Updated identifier rules | 47.626 | 65.708 | 44.388 | 65.697 |
| Updated rules and prefix dictionary | 47.592 | 65.796 | 44.905 | 65.975 |

The average Recall@3 change was +0.220 percentage points over the original
parser and +0.517 over the intermediate parser. Per-seed differences from
the original ranged from −0.152 to +0.551. These comparisons do not
establish a reliable overall ranking improvement.

### US and Spain, fixed seed 11

| Inputs | Original Recall@3 | Updated Recall@3 | Original nDCG@3 | Updated nDCG@3 |
| --- | ---: | ---: | ---: | ---: |
| Base | 43.495 | 43.868 | 64.573 | 65.386 |
| XL | 44.489 | 44.611 | 65.579 | 65.804 |
| XL + Words | 45.058 | 44.906 | 66.003 | 66.123 |

For XL + Words the 95% paired bootstrap intervals for the change were
[−1.14, +0.84] points for Recall@3 and [−0.85, +1.10] for nDCG@3.
With the updated parser, adding words to XL gave +0.295 points of Recall@3
and +0.319 of nDCG@3. Both intervals also included zero. On 2,151 Spanish-market
pairs evaluated with US titles, Exact AUC rose from 64.65% to 65.36%
for XL + Words.

The number of pairs with brands on both sides rose from 275 to 713.
Models were available on both sides in 4 versus 8 pairs, and seller codes
in zero pairs. The update also changed some category and specification
features. This is a parser comparison, not an isolated SKU experiment.
In an exploratory slice of 92 rankable queries with a comparable brand in
either parser, Recall@3 rose from 48.56% to 51.19% with XL + Words
(95% interval for the change [−1.55, +7.06] points).

### Three-market control

On the original 15,000 test rows with seed 11, XL + Words went from
48.47% to 48.02% accuracy, 66.01% to 65.93% Exact AUC, 44.84% to 44.61%
Recall@3 and 67.05% to 66.78% nDCG@3. The 95% interval for the Recall@3
change was [−0.94, +0.52] percentage points.

The reconstructed original snapshot did not exactly reproduce the earlier
report (44.84% versus 45.03% Recall@3 for XL + Words). A separate direct
run of the original base configuration reproduced the new baseline of
43.30% Recall@3, with zero differing feature values across 45,000 rows
compared with the cached base matrix. The historical discrepancy remains
unresolved. All deltas in this section use within-run comparisons.
