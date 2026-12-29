# Predicting relevance for incomplete search results

Query ranking remains an offline experiment. SpecEq 1.1 includes a separate
[optional CatBoost matcher](../../docs/ml.md) for catalog duplicates. The default filter and reranker continue to use only rules.

For card-to-card identity matching, see the [WDC Products experiment](wdc.md)
and [token rarity with hard negatives](wdc.md#token-rarity-and-description-evidence).
The [catalog experiment](wdc.md#partial-matches-model-codes-and-catalog-frequencies)
checks transfer to Abt-Buy with thresholds frozen on WDC. See also the
[competition, mutual ranking and local IDF comparison](wdc.md#catalog-context)
and [duplicate group evaluation](wdc.md#product-graphs-and-duplicate-groups).
See [sparse retraining and no-match calibration](sparse.md#sparse-retraining-and-no-match).
See [contextual calibration and soft rejection](sparse.md#contextual-calibration-and-soft-rejection) for transfer results.
See [second-round hard negative mining](sparse.md#second-round-hard-negative-mining) for the residual error audit.
See [ambiguous pairs and adaptive thresholds](sparse.md#ambiguous-pairs-and-adaptive-thresholds) for filtered and full metrics.
See [small-catalog recall recovery](sparse.md#small-catalog-recall-recovery) for the threshold ablation and partition checks.
See [independent size and density check](sparse.md#independent-size-and-density-check) for the comparison on unseen products.
See [per-card density](sparse.md#per-card-density) for the local recovery experiment and timings.
See [recall by stage](sparse.md#recall-by-stage) for retrieval, classification and grouping errors.
See [hard positives and candidate expansion](sparse.md#hard-positives-and-candidate-expansion) for the HPM comparison and CPU costs.
See [precision after hard positive mining](sparse.md#precision-after-hard-positive-mining) for paired errors and a separate verification draw.
The [singleton stress test](sparse.md) measures false merges and cost up to 107,010 cards.

The [45,000-pair ESCI experiment](esci/README.md) measures ranking,
CPU costs and cache reuse on real queries and offers from three markets.

See also the [40,000-pair multilingual benchmark](multilingual/README.md) for
three-way relevance classification and full-pool ranking on unseen families.

## Reproduce

From the repository root in an isolated environment with Python 3.13 run

```console
python -m pip install -e . catboost==1.2.10 scikit-learn==1.8.0
python benchmarks/ml/coverage.py
```

The [script](coverage.py) trains CPU classifiers locally with seed 11, depth 4,
80 iterations and learning rate 0.08. It writes no trained models. An example
for a fixed training vocabulary with mixed product categories follows.

```python
from sklearn.feature_extraction import DictVectorizer
from speceq import compare_many

query = "SSD 1 TB black"
columns = DictVectorizer(sparse=False)
train = columns.fit_transform(
    [r.features() for r in compare_many(query, ["SSD 500 GB black", "SSD 1 TB"])]
)
test = columns.transform([r.features() for r in compare_many(query, ["SSD 2 TB"])])
assert train.shape[1] == test.shape[1]
```

## Protocol

The [v2 pools](../relevance/v2/README.md) contain 500 synthetic queries,
25 categories and 5,000 titles in five languages. Rules already used these
pools for development. The initial candidate order is synthetic. The labels
describe relevance and sometimes rely on facts omitted from the title.
**An estimated positive does not prove a missing specification.**

Only 901 unknown rows enter CatBoost, 490 positive and 411 negative.
The other 4,099 decisions stay fixed, including 208 rule matches labeled
irrelevant. AUC and accuracy at 0.5 refer only to unknown rows.
Recall@3 is averaged over all queries after sorting only the unknown group
by descending model score, retaining original order for ties. This uses all
model scores independently of the abstention thresholds below.

- Known categories use four folds. Each fold holds out one of four intent
  numbers across every category and language, keeping translations together.
- Unseen categories use five folds, holding out five complete categories each.
  Each query belongs to exactly one test fold. Both evaluations use the
  same 5,000 examples under different splits. No comparison holdout was used.
- Summary uses the ten [aggregate features](../../docs/api.md#features-and-scores).
  Fields adds sparse checks, missing flags and gaps. Text uses normalized
  word and number set overlap (Jaccard) and the title/query length ratio.
  The dictionary is fitted separately on training rows in each fold.
  Rank, reason, hidden catalog facts and row IDs are excluded.
- Category experiments use the catalog category extracted from the intent
  prefix as a one-hot training feature. At test time the category is either
  supplied or predicted from the query by a cosine nearest neighbour on
  character TF-IDF (3–5 characters). Training uses unique training queries.
  This closed-set classifier cannot identify a new class and is excluded
  from the unseen-category comparison.

## Results

| Input | Known AUC | Known accuracy | Known Recall@3 | Unseen AUC | Unseen accuracy | Unseen Recall@3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rules only | — | — | 72.99% | — | — | 72.99% |
| Summary | .591 | 59.60% | 73.68% | .596 | 58.82% | 73.45% |
| Fields | .784 | 72.92% | 74.75% | .683 | 63.26% | 73.79% |
| Text | .697 | 66.04% | 74.87% | .682 | 63.49% | 74.72% |
| Fields + text | .800 | 76.25% | 75.90% | .714 | 64.82% | 73.95% |
| Fields + category | .787 | 73.47% | 74.85% | — | — | — |
| Fields + text + category | .797 | 75.47% | 75.53% | — | — | — |

The categorizer identified 498/500 queries. Supplied and inferred categories
gave the same rounded metrics. Among unknown rows, fields produced 70 distinct
vectors and fields plus category produced 71. Even choosing the majority
label separately for each vector with access to all answers leaves at least
223 errors in either case if every row must be classified. A separate
categorizer adds little information here. Text alone ranked unseen
categories better than the combined model, despite lower AUC.

## Selective decisions

Dataset coverage counts rows assigned a decision out of 5,000. It differs
from `Result.coverage`, which counts checks within one pair. A prediction
is accepted when either class score reaches the threshold. FP and FN count
only new false positives and false negatives. These are exploratory,
uncalibrated thresholds. Coverage alone says nothing about correctness.

| Split | Input | Threshold | Extra decisions | FP | FN | Coverage |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Both | Rules only | — | 0 | 0 | 0 | 81.98% |
| Known | Fields | .80 | 209 | 3 | 0 | 86.16% |
| Known | Fields + text | .80 | 205 | 0 | 0 | 86.08% |
| Known | Fields + text | .90 | 102 | 0 | 0 | 84.02% |
| Unseen | Fields | .80 | 177 | 18 | 0 | 85.52% |
| Unseen | Fields + text | .80 | 165 | 18 | 0 | 85.28% |
| Unseen | Fields + text | .90 | 104 | 4 | 0 | 84.06% |

At .80 on known categories, 198 of the 205 extra predictions were positive.
At .90 on unseen categories all 104 were positive. These results do not
justify automatic rejection, a production confidence threshold or a claim
of error-free generalization. Validate on new queries, ambiguous and
unfamiliar categories and independently labeled offers before deployment.


## Additional similarity features

The same folds and hyperparameters compare the previous fields + text
baseline with the [optional pair features](../../docs/api.md#title-and-identifier-similarity).
The script keeps the three original text column names to reproduce the
earlier runs. Word extensions add trigrams, left word coverage and count
gap. Number extensions add left number coverage and count gap.
No v2 pair has a brand, model or SKU extracted on both sides. Those
features are constant here. The last two columns use a threshold of 0.80.

| Split | Added to fields + text | AUC | Accuracy | Recall@3 | Coverage | Extra FP / FN |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Known | Baseline | .8002 | 76.25% | 75.90% | 86.08% | 0 / 0 |
| Known | Words | .8090 | 76.80% | 75.83% | 85.92% | 0 / 0 |
| Known | Numbers | .8113 | 74.69% | 75.78% | 86.42% | 0 / 0 |
| Known | Both | .8164 | 75.25% | 75.85% | 86.60% | 0 / 0 |
| Unseen | Baseline | .7140 | 64.82% | 73.95% | 85.28% | 18 / 0 |
| Unseen | Words | .7146 | 65.93% | 74.46% | 84.80% | 9 / 0 |
| Unseen | Numbers | .7214 | 65.59% | 74.90% | 84.74% | 4 / 0 |
| Unseen | Both | .7282 | 66.37% | 74.82% | 85.34% | 8 / 5 |

The combined model assigned 231 of 901 unknown rows in known categories
and 168 in unseen categories. At 0.90 those counts fell to 110 and 97,
with zero and five new errors respectively. On unseen categories the
number extension alone made fewer mistakes at 0.80 while accepting
fewer rows (138). Treat small differences as exploratory. We compared
multiple variants on the same development pools with one seed.

## Listing identity probe

Run `python -m benchmarks.ml.listings` from the repository root with the
same environment. The [fixture generator](listings.py) defines 16 families,
each with four synthetic product records. Each record has two descriptions.
All 4 × 4 pairs per family are evaluated with no SKU, shared codes and
seller-specific codes deliberately shifted to create collisions. This gives
768 correlated pairs, 192 positive. Labels come from record identity before
parsing. All descriptions of one family stay in one of four test folds.

CatBoost predicts identity from `compare_products()` features on all pairs.
No relation label or verdict is used as the target. Brand, model and SKU
were available on both sides for 648, 384 and 512 pairs respectively.

| Feature set | Overall AUC | No SKU | Shared codes | Seller codes |
| --- | ---: | ---: | ---: | ---: |
| Previous fields + text | .9961 | .9946 | 1.0000 | .9945 |
| Previous + identifiers | .9990 | 1.0000 | 1.0000 | .9972 |
| Extended words + numbers | .9868 | .9919 | .9930 | .9762 |
| Extended + brand | .9889 | .9882 | .9961 | .9772 |
| Extended + model | .9861 | .9779 | .9948 | .9813 |
| Extended + SKU | .9857 | .9832 | .9936 | .9791 |
| All features | .9927 | .9928 | .9945 | .9897 |

Adding identifiers to the previous model improved AUC by .0029. Including
every feature underperformed that baseline. This small, highly structured
probe checks feasibility. It cannot establish a production improvement.
Neither experiment changes search or comparison decisions.

## Offline HPM matcher

The experimental matcher uses the trained hard-negative first stage and
hard-positive second stage. It requires the local model files produced by
the [sparse experiments](sparse.md#hard-positives-and-candidate-expansion).
Keep these files and any catalogs in a local ignored directory.
For a UTF-8 JSON array of records with a title and optional brand and
description, run one of the following from the repository root.

```sh
python -m benchmarks.ml.wdc_match DATA cards.json
python -m benchmarks.ml.wdc_match DATA cards.json --expand
```

The output is a JSON array of zero-based matched index pairs. Both modes
use adaptive scoring and Average Linkage. The default uses the union
of top-five neighbors. Use `--expand` to add rare codes, long matching
descriptions and very close neighbors at ranks 6–10. The extra edges
must score at least .48 before linkage. Treat matches as review candidates.
The benchmark CLI expects training artifacts. The 1.1 Python API loads its own packaged weights.

See [frozen threshold evaluation](sparse.md#frozen-threshold-evaluation)
for the new catalog results and runtime measurements.
