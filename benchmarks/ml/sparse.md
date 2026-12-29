# Average linkage with mostly singleton products

The experimental grouping helper defaults to average linkage. Each
candidate merge requires a score for every cross-group pair and a mean
at or above the threshold. Unscored links block that merge. No model
or automatic merge is enabled in the public SpecEq package.

## Setup

We froze a five-seed CatBoost ensemble trained on the original 19,835 WDC
Products training pairs with HNM ×2, catalog IDF, competition, mutual
ranks, graph and group features. See [the group experiment](wdc.md#product-graphs-and-duplicate-groups).
The test clusters and singleton flags never enter the model. We sampled
whole product IDs, retaining only one random offer for singleton products.
A 95% singleton rate means 95 out of 100 products have one offer each.
The share of singleton *cards* is lower.

### Controlled WDC Products evaluation

Each scenario uses all 500 test products. Non-singletons have two offers.
Five seeds (42–46) change the retained offers and which products have
duplicates. These are repeated draws from the same pool. Counts below
are pooled over runs, so the 99% scenario contains only 25 positive
pairs across the five draws. Every run rebuilds the index. We score
the union of top-32 candidates in both directions. All true pairs count
toward recall, including retrieval misses.

At a fixed threshold of 0.80, a false singleton merge means a true
singleton was assigned to any group containing another card.

| Singleton products | Cards per run | Precision | Recall | F1 | Singletons merged in error | Exact duplicate groups |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 80% | 600 | 49.82% | 55.00% | 52.28% | 16.80% | 250 / 500 |
| 90% | 550 | 34.37% | 53.20% | 41.76% | 16.44% | 116 / 250 |
| 95% | 525 | 20.13% | 48.00% | 28.37% | 16.04% | 57 / 125 |
| 99% | 505 | 4.40% | 44.00% | 8.00% | 16.69% | 8 / 25 |

The 95% scenario retrieved 124 of 125 duplicates. At 0.80 the pair model
alone produced 65 true and 302 false links. Grouping reduced those to
60 and 238. Raising the threshold trades off many correct links for
fewer singleton errors.

| Threshold | Precision | Recall | F1 | TP | FP | Singletons merged in error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.60 | 9.42% | 71.20% | 16.64% | 89 | 856 | 1,036 / 2,375 (43.62%) |
| 0.80 | 20.13% | 48.00% | 28.37% | 60 | 238 | 381 / 2,375 (16.04%) |
| 0.90 | 35.51% | 30.40% | 32.76% | 38 | 69 | 129 / 2,375 (5.43%) |

The earlier 90.80% F1 came from pools where every product had 3–11
listings, using separately trained folds. In a sparse catalog, most
near neighbors are different products and fewer repeated observations
can support a group. Precision is sensitive to the positive base rate.
The earlier number cannot be extrapolated to sparse inventories.

## Larger catalog stress test

We used real offers from the [WDC English corpus v2](https://webdatacommons.org/largescaleproductcorpus/v2/index.html).
Its identifier-derived clusters are proxy labels. We read the first
400,000 records, excluded repeated listing IDs, missing titles, null
cluster IDs and training title matches, and kept groups with 1–5 observed
offers. We sampled 95% singleton products and 5% groups of 2–5 using
seed 42. Prevalence is controlled, not an estimate of retail prevalence.
The large corpus is a prefix sample, with possible noise and domain
overlap. In the 100,000-product sample, 855 distinct title strings span
multiple cluster IDs and 2,023 multi-offer clusters contain only one
distinct title. Treat quality scores here as a stress test.

We kept the 32-neighbor context and scored the union of each card's
first five neighbors to bound cost. Scores use six CPU workers for
SpecEq extraction, 16,384-pair batches and five CatBoost models. Reused
catalog IDF and the graph are computed once. Each size is a single
wall-clock run, not an isolated microbenchmark. Sampling, loading raw
data, training and metric calculation are excluded. Index time includes
the graph, IDF and candidate generation. Scoring includes worker startup
and model loading. Grouping uses threshold 0.80. Memory is the sampled
sum of process-tree RSS during evaluation (200 ms intervals), so shared
pages may be counted more than once.

| Products | Cards | Candidates | Index s | Score s | Group s | Total s | Peak MiB | P | R | F1 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 1,065 | 3,858 | 0.14 | 1.18 | 0.002 | 1.32 | 882 | 37.50% | 38.82% | 38.15% |
| 10,000 | 10,670 | 40,391 | 2.13 | 7.74 | 0.026 | 9.90 | 1,262 | 23.95% | 31.39% | 27.17% |
| 100,000 | 107,010 | 405,744 | 111.41 | 81.10 | 0.602 | 193.11 | 2,815 | 23.40% | 24.66% | 24.01% |

At the largest size, retrieval found 8,168 of 9,867 reference pairs.
The sparse dot products for the index accounted for much of the cost
of candidate generation. Dense overlaps can still lead to quadratic
work despite the bounded number of scored pairs. Average linkage
took about 0.3% of the measured time at the middle threshold.

| Threshold | Precision | Recall | F1 | False singleton merges | Exact groups / 5,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.60 | 12.56% | 47.44% | 19.87% | 36,933 / 95,000 | 1,768 |
| 0.80 | 23.40% | 24.66% | 24.01% | 10,452 / 95,000 | 1,170 |
| 0.90 | 34.12% | 7.79% | 12.69% | 2,105 / 95,000 | 394 |

At 0.80 grouping reduced false links from 11,659 to 7,963, losing 131
true links. The current model needs a no-match decision trained and
calibrated on realistic candidate pools before unattended merging.

## Reproduce

Use the [WDC environment and generated cards](wdc.md#reproduce) with
`psutil==7.1.3`. Keep corpus data and model artifacts outside Git.
The large run reads a byte range of a gzip file. The script verifies
the partial archive hash and stops after the required records.

```sh
curl -fL --range 0-134217727 'https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/v2/offers_corpus_english_v2.json.gz' -o DATA/v2sample.gz
python -m benchmarks.ml.wdc_sparse DATA fit
for rate in 0.80 0.90 0.95 0.99; do
  python -m benchmarks.ml.wdc_sparse DATA test --single "$rate" --k 32 --runs 5
done
for size in 1000 10000 100000; do
  python -m benchmarks.ml.wdc_sparse DATA v2 --size "$size" --single 0.95 --k 5
done
```

Each JSON line reports one catalog. Pool TP, FP and FN before recomputing
precision, recall and F1. Divide the sum of `wrong` by the sum of `singles`
for singleton error rates.

## Sparse retraining and no-match

The original training and validation rows share the same 500 products.
For this experiment we shuffled those product IDs with seed 42, then
reserved 350 for training and 150 for calibration and threshold selection.
The 500 test products are disjoint from both. The fixed feature schema
is inherited from the earlier experiment. The graph, catalog frequencies
and candidate pairs are rebuilt separately for each draw.

We trained two five-seed CatBoost ensembles on 21 catalogs with 90%, 95%
or 99% singletons. Duplicate groups contain two or occasionally three
listings. Of 152,775 candidate observations, 601 were positive. These are
repeated draws, not 152,775 independent pairs. Both ensembles see all
candidates, including easy negatives. The second doubles the weight of
the nearest lexical competitors of singleton cards, including ties
(5,234 negative observations). This replaces the earlier pair-split
mining rule for these new models. The singleton indicator is used
only for sampling, weights and supervision.

### Decisions

- A logistic model on the ensemble logit estimates pair match probability.
- A second logistic model predicts `no_match` per card from the strongest
  logit, runner-up probability and score gap. It rejects a card at 0.5
  or higher, removing its edges before average linkage. An isolated card
  is always rejected. The decision function takes scores, indices and
  catalog size only.
- On 24 calibration draws we scanned thresholds for maximum pooled F1
  subject to at most 1% singleton errors. Both ensembles selected 0.60.
  Fitting the calibration and selecting a cutoff use the same calibration
  data. The error budget is a target, not a guarantee.
- A follow-up sensitivity check capped total probability mass using a
  fixed reference of 95 singleton products and five pairs per 105 cards.
  It only reduces odds, preserving pair order. This heuristic has a
  separate cutoff of 0.20. It assumes two-card groups and may be too
  conservative when larger groups are common.

### Controlled results

The old model uses its previous 0.80 cutoff. The new pipeline includes
hard-negative weighting, both logistic models, the 0.60 validation
cutoff and average linkage. Each row pools the same five test draws.

| Singletons | Old F1 | New P | New R | New F1 | Old singleton error | New singleton error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 90% | 41.76% | 55.00% | 39.60% | 46.05% | 16.44% | 5.42% |
| 95% | 28.37% | 35.04% | 32.80% | 33.88% | 16.04% | 4.72% |
| 99% | 8.00% | 5.95% | 20.00% | 9.17% | 16.69% | 5.62% |

At 95%, false links dropped from 238 to 76 and true links from 60
to 41. The new pipeline misgrouped 112 of 2,375 singleton occurrences.
Without the extra weight, F1 was 33.62% and singleton error was 4.29%.
At the 0.60 threshold removing the no-match gate did not change results.
At 0.50 it reduced false links from 116 to 112 while losing one true link.
The raw hard-negative model at 0.50 reached 23.46% F1 and 1.94%
singleton error. The old model at 0.90 already reached 32.76% F1 and
5.43% singleton error. Much of the gain depends on the operating point.

Mean candidate Brier score at 95% was 0.02724 for the original model and
0.00207 after sparse retraining with hard negatives. Platt calibration
worsened it to 0.00299. The probability cap gave 0.00204, but only
26.67% grouping F1 at its selected cutoff. Lower Brier scores are better.
The 150-product calibration catalogs did not represent the deployment
score distribution sufficiently well.

### Transfer to 107,010 WDC v2 offers

Same 405,744 top-five candidate pairs and proxy labels as the stress test.
No fitting on v2. The large catalog uses a smaller candidate budget than
the controlled runs. It is not a separate human-labeled gold standard.

| Variant | P | R | F1 | Singleton error |
| --- | ---: | ---: | ---: | ---: |
| Previous model, 0.80 | 23.40% | 24.66% | 24.01% | 11.00% |
| Sparse training, raw 0.50 | 50.01% | 47.28% | 48.60% | 4.20% |
| Sparse + hard negatives, raw 0.50 | 54.53% | 48.27% | 51.21% | 3.27% |
| Hard negatives + calibration + no-match, 0.60 | 41.56% | 53.70% | 46.86% | 7.21% |
| Hard negatives + probability cap + no-match, 0.20 | 59.41% | 38.41% | 46.66% | 1.99% |

At 0.50 on calibrated pair scores, no-match reduced false links from
10,014 to 9,809 and true links from 5,547 to 5,535. At 0.60 it was
redundant. Sparse training was the largest improvement. Keep the
calibrators experimental and validate on a representative target
catalog before enabling automatic merges.

### Reproduce

Run the earlier sparse setup and keep the original model and columns.
Use an ignored local DATA folder. The feature cache contains catalog
indices and cluster IDs and is for offline evaluation only.

```sh
python -m benchmarks.ml.wdc_no_match DATA prepare
python -m benchmarks.ml.wdc_no_match DATA train
python -m benchmarks.ml.wdc_no_match DATA test
python -m benchmarks.ml.wdc_no_match DATA cache-large
python -m benchmarks.ml.wdc_no_match DATA large
```

## Contextual calibration and soft rejection

Keep the five HNM ×2 models, top-five retrieval and Average Linkage fixed.
Draw three WDC v2 catalogs of 15,000 products each with 95% singleton
products. Exclude cluster IDs and case-folded titles already sampled in
the original 100,000-product stress test or an earlier draw. Fit on the
first draw, select thresholds on the second and evaluate on the third.
For each method maximize precision over cutoffs 0.01 through 0.90 in
steps of 0.01, requiring validation recall at least three percentage
points above raw CatBoost at 0.50. This buffer cannot guarantee transfer.

Platt scaling uses the raw logit alone. The contextual logistic model
also uses text, numbers, codes, brand, conflicts and the best competing
score at each endpoint. It can change candidate order. A separate
logistic model estimates singleton probability from the top two scores,
their gap and evidence for the strongest proposal. Isolated nodes
always abstain. Let support be one minus the larger endpoint singleton
probability. Bounded caps the contextual score at support. Soft multiplies
it by the square root of support. Both are decision scores without a
calibration guarantee.

### Previously seen stress catalog

107,010 cards and 405,744 candidates. Precision, recall and F1 count
pairs after grouping. Wrong counts singleton cards merged into groups.
Brier and log loss use retrieved pairs before grouping, lower is better.

| Method | Cut | P % | R % | F1 % | Wrong | Brier | Log loss |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw | .50 | 54.53 | 48.27 | 51.21 | 3103 | .02528 | .09872 |
| Platt | .31 | 47.08 | 51.53 | 49.20 | 4885 | .02434 | .09399 |
| Context | .73 | 67.70 | 52.98 | 59.44 | 2394 | .01842 | .07118 |
| Bounded | .65 | 66.33 | 51.60 | 58.04 | 2362 | .01714 | .06568 |
| Soft | .61 | 67.60 | 52.08 | 58.84 | 2260 | .01523 | .05869 |

Context raised candidate average precision from .331 to .612.
The separate card model scored .06592 Brier. Soft still merged 2.38%
of singletons, above the 1% target.

### Transfer checks

On the third draw (16,077 cards), raw P/R/F1 was 95.40/53.80/68.80%.
Context reached 96.45/58.14/72.55% with 33 false pairs versus 40 and
896 true pairs versus 829. Pair Brier fell from .01105 to .00786.
WDC v2 clusters are proxy labels. Sequential exclusions and fewer
competitors may make this draw easier than the large catalog.

On five WDC Products draws of 500 products at 95% singletons, context
at .73 raised precision from 38.89% to 50.00% but recall fell from
16.80% to 9.60%. Refitting on 24 small calibration draws and selecting
on other listings of the same calibration products gave 25.40% precision
and 38.40% recall. Keep raw scores as the small-catalog baseline.
These cutoffs are experimental and specific to the candidate distribution.

After the sparse training and cache steps above, run the following locally.

```sh
python -m benchmarks.ml.wdc_calibration DATA prepare
python -m benchmarks.ml.wdc_calibration DATA select
python -m benchmarks.ml.wdc_calibration DATA final
python -m benchmarks.ml.wdc_calibration DATA small
```

## Second-round hard negative mining

Audit all 2,494 false pairs from the contextual model at .73 after
Average Linkage. Of these, 1,074 had different case-folded titles, 464
had matching titles but different descriptions, 10 differed only in
brand and 946 matched on all three input fields. Among true positives,
3,712 also matched on all three. WDC cluster IDs can disagree even when
the visible fields are identical. Treat these as proxy errors.
Only 70 false pairs had an explicit SpecEq conflict and 32 fell below
the individual cutoff but joined via linkage.

Continue the same cluster and title exclusions for seeds 404 and 405.
The mining catalog has 90,000 products including 750 duplicate groups
(91,072 cards). Keep the original models frozen. Train a second stage
on all 348,795 top-five candidates, including 1,466 positives.
Use original features, frozen score and logit, competing scores and
counts of strong or title-equivalent neighbors. Double the weight of
916 negative candidates scoring at least .73 under the contextual
model and give 3,689 negatives in [.30, .73) weight 1.5.
Compare against uniform weights with the same three seeds, 100 trees
per seed and depth five. Also test equal blends with the contextual
score. Select each threshold on the original selection draw to maximize
precision subject to matching or exceeding contextual recall (56.60%).

| Model | Cut | 107,010 cards P/R % | 16,077 cards P/R % | 3,200 cards P/R % |
|---|---:|---:|---:|---:|
| Context | .73 | 67.70 / 52.98 | 96.45 / 58.14 | 96.75 / 55.60 |
| Uniform | .34 | 73.57 / 57.10 | 99.10 / 57.37 | 100 / 54.10 |
| Uniform blend | .50 | 71.81 / 56.95 | 98.35 / 58.08 | 96.77 / 55.97 |
| Second HNM | .20 | 71.41 / 58.53 | 98.95 / 61.00 | 100 / 60.07 |
| Second HNM blend | .48 | 71.79 / 56.63 | 98.35 / 58.14 | 96.86 / 57.46 |

On the large catalog second HNM removed 1,200 existing false pairs
and introduced 1,018 others, leaving 2,312. True pairs rose from
5,227 to 5,775, F1 from 59.44% to 64.33% and wrongly grouped singleton
cards fell from 2,394 to 1,609. Uniform training achieved higher large
catalog precision but lost recall on both smaller catalogs. The .20
cutoff is specific to the weighted score and is not a calibrated probability.

Only the 3,200-card draw was unseen in earlier experiments. It contains
3,000 products and 150 duplicate groups. Second HNM predicted 161 correct
pairs with zero false positives there, compared with just five false
positives at baseline. This is limited evidence for precision transfer.

After the calibration setup, run the following locally.

```sh
python -m benchmarks.ml.wdc_residual DATA prepare
python -m benchmarks.ml.wdc_residual DATA audit
python -m benchmarks.ml.wdc_residual DATA select
python -m benchmarks.ml.wdc_residual DATA final
```

## Ambiguous pairs and adaptive thresholds

Within each draw, mark a case-folded (title, brand, description)
signature as ambiguous when it spans multiple WDC IDs. Exclude all
within-signature pairs for those signatures, including positives.
Identical fields alone do not prove a label error. Keep source data,
first-stage models, mining teacher, retrieval and graphs intact.
Exclude 107 negatives and one positive from second-stage HNM training.
For evaluation, mask after clustering and remove all masked gold pairs
from the recall denominator, including unretrieved pairs (460 of 9,867
gold pairs in total on the large draw). Labels never enter threshold
features.

Of the 1,018 newly introduced false pairs, 31 were ambiguous. Among
the remaining 987, 896 had matching title trigrams. Of those 896,
311 had an unshared code and 38 had a specification conflict (these
counts may overlap).

Halve the score before Average Linkage when title trigram similarity
is at least .99999 and either signal is present. For individual edges
this doubles the cutoff from .19 to .38. Select the base cutoff per
policy on the selection draw (.02 to .50 by .01), maximizing precision
at or above the original HNM's filtered recall at .20.

| Large catalog, filtered evaluation | P % | R % | F1 % | TP | FP |
|---|---:|---:|---:|---:|---:|
| Original HNM .20 | 79.74 | 60.03 | 68.49 | 5647 | 1435 |
| Clean HNM .20 | 83.13 | 60.44 | 69.99 | 5686 | 1154 |
| Clean HNM .19 | 82.65 | 60.70 | 69.99 | 5710 | 1199 |
| Clean HNM + variant .19 | 84.73 | 60.66 | 70.70 | 5706 | 1028 |
| Clean HNM + rival .14 | 82.45 | 61.23 | 70.27 | 5760 | 1226 |
| Clean HNM + conflict .19 | 83.05 | 60.42 | 69.95 | 5684 | 1160 |
| Clean HNM + weak context .14 | 80.01 | 61.44 | 69.51 | 5780 | 1444 |

On the full large draw, original vs clean + variant P/R was
71.41/58.53% vs 74.79/59.14% (2,312 vs 1,967 false pairs).
On 16,077 cards the filtered variant reached 99.27/61.65%.
On 3,200 cards precision stayed at 100% but recall declined from
60.07% to 55.22% (161 to 148 true pairs), also seen with clean
fixed .19. All draws have now been inspected. This is exploratory,
with few selection errors and no independent confirmation.

After the residual benchmark setup, run the following locally.

```sh
python -m benchmarks.ml.wdc_adaptive DATA cache
python -m benchmarks.ml.wdc_adaptive DATA audit
python -m benchmarks.ml.wdc_adaptive DATA run
```

## Small-catalog recall recovery

On the 3,200-card draw, the original HNM yielded 161 true pairs.
Retraining after label cleanup at the same .20 cutoff yielded 147.
Moving to .19 restored one, and the variant penalty left the count at
148. Compared with original HNM, 17 pairs across eight products were
lost and four gained. None of the 17 received the variant penalty.
Fifteen had matching description token sets. This isolates the change
to retraining on this draw. It does not establish a general size effect.

For at most 5,000 cards, double the linkage score (cap at one) for
different title trigrams with no explicit conflict when either rule holds.

- Description token sets match and either numeric sets match or word coverage is complete.
- Numeric sets match and a shared code has at least five characters.

This corresponds to a .095 individual cutoff instead of .19. Larger
graphs use the unchanged variant scores. The 5,000 boundary is an
experimental guard. Intermediate sizes near it remain untested.

| Cards or product blocks | Precision before / after % | Recall before / after % |
|---|---:|---:|
| 3,200 cards | 100 / 100 | 55.22 / 60.45 |
| 15 × 1,000 products, selection | 100 / 100 | 54.72 / 57.95 |
| 5 × 3,000 products, selection | 100 / 100 | 55.26 / 58.42 |
| 15 × 1,000 products, fresh | 100 / 100 | 55.42 / 57.75 |
| 5 × 3,000 products, fresh | 100 / 100 | 57.43 / 59.38 |
| 16,077 cards | 99.27 / 99.27 | 61.65 / 61.65 |
| 107,010 cards | 84.73 / 84.73 | 60.66 / 60.66 |

Of the 14 additional true pairs on 3,200 cards, nine restore old matches
and five are new. Lowering the threshold for all pairs yielded 175 true
and three false pairs versus 162 and zero with selective recovery.
The rule was developed on inspected WDC proxy labels. Partition rows
pool counts within each partitioning, rebuilding retrieval and features
from scratch. They reuse products across sizes and are sensitivity
checks. They do not constitute independent holdouts.

After the adaptive benchmark, run the following locally.

```sh
python -m benchmarks.ml.wdc_small_recall DATA prepare
python -m benchmarks.ml.wdc_small_recall DATA report
```

## Independent size and density check

Freeze the cleaned HNM and recovery evidence. Use previously unused
records 400,001 through 750,000 of the same WDC v2 archive. Exclude
listing IDs, cluster IDs and case-folded titles seen in the first
400,000 rows, plus WDC Products training titles. This tests unseen
products within a single source with identifier-derived proxy labels.

Build two series of six disjoint catalogs (83,002 cards total), with
2,500, 4,500, 5,001, 5,500, 8,000 and 16,000 cards. For each, sample
one two-card duplicate group per 25 cards, rounded to the nearest
group. Sample singletons randomly in one series and concentrate common
two-word title prefixes in the other. Rebuild retrieval for the 4,999
and 5,000 prefixes of each 5,001 draw as a separate boundary check.
Exclude both prefixes from pooled metrics.

Only eligible edges receive a score multiplier of 1 + f before
Average Linkage, capped at one. Use the existing .19 cutoff. The step
sets f to one through 5,000 cards and zero above. Smooth size fades
from one at 3,000 to zero at 10,000. Density is the share of all cards
with at least two candidate neighbors at title trigram similarity
of .50 or greater. Its factor fades from one at 5% to zero at 20%.
Both ramps use (1-t)²(1+2t) for normalized, clipped t. Combined
multiplies the factors. The endpoints are experimental.

| Policy | TP | FP | Precision % | Recall % | F1 % |
|---|---:|---:|---:|---:|---:|
| Step at 5,000 | 1781 | 36 | 98.019 | 53.661 | 69.354 |
| Smooth size | 1797 | 37 | 97.983 | 54.143 | 69.746 |
| Density | 1819 | 39 | 97.901 | 54.806 | 70.272 |
| Combined | 1795 | 37 | 97.980 | 54.083 | 69.695 |

Micro totals use the same ambiguity mask as earlier (3,319 gold pairs).
Without masking, step vs smooth size P/R is 96.690/53.675% vs
96.667/54.157%. The dense series accounts for 34 of 36 baseline
false positives. Measured density ranges from 1.92% to 6.11% for
random and 7.64% to 21.14% for concentrated draws.

Adding a single unrelated card at 5,001 removed six true pairs and
one false pair in the random draw and four true pairs in the dense
draw under the step. All three continuous policies kept both pair
sets intact. No changes occurred at 4,999 to 5,000. Smooth size
and combined retain exactly the original scores above 10,000 cards.
On the earlier 107,010-card stress test all four gave 5,706 TP and
1,028 FP. Smooth size is the simplest conservative candidate.
Density alone favors recall. Combined offered no advantage over size
in these draws. With just two series and few errors the precision
differences remain uncertain.

After the adaptive setup, run the following locally.

```sh
python -m benchmarks.ml.wdc_density DATA prepare
python -m benchmarks.ml.wdc_density DATA report
```

## Per-card density

Keep the same candidate graph, HNM scores and ambiguity mask. For each
edge count other neighbors with title trigram similarity at least .50
at either endpoint and take the larger count r. Local recovery uses
1/(1+r) instead of the catalog factor g. The adaptive version takes the
larger of those two factors for eligible edges and scales every edge by
1 − .025 × (1 − g) × min(4, r) before recovery. This caps the penalty at
10% and keeps the original scores for sparse catalogs. All scores are
decision scores for Average Linkage.

| 12 previous draws | TP | FP | Precision % | Recall % |
|---|---:|---:|---:|---:|
| Global | 1819 | 39 | 97.901 | 54.806 |
| Local | 1832 | 39 | 97.916 | 55.197 |
| Local with stronger rival penalty | 1831 | 23 | 98.759 | 55.167 |
| Adaptive | 1834 | 34 | 98.180 | 55.258 |

These draws and the stress catalog informed rule development. On 107,010
cards local alone increased FP from 1,028 to 1,068. Penalizing stronger
rivals reduced TP from 5,706 to 5,692. Adaptive reached 5,723 TP and
1,011 FP (84.99% precision and 60.84% recall).

After fixing the rule, draw 5,000 and 20,000 cards from remaining WDC
records, excluding cluster IDs and case-folded titles from the earlier
density draws. Use 100 and 400 two-card groups respectively. Global
and adaptive both yielded 292 TP and 3 FP on 499 unmasked gold pairs
(98.98% precision, 58.52% recall). Without masking both yielded 293 TP
and 10 FP. There is no confirmed generalization gain yet.

Median milliseconds across nine alternating CPU runs after one warm-up
per policy. Total includes score adjustment, building the edge dictionary,
Average Linkage and collecting pairs. Both use cached features and model
outputs. Retrieval, extraction, inference and disk access are excluded.

| Cards | Candidate pairs | Global adjustment | Adaptive adjustment | Global total | Adaptive total |
|---|---:|---:|---:|---:|---:|
| 3,200 | 11,726 | 0.212 | 0.256 | 7.95 | 8.03 |
| 16,000 | 57,920 | 1.919 | 2.144 | 44.72 | 46.28 |
| 107,010 | 405,744 | 20.235 | 23.375 | 607.54 | 624.94 |

Large-catalog total interquartile ranges overlap (568–615 vs 600–634 ms).
After the density benchmark, run the following locally.

```sh
python -m benchmarks.ml.wdc_local DATA compare
python -m benchmarks.ml.wdc_local DATA check
python -m benchmarks.ml.wdc_local DATA prepare
python -m benchmarks.ml.wdc_local DATA test
python -m benchmarks.ml.wdc_local DATA bench
```

## Recall by stage

Keep adaptive per-card scores and the .19 cutoff. Count every unmasked
gold pair once. A retrieval miss is absent from the union of top-five
lists. A score rejection is retrieved, below cutoff and still missing
after linkage. A split is above cutoff but missing from final groups.
Recovered pairs are included in final TP. Average Linkage requires all
cross edges, so it cannot recover a missing candidate.

| Cards | Gold | Retrieval misses | Score rejections | Splits | Final TP | Recovered within TP |
|---|---:|---:|---:|---:|---:|---:|
| 107,010 | 9407 | 1473 | 2146 | 65 | 5723 | 22 |
| 83,002 across 12 draws | 3319 | 92 | 1393 | 0 | 1834 | 0 |
| 25,000 across two later draws | 499 | 19 | 188 | 0 | 292 | 0 |

On the stress catalog the score adjustments moved 40 true pairs above
cutoff and 27 below. Linkage removed 1,177 direct false positives and
added 31. The 12 draws had 773 positives below .01, so moving the
threshold slightly cannot recover most rejected positives.

### Exploratory recovery

Double the score for pairs with a shared code of at least five characters,
non-identical title trigrams and no explicit conflict when neither endpoint
has another proposal scoring at least .02. Separately test a linear penalty
up to 25% when a rival leads by .10 to .50. Counts are TP / FP.

| Cards | Adaptive | Penalty | Code bonus | Both |
|---|---:|---:|---:|---:|
| 107,010 | 5723 / 1011 | 5702 / 897 | 5773 / 1044 | 5752 / 930 |
| 83,002 | 1834 / 34 | 1834 / 25 | 1892 / 41 | 1892 / 32 |
| 25,000 | 292 / 3 | 292 / 3 | 296 / 5 | 296 / 5 |

All draws have been inspected. The last two draws lose precision under
the combined proposal, so keep the adaptive baseline. Next, mine low-scoring
true pairs for retraining with confusing variants of the same model.
Evaluate secondary retrieval by rare identifiers separately on large catalogs.

After preparing the per-card benchmark, run the following locally.

```sh
python -m benchmarks.ml.wdc_recall DATA
python -m benchmarks.ml.wdc_recall DATA --compare
```

## Hard positives and candidate expansion

Keep the first-stage model, HNM weights and ambiguity exclusions.
Double the training weight of the 520 of 1,465 positive candidates
scoring below .73 under the frozen contextual teacher on the mining
draw. Retrain the same three depth-five CatBoost models for 100 rounds
(23.6 seconds locally). On the selection draw choose the highest recall
at or above baseline precision, breaking ties by precision then cutoff.
The HPM cutoff was .24 for both graphs. Apply the previous mild rival
penalty after adaptive scoring, retaining that cutoff.

Extend the union of top-five neighbors with ranks 6–10 at cosine ≥ .65,
rare title codes (at least five characters including a digit, or eight
for numeric-only tokens), and exact case-folded descriptions of at
least 40 characters. Only join buckets of two to six cards. Recompute
competitor features on the expanded graph. Before Average Linkage drop
added edges below .48 entirely. Original candidates keep the .24 merge
threshold and can still supply weaker cross-edges to a group.

| Method | 107,010 P/R % | 83,002 P/R % | 25,000 P/R % |
|---|---:|---:|---:|
| Adaptive baseline | 84.99 / 60.84 | 98.18 / 55.26 | 98.98 / 58.52 |
| Expanded retrieval alone | 77.50 / 64.00 | 98.18 / 55.26 | 98.99 / 58.92 |
| HPM .24 | 85.20 / 61.67 | 98.16 / 56.16 | 99.02 / 60.92 |
| HPM .24 with rival penalty | 86.42 / 61.27 | 98.36 / 56.16 | 99.02 / 60.92 |
| Both with penalty, before gate | 82.56 / 64.41 | 98.37 / 56.22 | 99.03 / 61.32 |
| Both with penalty and .48 gate | 86.35 / 64.01 | 98.36 / 56.16 | 99.03 / 61.32 |

Use the same filtered gold pairs as the recall audit. Expanded retrieval
increased gold candidates from 7,934 to 8,413 on the stress catalog,
3,227 to 3,236 across the 12 density draws and 480 to 484 on the two
later draws. The gate was chosen after inspecting the stress results
and testing .24, .36, .48, .72 and 1.0. All results are exploratory.
The two smaller suites have few false positives. Confirm on new data
before treating precision preservation as a release criterion.

### CPU cost

| Cards | Added pairs | Baseline s | HPM + penalty s | Expanded with gate s | Extra retrieval + feature extraction s |
|---|---:|---:|---:|---:|---:|
| 5,000 | 95 | .211 | .212 | .204 | .178 |
| 16,000 | 1,361 | .611 | .575 | .573 | .592 |
| 107,010 | 19,330 | 3.776 | 3.773 | 3.971 | 6.077 |

The three scoring columns sum stage medians over three warm runs, from
cached pair features through first-stage inference, competitor features,
second-stage inference, adaptive scores and linkage. The last column is
a separate single pass on an existing neighbor index, including feature
assembly for extra pairs in a separate batch. Small time differences
may be noise. The original index and base feature extraction are excluded.

After the local-density benchmark run the following in order.

```sh
python -m benchmarks.ml.wdc_positive DATA fit
python -m benchmarks.ml.wdc_positive DATA prepare
python -m benchmarks.ml.wdc_positive DATA base
python -m benchmarks.ml.wdc_positive DATA extra
python -m benchmarks.ml.wdc_positive DATA strict
python -m benchmarks.ml.wdc_positive DATA bench
```

## Frozen threshold evaluation

Use HPM by default in the offline matcher. Keep the .24 merge threshold,
mild rival penalty and the .48 gate on added edges. Expansion is opt-in
via `--expand`. Build the complete candidate list before extracting
features. A single pass shares the catalog IDF, product graph and
per-card feature caches. Before Average Linkage remove nodes without a
qualifying edge, preserving every cross-edge between remaining nodes.

Use English WDC v2 rows 750,001 to 1,350,000. Exclude all IDs, clusters
and case-folded titles from the first 750,000 records and titles from
all WDC Products splits. Build four draws with disjoint clusters and
titles across draws. Select one multi-offer cluster of two to five
listings per 25 cards and fill remaining slots with singletons. The
crowded draw prioritizes frequent two-word title prefixes for singletons.
Freeze models and thresholds before evaluating these records. This is
a same-source holdout with identifier-derived labels. It has now been
evaluated and must not be reused as a new holdout.

| Method | TP | FP | Precision % | Recall % | F1 % |
|---|---:|---:|---:|---:|---:|
| Previous HNM .19 | 2739 | 82 | 97.09 | 57.17 | 71.96 |
| HPM and rival penalty | 2780 | 93 | 96.76 | 58.03 | 72.55 |
| HPM with expansion | 2788 | 93 | 96.77 | 58.19 | 72.68 |

Micro totals use the existing ambiguity exclusion (4,791 gold pairs).
Without masking, TP/FP were 2740/146, 2781/157 and 2789/157 on 4,792
gold pairs. The HPM pipeline improved recall but lost precision relative
to the previous model. Expansion alone added eight true pairs with no
net increase in false pairs. It raised retrieval from 4,608 to 4,620
gold pairs for 5,620 more candidates on top of 360,656.

| Cards | Added candidates | HPM TP/FP | Expanded TP/FP | Default s | Expanded s |
|---|---:|---:|---:|---:|---:|
| 5,000 | 32 | 141/0 | 141/0 | 4.20 | 4.03 |
| 20,000 | 528 | 552/5 | 554/5 | 18.90 | 18.32 |
| 20,000 crowded | 2260 | 586/20 | 588/20 | 17.70 | 17.50 |
| 50,000 | 2800 | 1501/68 | 1505/68 | 57.76 | 64.31 |

One wall-clock pass per mode, expanded first, six extraction workers
and two prediction threads. From raw cards through graph construction,
features, inference and final pairs, excluding data loading, model loading,
metric calculation and saving caches. Total 98.55 vs 104.17 s. Other
CPU workloads were active, so treat timing differences as approximate.

On the earlier 107,010-card stress graph, pruning reduced isolated
linkage time from 624.7 to 128.6 ms. Median of five timed passes after
one warm-up with cached scores. All 8,632 returned pairs and their order
matched before and after pruning. The 5,000 and 16,000-card checks
also matched exactly (12.4 to 1.9 ms and 89.1 to 7.5 ms respectively).

After the positive mining setup, fetch the next range of the same archive
and run the following. The two ranges are checked by SHA-256. Keep all
raw records and caches outside version control.

```sh
curl -fL --range 134217728-268435455 'https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/v2/offers_corpus_english_v2.json.gz' -o DATA/wdc-tail.part
python -m benchmarks.ml.wdc_fresh DATA prepare
python -m benchmarks.ml.wdc_fresh DATA run --expand
python -m benchmarks.ml.wdc_fresh DATA run
python -m benchmarks.ml.wdc_fresh DATA reference
python -m benchmarks.ml.wdc_fresh DATA bench
```

## Precision after hard positive mining

On the frozen top-five graphs for 95,000 cards, moving from HNM to
the HPM pipeline added 74 true pairs and lost 33. It introduced 20 false
pairs and removed nine. Sixteen of the 20 had matching description token
sets, including variants with different sizes, colors or part numbers.
The 50,000-card draw alone added 13 false pairs and removed one.
At the original .19 cutoff the HPM model produced 130 false pairs.
At .24 it produced 93, and the rival penalty left that count unchanged
while reducing true pairs from 2,794 to 2,780. These are aggregate counts
after grouping. WDC IDs remain proxy labels.

Test a score adjustment before Average Linkage without changing the model
or the .24 cutoff. Halve the score for matching nonempty description
token sets if either endpoint has another such match, title trigram
similarity is below .70 and the longest shared code has fewer than five
characters. Otherwise boost by 10% (cap at one) if the edge is the only
proposal scoring at least .02 at both ends and neither specification nor
context conflicts are present.

| Catalogs | HPM TP / FP | Adjusted TP / FP |
|---|---:|---:|
| 95,000 inspected cards | 2780 / 93 | 2785 / 83 |
| 107,010 stress cards | 5764 / 906 | 5746 / 897 |
| 83,002 density cards | 1864 / 31 | 1877 / 33 |
| 25,000 earlier cards | 304 / 3 | 306 / 3 |
| 25,000 new verification cards | 234 / 12 | 235 / 12 |

Several variants were tried on the inspected catalogs. On the 95,000
cards precision rose from 96.76% to 97.11% and recall from 58.03% to
58.13%. Without masking the counts changed from 2781/157 to 2786/147.
Freeze the adjustment for the verification draws using WDC v2 rows
1,350,001 through 1,500,000 and the previous exclusion rules.
There were 439 eligible multi-offer clusters, so use 150 groups for
10,000 random cards and 225 groups for 15,000 crowded cards. One more
true pair among 393 gold pairs and unchanged false positives provide
little evidence of a general precision gain. Keep the adjustment offline.
The default and expanded matcher are unchanged.

The incremental adjustment took about 4 ms on 405,744 cached candidates
(median of ten warm passes). This excludes inference and grouping.
After the frozen evaluation, run the following locally.

```sh
python -m benchmarks.ml.wdc_precision DATA audit
python -m benchmarks.ml.wdc_precision DATA verify
python -m benchmarks.ml.wdc_precision DATA compare
```
