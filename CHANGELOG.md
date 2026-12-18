# Changelog

## 0.1.0 (unreleased)

- Integrate 39 ordered catalog rules into single and batch comparisons.
- Expose `is_match`, `has_conflict` and `is_unknown` in Python and JSON in place of numeric flags and `compatible`.
- Compare explicit product attributes using English and Russian aliases.
- Explain matches, conflicts and missing evidence for each requested field.
- Stream comparisons through a Python iterator or a UTF-8 CSV command.
