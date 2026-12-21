# Coverage and follow-up cases

See the [project roadmap in the README](README.md#roadmap) for milestone status and release goals.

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
| Condition | New, used, refurbished, like new, open box and Grade A/B/C | Review seller-specific grading systems |
| International sizes | Exact EU/US/UK labels and limited Nike adult US–EU shoe conversion | Add a second manufacturer with independently verified examples |
| Languages | Selected English, Russian, German, Spanish and Polish terms | Publish coverage by field and language, including missing-value tests |

See [requirement tests](tests/test_requirements.py) for executable examples.
Shoe conversion requires Nike in both strings, adult footwear context and one
unambiguous gender. The supported US ranges are 7–12 in the
[Nike men's chart](https://www.nike.com/size-fit/mens-footwear) and 6–11 in the
[Nike women's chart](https://www.nike.com/size-fit/womens-footwear), in half sizes.
Other cross-system cases return unknown when no independent conflict is found.
