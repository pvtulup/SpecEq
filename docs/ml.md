# Finding duplicate listings with CatBoost

SpecEq 1.1 adds an experimental CPU matcher for one catalog. It returns
candidate duplicate pairs for review. Ordinary parsing, comparison,
filtering and search ranking keep using the rule engine.

## Installation

Run `python -m pip install speceq` on CPython 3.10–3.14 on Windows x64,
macOS, or glibc Linux x64 and ARM64. These native wheels install CatBoost,
NumPy and scikit-learn. Alpine and Windows ARM64 lack matching CatBoost
wheels. Use the rule engine there. For a source checkout with compatible
dependencies, install `python -m pip install ".[ml]"`.

The eight CPU models and column schema ship inside the package. Inference
requires no GPU or network. SpecEq trained the models using WDC Products
and WDC Product Data Corpus v2. Their dataset pages do not explicitly
address redistribution of trained weights. The package excludes the source
listings. See the [model notice](../src/speceq/_ml/data/NOTICE.txt).

## API

```python
from speceq.ml import match_catalog

cards = [
    {"title": "Canon EOS R6 Mark II", "brand": "Canon"},
    {"title": "Canon EOS R6 Mark II", "brand": "Canon"},
    "Sony A7 IV",
]
for i, j in match_catalog(cards):
    print(i, j)  # 0 1
```

`match_catalog(cards, *, expand=False, workers=1)` consumes the iterable
once and returns a list of zero-based index pairs. A group of three
duplicates produces all three pairs. No returned pair means the matcher
found insufficient evidence. It does not establish a conflict.

- Pass strings or mappings with a nonempty string `title`. Optional
  `brand` and `description` accept strings or `None`. Other mapping
  fields are ignored. Use [compare_products](api.md) separately for
  authoritative identifiers, explicit attributes and rule evidence.
- Set `expand=True` to try additional candidates with rare codes, matching
  descriptions or high title similarity beyond the first five neighbors.
  Extra edges require a score of at least 0.48 before grouping.
- `workers` controls feature extraction processes. Start with one.
  For larger catalogs, test more workers in a script guarded by
  `if __name__ == "__main__":`. CatBoost prediction uses two CPU threads.
  The matcher materializes the catalog and candidate matrices in memory.
  Splitting a catalog changes the available neighbors and can change results.

## Model and limitations

Five first-stage CatBoost classifiers score specification, text, code,
term rarity, graph and competitor evidence. Three second-stage models
use additional neighborhood features. Training emphasizes hard negatives
and hard positives. Inference uses local and catalog density, a rival
penalty and Average Linkage at 0.24. Scores guide grouping and are not
calibrated probabilities. A missing edge prevents an average-linkage
merge. Large groups with tied titles can exceed the candidate window.

Training used [WDC Products](https://webdatacommons.org/largescaleproductcorpus/wdc-products/)
and a separate mining draw from the [WDC English v2 corpus](https://webdatacommons.org/largescaleproductcorpus/v2/index.html).
The packaged files correspond to `reject_hard_0..4` and `positive_0..2`
from the [training experiments](../benchmarks/ml/sparse.md#hard-positives-and-candidate-expansion).
Training and evaluation scripts remain in the repository.

On [95,000 previously unseen English listings](../benchmarks/ml/sparse.md#frozen-threshold-evaluation),
default HPM reached 96.76% precision and 58.03% recall. Expansion reached
96.77% and 58.19%. These are pooled results on identifier-derived labels
after excluding ambiguous pairs. They describe the benchmark and do not
establish accuracy on other languages, seller-specific identifiers or
other catalog distributions. Verify suggestions before merging records.
The later experimental template adjustment remains disabled.
