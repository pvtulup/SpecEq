# SpecEq comparison quality

[5,000 UTF-8 pairs](pairs.csv) · [0.9.0 development baseline](baseline.md) · [generator](generate.py)

This benchmark tests query-directed specification checks, including incomplete
titles. It does not evaluate product identity or search relevance. All examples
come from new, hand-written multilingual vocabulary tables and deterministic
templates. No catalog imports, workplace data, external services or SpecEq
predictions are used for labeling.

See the separate [blind LLM review of 300 attribute pairs](attributes.md) for
diagonals, colors and product condition and the [150-pair follow-up](attributes.md#fresh-generalization-check).
They have separate labels and a shared scorer.

The [1.0 evaluation](1.0.md) records the first and only holdout run
for this candidate. Keep these families out of future tuning if comparing
to the frozen score. Use a new set for a new independent assessment.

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
  languages. Use the 4,000 development pairs for rule changes. The 1.0
  evaluation used `--split holdout` (1,000 pairs). `--split all` pools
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

## 0.10 development update

The same 4,000 development pairs guided the changes to condition phrases,
materials and piece counts. No holdout examples were scored. No additional
errors appeared on this split. Perfect scores on some template groups do
not imply complete coverage.

| Metric | 0.9.0 | Updated rules |
| --- | ---: | ---: |
| Correct decisions | 3,787 | 3,929 |
| Macro F1 | 94.38% | 98.02% |
| Conflict precision | 96.54% | 97.76% |
| Conflict recall | 92.50% | 98.00% |
| Predicted unknown | 888 | 821 |
| Conflicts accepted as matches | 53 | 0 |
| Condition conflicts detected | 191/240 | 240/240 |
| Material conflicts detected | 65/80 | 80/80 |
| Count conflicts detected | 56/80 | 80/80 |

Of the 71 remaining errors, 33 concern computers, 32 mobile capacities
and six displays. The computer cases account for 30 of 36 false conflicts.

### Timing check for condition, material and pack changes

Windows x64, CPython 3.13.5, four workers, same native extension and two
processes alternating scans. Each cell shows the two session medians in
milliseconds, reversing process startup order in the second session.
The first four methods use the 1,000-title performance catalog and 150
cold scans per session. Development scoring uses 20 scans per session,
including check formatting. Four warmups precede each measurement.

| Method | Before | Updated rules |
| --- | ---: | ---: |
| parse_many | 6.47 / 6.36 | 6.37 / 6.32 |
| compare_many | 6.23 / 5.27 | 6.29 / 5.26 |
| filter_results | 6.45 / 5.10 | 5.74 / 5.07 |
| rerank | 5.84 / 5.04 | 6.07 / 5.02 |
| Development scoring | 315.64 / 321.67 | 307.53 / 307.85 |

Search timings varied between sessions. The first rerank run took about
4% longer, while the second was nearly unchanged. These measurements do
not establish a general speedup or a consistent slowdown.

### Computers and displays

Binding each capacity label once and excluding refresh rates from diagonal
guesses resolved all 33 computer and six display errors. Development accuracy
rose from 3,929 to 3,968 correct decisions out of 4,000. Macro F1 rose from
98.02% to 99.01%. The remaining 32 disagreements concern ambiguous mobile
capacities. The separate search pools lost six relevant items in safe mode,
down from eight. Standalone Recall@3 stayed at 62.8%.

### Portable storage

The last 32 development errors were abstentions on 32 GB versus 64 GB
or more. The new heuristic treats 32 GB as storage when both titles
indicate the same portable family (phone, tablet, e-reader or music player)
and neither includes conflicting family, computer or RAM hints. Explicit
RAM labels still identify RAM. Smaller unlabelled capacities retain the
existing ambiguity check. Contextual rules can still find other conflicts.

The change brought development accuracy from 99.2% to 100%. CI checks
these 4,000 decisions against the unchanged CSV and reports failing IDs.
This development step excluded the 1,000 reserved pairs. A new catalog can use different
capacity conventions, so review false conflicts before deploying a filter.

## Domain probes

Run `python benchmarks/quality/domains.py` to print the decisions and
checks for 14 additional examples. These are exploratory cases outside both
scored splits. Each pair differs on one requested property. A match here can
mean that only the shared property was recognized.

The interface and apparel update catches six previously missed differences:
IPS versus OLED, NVMe versus SATA, PCIe generation, clothing size, Wi-Fi
generation and HDMI version. On the separate 60 search pools, mean Recall@3
rose from 62.8% to 64.2%. Both filters removed four additional irrelevant
items without increasing relevant losses. Development accuracy stayed at
99.2%. These checks informed development and do not estimate general accuracy.

In 0.11, explicit fields now catch lens aperture, bolt thread,
appliance energy class and lamp base differences. The first three previously
returned unknown or match. The lamp example previously relied on a generic
model code. Paint sheen differences now produce a finish conflict. Coffee form can still go unchecked.
See [specialized fields](../../docs/comparison.md#specialized-product-fields)
and `tests/test_domains.py` for additional multilingual examples.
