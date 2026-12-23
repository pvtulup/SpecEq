# SpecEq comparison quality

[5,000 UTF-8 pairs](pairs.csv) · [0.9.0 development baseline](baseline.md) · [generator](generate.py)

This benchmark tests query-directed specification checks, including incomplete
titles. It does not evaluate product identity or search relevance. All examples
come from new, hand-written multilingual vocabulary tables and deterministic
templates. No catalog imports, workplace data, external services or SpecEq
predictions are used for labeling.

## Reproduce

From the repository root with the desired SpecEq version installed:

```console
python benchmarks/quality/evaluate.py
python benchmarks/quality/evaluate.py --errors errors.csv --timing
```

The first command prints Markdown and runs in the package CI job. The second
also exports each incorrect decision with its ID, expected and predicted
status, and check names and outcomes. Run it in a fresh process for timing.
Throughput counts five-title batches, including initial rule setup and evidence
formatting, excluding file I/O and report generation. Use the separate
[performance suite](../performance.md) for controlled timing.

## Design

- 1,000 queries, five distinct offers each. Each query has two matches, two
  single-field conflicts and one case with a missing requested field.
- 1,000 pairs per query language (English, Russian, German, Spanish, Polish).
  Each query has one translated offer. Language tags describe the selected
  vocabulary, even when a term is identical across languages.
- 500 pairs per category, five named product families per category. Four
  families enter development and the fifth enters the holdout across all
  languages. Use the 4,000 development pairs for rule changes. Reserve
  `--split holdout` (1,000 pairs) for final evaluation. `--split all` pools
  both partitions and should not be used for tuning.
- The holdout shares templates, values and unit conventions with development.
  It is public and tests transfer to different family names. It cannot
  establish accuracy on unseen merchant data. Independent review is pending.
- The generator assigns canonical facts before formatting. It varies field
  order, case, punctuation, unit conversions, decimal separators, pack syntax
  and language. Run `python benchmarks/quality/generate.py` to rebuild the
  checked-in CSV. Keep the corpus fixed when comparing releases.

## Label contract

`query` and `title` are the only inputs passed to SpecEq. `fields` lists the
requested dimensions. `changed` names the differing or missing dimension
and is empty for matches. IDs, family names and metadata are for auditing.

A differing requested value yields `conflict`. Otherwise any absent
requirement yields `unknown`. All remaining cases are `match`. Extra
attributes in an offer are allowed. Storage is decimal, volume in a pack
is per container, and condition labels are distinct catalog grades.
Unqualified mobile capacities are intended as storage. This last convention
can be ambiguous in actual product titles.

Each cell in the confusion matrix counts pairs, with expected labels in rows.
Precision, recall and F1 use one class against the other two. Macro scores
average the three class scores equally, using zero for an undefined ratio.
Unknown rate is the share predicted unknown, including correct abstentions.
Changed-field recall counts any conflict decision on a single-change pair.
Inspect the checks before attributing a correct decision to a specific rule.

## Findings on 0.9.0

The installed Windows CPython 3.13 wheel and its Python fallback produced
the same development decisions and error reports. Of 213 errors:

- **53 conflicts accepted as matches.** 49 involved condition, including
  `wie neu`, `como nuevo` and `jak nowy` versus new (see `de-3013`).
  Four involved materials. In `es-8032` white matched but the difference
  between genuine and synthetic leather went unchecked.
- **53 false conflicts.** Computers accounted for 30, including 21 true
  matches and nine incomplete titles. Check RAM and SSD attribution and
  generic model-code detection. In `en-2002` RAM matches but a generic
  code conflict rejects the offer. Displays account for six more, including
  `Игровой монитор 42″ 75Hz` versus `Игровой монитор | 75Hz | 42″`.
- **105 unnecessary abstentions** under the label contract. Drinks account
  for 50. Check count aliases such as `Stück`, `uds` and `szt` (`de-6012`).
  All 32 mobile misses involve 32 GB versus a larger capacity (`en-0001`).
  SpecEq deliberately treats small unlabeled capacities cautiously because
  they can describe RAM. Review these examples before changing that policy.
- **Two incomplete titles accepted as matches**, both in apparel.

Review condition phrases and material recognition first to reduce confident
false matches. Then investigate computer false conflicts and pack counts.
Perfect scores on some template groups do not imply complete coverage.
