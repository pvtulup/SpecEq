# Multilingual search pools

See [v2](v2/README.md) for a separate evaluation on 500 queries and 5,000 titles.

## Original pools · v1

A small, synthetic regression benchmark for product search. These are original,
AI-authored queries, titles, initial ranks and relevance judgments, released
under the project's MIT license. The judgments were fixed before scoring.
See the [blind LLM audit](#blind-llm-audit). There are no production logs,
customer data, external catalog records or model predictions in the labels.

Each UTF-8 CSV contains 12 queries with eight candidates apiece. Ten intents
are parallel across languages with the same candidate order and two are
specific to each language. Parallel examples are correlated. The overall
score describes these pools, not expected performance on live traffic.
For comparisons across languages use the ten shared intents only.

| Language | File | Additional intents |
| --- | --- | --- |
| English | [en.csv](en.csv) | Light bulbs, backpacks |
| Russian | [ru.csv](ru.csv) | Paper, winter tires |
| German | [de.csv](de.csv) | Kettles, bedding |
| Spanish | [es.csv](es.csv) | Milk, helmets |
| Polish | [pl.csv](pl.csv) | Tea, paint |

## Judgments

The filename and `intent` identify a pool. `rank` is the original one-based
position. Only `query` and the ordered `title` strings are passed to SpecEq.

- `relevant=1` means the listing meets the shopping request, including the
  kind of product. A stand for a monitor does not satisfy a monitor request.
- `relevant=0` means at least one requirement fails. `reason` gives one
  disqualifying attribute or reads `relevant` for positives.
- `catalog_fact` supplies synthetic information missing from the title for
  judging a listing. For example, a short charger title may omit its power.
  The evaluator never gives this information to the parser.
- Quantities are exact unless a query sets a lower bound. External drives
  use advertised decimal capacities (2 TB = 2000 GB). MicroSDXC belongs
  to the microSD family. For bottled water both pack size and volume per
  bottle matter. For paper the total number of sheets matters.

## Blind LLM audit

Before the wording corrections below, two isolated sessions of the same model rated the same 1,730 pairs using
the [review packets](#independent-review-protocol). Both grouped candidates by
query, with different candidate ordering. They had instructions to use only
the packets and their own files. The packets included catalog facts and
omitted source labels, ranks, reasons and SpecEq predictions. IDs and inputs
were checked before the votes were compared with the key.

| Sample | Pairs | Both yes | Both no | Either unclear | Agreement | Cohen’s κ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 480 | 185 | 295 | 0 | 100% | 1.00 |
| v2 | 1,250 | 435 | 815 | 0 | 100% | 1.00 |

In each of the five languages the two votes matched the source for all 96
v1 and 250 v2 pairs. All were decisive and included in κ. A third blind
session looked for ambiguity separately. It flagged Spanish v1 `shell`
rank 3 as unclear. In “Otter funda para Pixel 9 negro”, black could describe
the phone. Both primary reviewers interpreted it as the case color but noted
the ambiguity. The release clarifies the case color. Shared model biases and
repeated templates limit what agreement can establish. Independent human
review is still pending. The other 3,750 v2 pairs were outside this audit.

### Wording sensitivity

The 0.12.0 CSVs preserve the original labels and ranks. We moved
the Spanish color to “Otter funda negra para Pixel 9” and corrected Polish
towel adjectives in all 40 rows (niebieski, czerwony, czarny, biały).
Neither change moved aggregate metrics. Across Russian v2 we replaced
синая, синое and синые with синяя, синее and синие in all fields (43 rows).
Python and native runs gave the same v2 changes over 500 queries.

| Metric | Before edits | 0.12.0 |
| --- | ---: | ---: |
| Reranked Recall@3 | 72.5% | 72.9% |
| Safe relevant lost | 0/1,750 | 0/1,750 |
| Safe irrelevant removed | 2,616/3,250 | 2,622/3,250 |
| Strict relevant lost | 488/1,750 | 489/1,750 |

The extra strict loss was a 900 ml Delmo bottle with color missing from
its title. The corrected query made the color requirement recognizable.
These changes measure input sensitivity with fixed code.

## Independent review protocol

For a follow-up human review, freeze the source CSVs and
record their revision before distributing packets. From the repository root run
`python benchmarks/relevance/review.py ../SpecEq-0.12-review` with a new output
directory. Share only the appropriate language ZIP. Keep `PRIVATE-key.csv`
with the coordinator. The source labels are public, so blinding relies on
reviewers avoiding the repository until responses are locked.

The exporter uses the current wording. IDs are stable across the edits.
The sample includes all 480 v1 pairs and 1,250 of 5,000 v2 pairs. For each
language and category, the lowest fixed hash of the four v2 intent IDs selects
one complete pool. Selection is independent of labels and errors. Opaque row
IDs shuffle both versions together. Each language has 346 decisions.

1. Have two fluent reviewers per language independently complete the same
   packet. Neither should have designed the labels or tuned the rules.
2. Check IDs, inputs and completeness before joining answers. Report raw
   agreement and unclear counts by language and version. Report Cohen's kappa
   on jointly decisive pairs with the denominator when defined.
3. Have a third reviewer adjudicate disagreements and unclear cases before
   revealing the original labels. Then examine differences from the key,
   including shared errors and issues with supplied catalog facts. Expand
   recurring template issues to all related pools across languages.
4. Record decisions and corrections by source row, flag unresolved cases,
   and rerun both benchmarks with the same code before and after corrections.
   Report sample coverage separately from any targeted follow-up. Parallel
   templates are correlated. This audit cannot establish performance on
   unseen product families or live traffic.

## Reproduce

From the repository root with SpecEq installed, run
`python benchmarks/relevance/evaluate.py`. No network or optional dependencies
are needed. Set `SPECEQ_DISABLE_NATIVE=1` to check the Python implementation.

**Lost** counts relevant items removed by a filter out of all relevant items.
**Removed** counts irrelevant items removed out of all irrelevant items.
Both use the full pools. **Recall@3** divides relevant items in the first
three positions by all relevant items in the same pool, then averages equally
over queries. Each ranking column compares the original order with standalone
`rerank()` on the full pool, without filtering.

- Precision@3 counts relevant results in the first three slots divided by three.
- Recall@5 uses the same denominator as Recall@3 and a five-item cutoff.
- MRR averages the reciprocal of the first relevant rank across the full list.
- NDCG@5 weights each relevant result by `1 / log2(rank + 1)` with one-based
  ranks and divides by the best possible discounted gain in the first five.

All ranking scores are macro averages over queries, displayed as percentages.

## 0.12 development

Run `python benchmarks/relevance/evaluate.py --errors` to see each relevant
title removed by safe filtering and each irrelevant top-three listing.
The extra comparisons run only when generating this report.

| Version | Safe lost | Safe removed | Strict lost | Strict removed | Recall@3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.11.0 | 6/185 | 199/295 | 51/185 | 213/295 | 64.7% |
| 0.12 before product types | 0/185 | 235/295 | 50/185 | 252/295 | 75.8% |
| 0.12 with product types | 0/185 | 282/295 | 50/185 | 294/295 | 96.2% |
| 0.12 with coffee, lighting and litre fixes | 0/185 | 286/295 | 46/185 | 295/295 | 97.9% |

| Loss in 0.11 | Cause | Current decision |
| --- | --- | --- |
| Two German microSD cards | `ab 256 GB` was interpreted as exact capacity | 512 GB and 1 TB match the minimum |
| German and Polish notebooks | `Arbeitsspeicher` and `pamięci RAM` were read as storage | Unknown. RAM agrees, SSD capacity is missing |
| German kettle | 2200 W and 1700 ml produced spurious numeric model codes | Match after unit conversion |
| Russian paper | The rule compared one pack of 100 sheets with the requested 500 | Unknown. Five packs total 500 and the contextual rule only detects conflicts |

Resolving the six losses alone raised Recall@3 to 65.3%. More gains came
from recognizing incompatible specifications that previously tied with
relevant products. The ordering algorithm and CSV labels stayed unchanged.
Before the product type checks, 39 of 41 irrelevant top-three listings had
the type label. Thirty came from six cases repeated across five languages:
monitor mounts, cables, microSD adapters, empty oil containers, insoles and
desktop computers. All 39 now conflict. Across the entire pool the safe filter
removed 47 more irrelevant listings. Three irrelevant items remained in the top three.
Recognizing regular coffee in context, distinguishing warm and cool white
lighting and parsing Spanish litre labels resolved all three. Five pools
contain four relevant titles, so perfect Precision@3 gives 97.9% Recall@3.

Strict filtering still discards incomplete evidence, including a German
case with no color and an ambiguous Spanish `SSD portátil` listing.

These examples informed the rules. Results measure regression coverage on
the same pools and need confirmation on fresh data.

## SpecEq 0.8.0

| Language | Queries | Safe lost | Safe removed | Strict lost | Strict removed | Before @3 | After @3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| de | 12 | 4/37 | 38/59 | 12/37 | 40/59 | 46.5% | 57.6% |
| en | 12 | 1/37 | 38/59 | 9/37 | 41/59 | 46.5% | 63.2% |
| es | 12 | 1/37 | 35/59 | 12/37 | 41/59 | 46.5% | 62.5% |
| pl | 12 | 1/37 | 40/59 | 10/37 | 41/59 | 46.5% | 65.3% |
| ru | 12 | 1/37 | 42/59 | 11/37 | 44/59 | 43.7% | 65.3% |
| All | 60 | 8/185 | 193/295 | 54/185 | 207/295 | 46.0% | 62.8% |

The eight relevant items lost in safe mode include four notebooks with
incomplete or localized memory descriptions, two cards above the German
minimum capacity ("ab"), one kettle with equivalent power units and one
paper multipack. Strict mode also removes unknowns. Review these failure
modes before choosing a filter for a new catalog. The independently labeled
benchmark planned for 1.0 remains separate.
