# Working with labeled data

[SpecEq](../README.md) · [All guides](README.md) · [Audit](#review-binary-labels) · [Mine](#mine-hard-negatives-from-a-catalog) · [Generate](#generate-synthetic-hard-negatives)

## Dataset audit and negative mining

These functions use the same
directional checks as `compare()`. All three accept `parser=`, `ignore=`,
`tolerance=` and `required=`.

### Review binary labels

Pass triples of query, title and relevance label. Use integer 1 or `True`
for relevant, 0 or `False` for irrelevant. Convert CSV label strings to
integers first. The iterator yields only rows that need review.

```python
from speceq import audit

rows = [
    ("DDR4", "DDR5", 1),
    ("SSD 1TB", "SSD 1000GB", 0),
    ("SSD 1TB", "SSD", 1),
]
issues = list(audit(rows))
assert [(i.index, i.result.status) for i in issues] == [(0, "conflict"), (1, "match")]
assert issues[0].result.conflicts[0].attribute == "ddr"
```

A positive with a conflict or a negative with matching requirements is
flagged. A match can leave other reasons for irrelevance, so review the
evidence before changing labels. Unknown results are skipped. Each
`AuditIssue` retains the zero-based row index, query, title, boolean label
and full `Result`. Repeated queries are grouped within blocks of up to
256 rows. Input order and duplicates are preserved.

For pandas, pass `df[["query", "title", "label"]].itertuples(index=False, name=None)`.
For Polars, pass `df.select("query", "title", "label").iter_rows()`.

### Find contradictory labels and summarize a dataset

Enable `check_duplicates` to catch the same query and title labeled both
ways, even when SpecEq cannot decide whether they match.

```python
from dataclasses import asdict
from speceq import AuditSummary, audit

rows = [
    ("SSD 1TB", "SSD", 1),  # missing capacity
    ("DDR4", "DDR5", 1),  # positive with a conflict
    ("SSD 1TB", "SSD", 0),  # contradicts row 0
    ("coffee 1 kg", "coffee 1000 g", 0),  # negative with matching specs
]
summary = AuditSummary()
for issue in audit(rows, check_duplicates=True, summary=summary):
    if issue.conflicts_with is not None:
        print("Review both rows", issue.conflicts_with, issue.index)

assert asdict(summary) == {
    "total": 4,
    "flagged": 3,
    "unknown": 2,
    "positive_conflicts": 1,
    "negative_matches": 1,
    "contradictory_pairs": 1,
    "conflicts_by_attribute": {"ddr": 1},
}
```

Counters update as you consume the iterator. Use a fresh summary per dataset.
`flagged` counts each reported row once even when both reasons apply.
The attribute breakdown counts conflicting checks on positive rows, so one
row can contribute to multiple fields.

Duplicate tracking is off by default to keep memory bounded. Enabling it
stores one entry per distinct, exact `(query, title)` pair for the duration
of the scan. The first opposite label points to the first occurrence via
`conflicts_with`. Further repeats still undergo the ordinary label check.

### Mine hard negatives from a catalog

```python
from speceq import mine_negatives

titles = ["SSD 256 GB black", "SSD 512 GB black", "SSD 512 GB white", "SSD black"]
negatives = mine_negatives("SSD 256 GB black", titles, limit=5)
assert [n.index for n in negatives] == [1]
assert negatives[0].result.conflicts[0].attribute == "storage"
```

Candidates must share a product word with the query after removing its
recognized specifications. A query containing only a capacity or color
returns no candidates. Each selected title has one reported conflict and
no unknown checks. Rules may stop at the first conflict, so other differences
can still exist.

`mine_negatives()` returns up to `limit` (default 10) distinct original titles.
Each `Negative` includes the zero-based index, title, similarity and full
`Result`. Similarity is the Jaccard overlap of the two sets of case-folded
words and numbers, with letters and digits split into separate tokens.
Use `min_similarity` to set an inclusive threshold from 0 to 1 (default 0).
Ties favor earlier rows. The scan keeps one candidate block and the top
results in memory. Use `python benchmarks/datasets.py` to compare repeated
and unique query workloads.

### Generate synthetic hard negatives

Start with a single product title. Each candidate changes one explicit
characteristic and preserves the rest of the text.

```python
from speceq import generate_negatives

title = "iPhone 15 Pro 128GB Black"
variants = generate_negatives(title, seed=7, limit=2)
for variant in variants:
    change = variant.result.conflicts[0]
    print(variant.attribute, change.expected[0].source, change.actual[0].source)

# Restrict edits to complete source fragments from your own catalog.
only_storage = generate_negatives(title, replacements={"storage": ["256GB"]})
assert only_storage[0].title == "iPhone 15 Pro 256GB Black"
```

The default limit is three per title. The same title, integer `seed`
(default 0) and options reproduce the same choices regardless of input order.
The generator tries different fields first. Built-in alternatives cover
storage, RAM, mass, volume, count, power, battery capacity, frequency,
diagonal, grade and common English and Russian terms for color, condition,
material, sugar and caffeine. Numeric substitutions keep
the original unit spelling. In a memory pair such as `8/256 GB`, only the
second number can change.

Supply `replacements` to replace the defaults entirely, including for fields
defined with `Parser(attributes=...)`. Each value is an ordered sequence of
strings including the units where applicable. Equivalent values such as
`1 TB` and `1000 GB` cannot produce a negative.

Every variant is parsed again. The recognized fields must stay the same,
exactly one normalized value must change and only that check may conflict.
Every other active check must match. Ambiguous values, ranges and edits
that also change a pack total are skipped. The result can be shorter than
`limit` or empty. A synthetic example may describe a configuration
that the manufacturer has never sold.

### Prepare training pairs

Start with reviewed positives for a query. Mine from the training split,
then exclude known positives and selected titles when generating examples.
Both functions accept `exclude` as exact title strings. Use a set for
repeated calls. Excluded titles do not consume the limit.

```python
from speceq import generate_negatives, mine_negatives

query = "SSD 256 GB black"
positives = {query, "SSD 256GB black"}
catalog = [query, "SSD 512 GB black", "SSD 256 GB white", "SSD 512 GB black with case"]
mined = mine_negatives(query, catalog, min_similarity=0.5, exclude=positives)
synthetic = generate_negatives(
    query,
    seed=7,
    exclude=positives | {n.title for n in mined},
    replacements={"storage": ["512 GB", "1 TB"]},
)
training = [(query, title, 1) for title in sorted(positives)]
training += [(query, n.title, 0) for n in mined + synthetic]
assert [n.title for n in synthetic] == ["SSD 1 TB black"]
assert len(training) == 5
```

Here the query is itself a complete product title. For shorter search
queries, compare each generated title against the actual query before
assigning a label. A change to an unrequested field can still be relevant.
