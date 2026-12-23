# Multilingual search pools · v1

A small, synthetic regression benchmark for product search. These are original,
AI-authored queries, titles, initial ranks and relevance judgments, released
under the project's MIT license. The judgments were fixed before scoring.
They have not been independently reviewed. There are no production logs,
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

## Reproduce

From the repository root with SpecEq installed, run
`python benchmarks/relevance/evaluate.py`. No network or optional dependencies
are needed. Set `SPECEQ_DISABLE_NATIVE=1` to check the Python implementation.

**Lost** counts relevant items removed by a filter out of all relevant items.
**Removed** counts irrelevant items removed out of all irrelevant items.
Both use the full pools. **Recall@3** divides relevant items in the first
three positions by all relevant items in the same pool, then averages equally
over queries. The last two columns compare original ranking with standalone
`rerank()` on the same eight items, without filtering.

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
