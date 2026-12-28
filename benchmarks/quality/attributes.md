# Blind LLM review of diagonal, color and condition

[Reviewed examples and votes](attributes.csv) · [Scoring script](attributes.py)

This is a synthetic challenge set for rule development. It contains 60 shopping
queries with five titles each, 20 pairs per field and language. The languages
are English, Russian, German, Spanish and Polish. The author wrote these
examples separately from the original quality corpus. Neither the review
nor its scorer uses the reserved 1,000 pairs.

## Protocol

Two isolated sessions of the same language model received only the ID,
language, field, query, title and instructions. One read shuffled rows and
the other grouped titles by query. Neither received SpecEq output, code or
the other votes. A third blind session judged only disagreements.
We recorded votes and fixed the majority labels before running the library.

- Judge only the requested field of the main item. Use match for explicit
  or unambiguously equivalent evidence, conflict for clear incompatibility,
  and unknown for ambiguity, missing evidence or a component alone.
- Diagonals are exact unless a query gives an inclusive bound. One inch
  equals 2.54 cm. Broad colors include shades. Specific shades require
  evidence. The main color takes priority over accents.
- New, like new, used, refurbished and open box are distinct catalog grades.

Initial agreement was 295/300 (98.3%, Cohen’s κ 0.974). All five disagreements
concerned whether the housing color establishes a lamp's main color. The
majority chose unknown for IDs 22, 36, 62, 67 and 102. Excluding them gives
191/295 correct (64.7%). Shade grouping and the role of housing color
deserve human review. Shared model biases and parallel wording limit the
independence of these judgments. This is not human-validated merchant data.

## SpecEq 0.13.0 baseline

| Requested field | Correct | Conflicts detected | False conflicts | False matches | Unnecessary unknowns |
| --- | ---: | ---: | ---: | ---: | ---: |
| Diagonal | 74/100 | 27/38 | 2 | 1 | 23 |
| Color | 54/100 | 15/29 | 5 | 13 | 28 |
| Condition | 64/100 | 27/36 | 2 | 8 | 26 |
| Total | 192/300 | 69/103 | 9 | 22 | 77 |

| Expected / predicted | Match | Conflict | Unknown |
| --- | ---: | ---: | ---: |
| Match | 73 | 5 | 43 |
| Conflict | 0 | 69 | 34 |
| Unknown | 22 | 4 | 50 |

Conflict precision was 69/78 (88.5%) and recall was 69/103 (67.0%).
Five valid matches would be lost and 34 conflicts would pass a safe filter.
All 22 false matches lacked decisive evidence under the review protocol.
The selected cases deliberately stress ambiguous wording and uncommon forms.
These percentages do not estimate traffic-wide accuracy.

### Where to investigate first

1. **Attribution.** A new battery does not establish a new camera (173).
   Red lining does not establish red shoes (81). In 29, a new cable triggers
   a condition conflict with like-new headphones. In 262, “never used”
   triggers a used-condition conflict with a new camera.
2. **Diagonal context.** The field check abstains on IDs 60 and 73. Other
   rules then reject a 23.8-inch monitor with a 60.452 cm diagonal
   (`explicit_tv_diagonal`) and a 23 W monitor (`measure`). Support
   centimeter conversion only with screen context. Polish diagonal cases
   account for 13 errors. Check `cale`, `cala`, hyphenated units and bounds.
3. **Vocabulary and direction.** German condition examples account for
   13 errors, including inflected forms such as `neues` and `gebrauchte`.
   Broad blue versus navy requires a directional decision (13, 40, 94).
   Review this convention before changing symmetric product comparisons.

## Development results after component attribution

The same 300 LLM-reviewed pairs informed rule development. These scores
measure regression on that set. Independent human validation remains open.

| Correct decisions | 0.13.0 | With component rules |
| --- | ---: | ---: |
| Color | 54/100 | 77/100 |
| Condition | 64/100 | 73/100 |
| Diagonal | 74/100 | 74/100 |
| All | 192/300 | 224/300 |

False matches fell from 22 to 1 and false conflicts from 9 to 7.
Python and Rust agreed on all 300 serialized comparison results.

## Vocabulary and screen-size follow-up

After expanding the multilingual vocabulary and handling screen units and
shade specificity, both the complete decision and the requested field
agree with all 300 majority labels (100 per field). All 103 conflicts
were detected. Compared with the component rules, this resolves 26
diagonal, 23 color and 27 condition errors. The labels were unchanged.
These examples guided the fixes, so the result measures coverage of
known cases and cannot estimate accuracy on unseen titles.

## Fresh generalization check

A separate LLM session authored [150 new pairs](attributes_fresh.csv)
without the code, earlier examples or predictions. Two other isolated
sessions received independently shuffled copies with the same field-level
instructions. Both voted identically on all 150 rows. The labels were
saved before scoring. The sessions use the same model, and similar examples
across languages can share errors. No human labels were collected.
There are ten pairs per field and language and no repeated query-title
pairs from the original 300. The following table records the first run,
before any tuning on this set.

| Correct decisions | Component rules only | Expanded vocabulary and screen rules |
| --- | ---: | ---: |
| Diagonal | 28/50 | 38/50 |
| Color | 18/50 | 22/50 |
| Condition | 21/50 | 26/50 |
| All | 67/150 | 86/150 |

Full decisions include contextual rules. On the named field alone, 85/150
were correct. In 26 cases the requested check was absent. The full decision
detected 24/56 conflicts, with two false conflicts, ten false matches and
52 unnecessary unknowns. Python and the native backend agreed on serialized
comparisons. The throughput changes left all 450 decisions unchanged.

The main gaps on that run were unrecognized colors (only 1/16 color conflicts detected),
light versus dark shades, and attributes of components such as a replacement
battery or keyboard keys. Descriptions of wear, compact inch notation and
offers with multiple screens also need work. These are deliberately varied
synthetic cases. The scores do not estimate accuracy on merchant traffic.

## Development results after expanding colors and component rules

The 150 examples above now serve as regression cases. We used their errors
to extend the vocabulary and refine attribution. The original LLM votes
are unchanged. Rerunning the scorer gives the following full decisions.

| Field | Before | After |
| --- | ---: | ---: |
| Color | 22/50 | 49/50 |
| Condition | 26/50 | 33/50 |
| Diagonal | 38/50 | 38/50 |
| All | 86/150 | 120/150 |

False matches fell from ten to zero. Two false conflicts and 28 unnecessary
unknowns remain. Of 16 color conflicts, 15 are detected. In the remaining
case, the German title describes white metal legs on a desk labeled
`natur`. The legs are correctly excluded and the main color remains unknown.
The earlier 300 pairs still pass. Neither score measures generalization
after these changes.

## Development results after expanding condition and wear

The condition rules resolve the remaining 17 condition decisions on the
150-pair follow-up. This brings condition to 50/50 and overall decisions
to 137/150 (91.3%). There are 12 unnecessary unknowns, one false conflict
and no false matches. Twelve errors concern diagonals and one concerns
color. The earlier 300 decisions remain correct. Both sets informed rule
development. This is regression coverage on synthetic LLM labels.

## Development results after screen and finish fixes

The follow-up improved from 137/150 to 150/150. Twelve corrections
concern screen sizes, including six bundles. The last color correction
distinguishes a natural-finish desk from its white legs. Both engines
agree with the decision and field labels on all 150 follow-up pairs
and the earlier 300 pairs. Both synthetic sets informed these changes.
These scores measure regression coverage against LLM labels.

## Reproduce

Run from the repository root with the desired SpecEq version installed.

```console
python benchmarks/quality/attributes.py
python benchmarks/quality/attributes.py --errors > errors.csv
python benchmarks/quality/attributes.py --fresh
```

The first table scores the complete `compare()` decision. The second uses
only the named check, counting an absent check as unknown (40 absent in
0.13.0). The CSV includes both statuses and all check names. The baseline
was independently run with acceleration enabled and disabled on Windows
CPython 3.13. Scalar evidence and batch evidence agreed for all pairs
when repeating each five-title pool seven times to exercise native batches.
