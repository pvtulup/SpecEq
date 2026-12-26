# Multilingual search pools · v2

These 500 synthetic queries and 5,000 distinct titles were created separately
from [v1](../README.md) and frozen before their first evaluation. No queries
or titles overlap v1 ignoring case. The five CSVs are original AI-authored
examples under MIT. No production data, public catalog feeds or predictions
were used to assign labels. A [blind LLM audit](../README.md#blind-llm-audit) covered 1,250 pairs.
There has been no independent human review.

## Design

Each language has 25 categories with four queries per category. The five
files share category templates. Values, wording, units, missing fields and
candidate order vary. Categories include 3D printing supplies, appliances,
network hardware, groceries, sports gear, cookware and textiles.

Each query specifies two properties. The first is exact unless an inclusive
minimum or maximum is given. The second is exact, including connector,
protection rating, material and speed. Equivalent units count as equal.
Every pool has ten shuffled candidates, with two to five positives. Initial
rank is synthetic and provides a random-order baseline. It does not simulate
the relevance scores of a production search engine.

One positive and one negative per query omit a property from the title.
The CSV column `catalog_fact` records this information for reviewers.
Only the query and title strings enter SpecEq. The `amount` label denotes
a mismatch on the first property, including dimensions and sizes.
`multiple` means both properties disagree. Other negative labels name
the failing second property. A title alone may be insufficient to decide.

## 0.12.0 results

After [wording corrections](../README.md#wording-sensitivity) in 83 v2 rows,
reranking reached 80.1% Precision@3, 72.9% Recall@3, 95.6% Recall@5, 94.1% MRR
and 91.4% NDCG@5. Safe filtering kept all 1,750 positives and removed 2,622
of 3,250 negatives. Strict mode lost 489 positives and removed 3,036 negatives.
The development runs below used the earlier wording.

## First evaluation · 0.12 development

Run `python benchmarks/relevance/evaluate.py --dataset v2` from the repository
root. Append `--errors` for individual cases. See [metric definitions](../README.md#reproduce).
The two datasets have different task difficulty and candidate distributions.
Compare each ranking to its own initial order.

Dataset v2 · original → reranked

| Language | Queries | Safe lost | Safe removed | Strict lost | Strict removed | Precision@3 | Recall@3 | Recall@5 | MRR | NDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| de | 100 | 2/350 | 405/650 | 149/350 | 574/650 | 36.7% → 66.3% | 32.5% → 60.1% | 51.8% → 85.1% | 58.1% → 83.3% | 44.7% → 78.2% |
| en | 100 | 4/350 | 406/650 | 144/350 | 581/650 | 38.0% → 64.3% | 33.0% → 58.5% | 50.8% → 83.7% | 62.4% → 84.8% | 46.3% → 77.9% |
| es | 100 | 22/350 | 391/650 | 151/350 | 572/650 | 36.0% → 62.7% | 31.5% → 56.4% | 50.5% → 78.5% | 54.8% → 80.1% | 43.1% → 72.7% |
| pl | 100 | 22/350 | 397/650 | 170/350 | 590/650 | 33.7% → 63.7% | 29.4% → 57.1% | 49.2% → 80.9% | 54.7% → 81.0% | 42.3% → 74.4% |
| ru | 100 | 4/350 | 396/650 | 161/350 | 583/650 | 35.0% → 61.7% | 29.6% → 55.2% | 48.2% → 83.2% | 57.6% → 80.3% | 42.4% → 75.1% |
| All | 500 | 54/1750 | 1995/3250 | 775/1750 | 2900/3250 | 35.9% → 63.7% | 31.2% → 57.4% | 50.1% → 82.3% | 57.5% → 81.9% | 43.8% → 75.7% |

Of 54 safe losses, 41 involved upper bounds expressed as Spanish
`como máximo` or Polish `maksymalnie`, 12 involved staple counts and
one involved a frying pan listed in millimetres instead of centimetres.
The observed results are a baseline for future regression tests.

## Local timing

Windows, native release build, four workers. Median elapsed milliseconds
for all 500 queries (12 alternating runs per revision). Each cold pass
followed a parse cache clear. The warm pass immediately repeated it.
These measurements exclude CSV loading, scoring and interpreter startup.

| Method | Before final three fixes, cold / warm | After, cold / warm |
| --- | ---: | ---: |
| `filter_results` | 126.9 / 23.5 | 125.2 / 22.5 |
| `rerank` | 127.1 / 23.6 | 125.0 / 22.4 |

Small differences can be noise. Performance depends on batch size and hardware.

## After reviewing v2 · 0.12 development

The rules now recognize Spanish and Polish upper bounds, count limits,
linear sizes, materials and network specifications. This second evaluation
uses the same CSVs as the first. Treat these numbers as regression results
because the examples informed the changes.

| Metric | Initial order | First rerank | Updated rerank |
| --- | ---: | ---: | ---: |
| Precision@3 | 35.9% | 63.7% | 74.0% |
| Recall@3 | 31.2% | 57.4% | 67.2% |
| Recall@5 | 50.1% | 82.3% | 92.2% |
| MRR | 57.5% | 81.9% | 89.2% |
| NDCG@5 | 43.8% | 75.7% | 86.3% |

Safe filtering retained all 1,750 positives and removed 2,433 of 3,250
negatives. Strict filtering lost 512 positives and removed 2,922 negatives.
Mean Recall@3 rose from 37.7% to 78.7% for switches and from 17.6% to
71.7% for pans. IP cameras stayed at 30.4%. Flour, power supplies and dog
food lost 1.2–2.1 percentage points despite fewer relevant items being
filtered out. Each category contains only 20 queries.

In a separate paired timing run using the method above, cold reranking
went from 125.0 to 133.2 ms and repeat reranking from 23.3 to 12.8 ms.
Safe filtering went from 125.1 to 133.3 ms cold and 23.2 to 12.9 ms warm.
Repeated queries reuse cached evidence for built-in units.

## IP cameras and secondary requirements · 0.12 development

Correctly accepting smaller quantities under an upper bound exposed three
missing requirements. A 750 g rice flour listing tied with corn flour,
500 g beef food tied with salmon food, and a 550 W ATX supply tied with
SFX listings. The original order broke these ties. An explicit mismatch
now conflicts and missing evidence remains unknown. The ordering algorithm
and CSVs are unchanged.

| Category (20 queries each) | Recall@3 before | Recall@3 after |
| --- | ---: | ---: |
| IP cameras | 30.4% | 82.1% |
| Flour | 49.7% | 80.4% |
| Power supplies | 60.6% | 77.1% |
| Dog food | 45.0% | 80.4% |

Across 500 queries, Precision@3 reached 79.7%, Recall@3 72.5%, Recall@5
95.4%, MRR 93.7% and NDCG@5 91.1%. No query lost relevant top-three
positions relative to the preceding revision. Safe filtering kept all
1,750 positives and removed 2,616 of 3,250 negatives. Strict mode lost
488 positives and removed 3,031 negatives. These are regression results
on the same synthetic examples used to improve the rules.

In a paired native run on these pools, reranking changed from 147.0 to
154.8 ms cold and from 15.7 to 15.3 ms warm. Safe filtering changed from
147.0 to 153.6 ms cold and from 16.1 to 15.4 ms warm. Compare revisions
within each run because absolute timings vary with system load.

## Native query preparation · 0.12 development

Run `python benchmarks/relevance/evaluate.py --dataset v2 --timing` to
measure the installed version. Cold runs clear the parse caches after
one-time initialization. The repeat uses the same queries and titles.
Times below are medians in milliseconds for all 500 queries on Windows,
with four workers and 12 alternating measurements per revision.

| Method | Cold before | Cold after | Repeat before | Repeat after |
| --- | ---: | ---: | ---: | ---: |
| `filter_results` | 148.2 | 90.9 | 14.2 | 13.6 |
| `rerank` | 147.5 | 91.3 | 14.2 | 13.4 |

Rust now prepares supported queries using its existing title parser.
This benefits many short searches. With a single query over 1,000 titles,
the time spent preparing the query is small and the gain was inconsistent.
The change preserved the comparison results, rankings and both filter modes
on v1 and v2, including a separate run using each title as a query against
its own pool (59,320 pairs in total). These comparisons check implementation
parity and do not provide independent validation of the labels.
