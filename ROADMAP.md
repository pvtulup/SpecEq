# SpecCheck roadmap

**Current milestone · 0.2.0 · In development**
The goal is to catch incompatible products without rejecting candidates whose
titles leave a field unspecified. A checked item means implementation and
regression examples exist. Release and accuracy validation are separate steps.

## 0.2 · Understand shopping requirements

| Area | Implemented and tested | Next acceptance case |
| --- | --- | --- |
| Ranges | Inclusive intervals with shared or convertible units, including screen diagonals | Distinguish an operating range in a title from a list of variants |
| Limits | Inclusive and exclusive lower and upper bounds, words and symbols | Interpret postfix limits such as 16 GB+ |
| Alternatives | Two numeric choices for one field, including 512 GB or 1 TB | Three or more options and color alternatives |
| Accessories | Cases and screen protectors for selected iPhone, Galaxy S and Pixel models | Recognize multi-device compatibility lists |
| Exclusions | Explicit caffeine and sugar phrases plus negated condition, material or color | Distinguish no added sugar from sugar-free |
| Colors | Seven color labels including navy | Separate finish from color and support compound colors |
| Materials | Cotton, polyester, genuine and synthetic leather | Compare blend percentages |
| Condition | New, used and refurbished | Distinguish open-box items and grade labels |
| International sizes | Exact EU/US/UK labels and limited Nike adult US–EU shoe conversion | Add a second manufacturer with independently verified examples |
| Languages | Selected English, Russian, German, Spanish and Polish terms | Publish coverage by field and language, including missing-value tests |

See [requirement tests](tests/test_requirements.py) for executable examples.
Shoe conversion requires Nike in both strings, adult footwear context and one
unambiguous gender. The supported US ranges are 7–12 in the
[Nike men's chart](https://www.nike.com/size-fit/mens-footwear) and 6–11 in the
[Nike women's chart](https://www.nike.com/size-fit/womens-footwear), in half sizes.
Other cross-system cases return unknown when no independent conflict is found.

### Release checklist

- [x] Preserve source evidence and comparison operators in Python and JSON.
- [x] Test single and batch decisions on the same examples.
- [x] Exercise exact boundaries, contradictory bounds and ambiguous titles.
- [ ] Review new conflicts for screen diagonal, condition and color on independently labeled data.
- [ ] Confirm the supported Python and OS matrix in CI.
- [ ] Verify rights to distribute the adapted rules and license before making the code public.

## Planned milestones

| Target | User goal | Done when |
| --- | --- | --- |
| 0.3 | Adapt checks to a catalog | Register a custom field, units and tolerance without editing built-in rules. Invalid configurations report the field and error. |
| 0.4 | Compare two product cards and process tables | Symmetric card comparison passes order-reversal tests. Optional Pandas and Polars adapters preserve row order and missing values. |
| 0.5 | Generate hard negatives for training | A seeded generator changes one field, records the edit and verifies the intended conflict. |
| 1.0 | Evaluate and install a stable release | Publish an independent 5,000-pair benchmark with held-out product families, per-category precision, recall, F1, unknown rate and throughput. Ship a live demo, versioned docs and a verified PyPI package. |

## Baseline · 0.1

- [x] Python API, JSON CLI, CSV input, source evidence and ordered catalog rules.
- [x] Three mutually exclusive results for match, conflict and insufficient evidence.
- [x] Local wheel and source builds with no runtime dependencies.
