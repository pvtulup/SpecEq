# Changelog

## 0.2.0 (unreleased)

- Compare numeric ranges, boundaries and pairs of alternatives. Explicit query
  alternatives can now match a single title value.
- Include the comparison operator in extracted specifications and JSON.
- Recognize selected accessory models, exclusions, colors, materials, condition
  labels and shoe sizes. Add German, Spanish and Polish vocabulary.
- Document coverage, sizing sources and release criteria in [the roadmap](ROADMAP.md).

## 0.1.0 (baseline)

- Integrate 39 ordered catalog rules into single and batch comparisons.
- Expose `is_match`, `has_conflict` and `is_unknown` in Python and JSON in place of numeric flags and `compatible`.
- Compare explicit product attributes using English and Russian aliases.
- Explain matches, conflicts and missing evidence for each requested field.
- Stream comparisons through a Python iterator or a UTF-8 CSV command.
