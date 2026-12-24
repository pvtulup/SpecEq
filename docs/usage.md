# Installation, DataFrames and CLI

[SpecEq](../README.md) · [All guides](README.md) · [Installation](#installation) · [Pandas and Polars](#pandas-and-polars) · [Command line](#command-line)

## Installation

Install [SpecEq from PyPI](https://pypi.org/project/speceq/) with Python 3.10 or later.

```bash
python -m pip install speceq
```

The same command installs a wheel with Rust acceleration
on supported platforms. No compiler, separate package or code changes are
needed. See [Rust acceleration](development.md#rust-acceleration) for the build targets.

For [DataFrame support](#pandas-and-polars), choose the command for your setup.

| Integration | Install from PyPI |
| --- | --- |
| pandas | `python -m pip install "speceq[pandas]"` |
| Polars | `python -m pip install "speceq[polars]"` |
| Both | `python -m pip install "speceq[pandas,polars]"` |

Verify the installation and list the available commands.

```bash
python -m speceq --help
```

## Pandas and Polars

[Install the optional integration](#installation) for the library you use.

Both functions accept eager DataFrames from either library. Use
`compare_dataframe` for directional search and `compare_product_dataframe`
for symmetric comparisons. Each returns a new frame of the same type,
preserving row order, source columns and the pandas index.

```python
import pandas as pd
from speceq.integrations import compare_dataframe

df = pd.DataFrame(
    {
        "search_query": ["1 kg", "1 kg", "1 kg"],
        "product_name": ["1000 g", "500 g", None],
    }
)
out = compare_dataframe(df, query="search_query", title="product_name")
assert out["status"].tolist() == ["match", "conflict", "unknown"]
```

```python
import polars as pl
from speceq.integrations import compare_product_dataframe

cards = pl.DataFrame(
    {
        "catalog": ["SSD 1 TB", "Galaxy S23"],
        "supplier": ["HDD 1 TB", "Samsung Galaxy S23"],
    }
)
out = compare_product_dataframe(cards, left="catalog", right="supplier", prefix="spec_")
assert out["spec_status"].to_list() == ["conflict", "match"]
assert out["spec_relation"].to_list() == ["unrelated", "same"]
```

Both adapters add `status`, `is_match`, `has_conflict`, `is_unknown` and
`reason`. Product comparisons also add `relation`, `relation_reason` and
`differences` (comma-separated names, empty for no conflicts).
Reasons list conflicting or unresolved fields, or
`insufficient_evidence` when nothing was recognized. Matches have a null reason.
Blank, null or non-string inputs give `unknown` with `missing_input`. Use
`prefix=` to avoid overwriting existing names. The adapters evaluate aligned
rows in Python, caching up to 256 repeated pairs per call. They do not generate
a Cartesian product or require conversion between DataFrame libraries.

Both adapters accept `parser=` to reuse a configured parser across all rows.
Supply tolerances in the parser's base units.

```python
import pandas as pd
from speceq import Parser
from speceq.integrations import compare_product_dataframe

parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"kPa": 0.01}}})
df = pd.DataFrame({"left": ["8 bar"], "right": ["790 kPa"]})
out = compare_product_dataframe(df, parser=parser, tolerance={"pressure": 0.1})
assert out["status"].tolist() == ["match"]
```

## Command line

```console
speceq compare "6 x 500 ml" "3 x 1 L"
speceq products "SSD 1 TB" "HDD 1 TB"
speceq products "Monitor 23.8 inch Black" "Monitor 24 inch White" --ignore color --tolerance diagonal=0.2 --required diagonal
speceq normalize "Айфон15про 256гб"
speceq parse "Samsung Galaxy S24 8/256 GB"
speceq batch examples/pairs.csv
```

`normalize` prints plain text. `parse`, `compare` and `products` print JSON.
Batch mode reads UTF-8 CSV with a header
containing `query,title` and streams one JSON object per row with the CSV line
number. A conflict is a valid result. Input errors exit with code 2.
Earlier rows may already have been written when a malformed row is encountered.
