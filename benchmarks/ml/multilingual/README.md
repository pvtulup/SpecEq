# Multilingual search benchmark · 40,000 pairs

[Download the UTF-8 CSV](pairs.csv) or [run the experiment](evaluate.py).
This is a synthetic query-to-offer relevance task. It does not measure
whether two listings identify the same SKU. The generator uses original
templates and no company data, existing evaluation pools or SpecEq predictions.

## Data and annotation

Each of 4,000 queries has ten shuffled candidates. English, Russian, German,
Spanish and Polish each contribute 800 queries. In 8,839 pairs the generator
uses different locales for query and title. Units, brands and codes may be
shared. Each query specifies a product type and two attributes, sometimes
also a brand or SKU. Offers may add a brand, omit a requirement or contradict
one requirement. The CSV contains 40 product types in 20 families.

| Label | Count | Evidence in the offer |
| --- | ---: | --- |
| yes | 12,055 | All requirements explicitly supported, including equivalent units |
| no | 19,887 | At least one contradiction, even if another field is missing |
| unsure | 8,058 | Insufficient evidence and no contradiction |

Two isolated LLM agents wrote separate annotators using [literal matching](label_a.py)
and a [token trie](label_b.py). Both saw only shuffled IDs, queries, titles
and a shared alias dictionary. They agreed on every pair. The [assembler](assemble.py)
takes their consensus and checks it against the generator's hidden design.
A third LLM agent directly read [200 pairs](review.csv), one per query language
and product type, without the dictionary or labels. Agreement was 200/200,
including four rechecked after unit and translation edits. Join votes on `id`.

This is programmatic supervision with a small blind LLM audit. No human
annotations were collected. Shared vocabulary can hide shared mistakes.
Sibling types are exclusive within the benchmark even where real categories
overlap. Search fragments can have irregular grammar or implausible brand
combinations. Repeated templates, constrained omissions and single-field
changes make surface similarity unusually informative.

## Protocol

Families were assigned before scoring. Translations and related types stay
together. No exact normalized query or offer crosses a split.

| Split | Pairs | Families |
| --- | ---: | --- |
| Train | 24,000 | audio, heat, paper, soap, charge, fabrics, display, pet, storage, light, clothes, computer |
| Development | 8,000 | drinks, cables, kitchen, graphics |
| Test | 8,000 | mobile, food, garden, laptops |

Only numeric SpecEq features from query and title enter CatBoost. The model
never sees row IDs, pool IDs, family, languages, split or rank. The vectorizer
fits on training rows. Both experiments use three classes, 120 iterations,
depth 5, learning rate 0.08 and seed 11. Accuracy includes all three classes,
mapping rule matches to yes, conflicts to no and unknowns to unsure. This
is a stricter target than finding compatible specifications. Recall@3 averages
the fraction of yes offers retrieved per query. Ties keep input rank.
Some queries have four relevant offers.

## Results on 800 unseen queries

| Method | Three-class accuracy | Recall@3 |
| --- | ---: | ---: |
| Stable SpecEq status order | 59.16% | 51.16% |
| CatBoost on unknowns, fixed 0.80 decision threshold | 66.39% | 58.86% |
| Word Jaccard alone | — | 59.61% |
| CatBoost on all candidates | 89.09% | 88.83% |

The fallback trains on 6,125 unknowns and sorts only unknowns by P(yes).
It keeps existing matches above them and conflicts below them. At 0.80 it
raises definite coverage from 73.10% to 80.35% with 579 correct additional
decisions out of 580. However, development accuracy on additional decisions
was only 87.71%. **No threshold passed** the development requirement of at
least 100 new decisions with 95% accuracy across 0.80, 0.85, 0.90, 0.95,
0.975 and 0.99. The fixed threshold is diagnostic only.

The full model was explored after inspecting fallback results. It trains on
all 24,000 training rows and ranks by P(yes) across all ten offers. Accuracy
uses the highest-probability class. Development accuracy was 86.11% and
Recall@3 was 86.60%. Treat the second experiment as exploratory.

| Test family | Rules Recall@3 | Fallback | Full model |
| --- | ---: | ---: | ---: |
| Food | 46.58% | 46.58% | 90.88% |
| Garden | 56.25% | 87.08% | 90.96% |
| Laptops | 45.13% | 45.13% | 87.71% |
| Mobile | 56.67% | 56.67% | 85.79% |

On 6,241 same-language test pairs the full model reached 97.07% accuracy.
On 1,759 cross-language pairs it reached only 60.77% against 59.30% for
rules. Of 2,409 relevant offers, 463 were classified as no by the full
model. Evaluate multilingual equivalence on fresh data before enabling any
automatic rejection. The package ships no trained model.

## Reproduce from the repository root

Use a development checkout with Python 3.13 and the optional experiment
dependencies. Evaluation reads the frozen CSV directly.

```sh
python -m pip install -e . catboost==1.2.10 scikit-learn==1.8.0
python -m benchmarks.ml.multilingual.evaluate
```

To rebuild the CSV with seed 17041 and verify the saved blind votes, run
these commands in order. The blind review is a fixed artifact tied to these
specific examples. New examples require a fresh review.

```sh
python -m benchmarks.ml.multilingual.generate
python -m benchmarks.ml.multilingual.label_a
python -m benchmarks.ml.multilingual.label_b
python -m benchmarks.ml.multilingual.assemble
python -m pytest tests/test_ml_corpus.py
```

## Multilingual features and CPU cost

This follow-up reuses the 800 test queries above for exploratory comparisons.
All runs fit the same full-pool CatBoost configuration on the training families.
The encoder is frozen. No language tags, generation vocabulary or family IDs
enter the feature vectors. These are optional benchmarks outside the package.

- [XL](cross_language.py) adds Russian transliteration, accent folding,
  four-character word prefixes, a Cyrillic presence mismatch and directional
  overlap of canonical specifications and categories. Folding is heuristic.
- [Title](embeddings.py) uses cosine similarity of two masked mean-pooled,
  L2-normalized MiniLM embeddings.
- Words uses one embedding per distinct case-folded alphabetic token. For
  each word, take the best cosine against the other side. Aggregate by mean
  and minimum in both directions. The cache grows from train to dev to test.
  Original SpecEq features still carry numbers and identifiers.

| CatBoost inputs | Dev accuracy | Test accuracy | Cross-language accuracy | Same-language accuracy | Recall@3 | Relevant predicted no | Cached seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 86.11% | 89.09% | 60.77% | 97.07% | 88.83% | 463 | 1.93 |
| + XL | 87.58% | 90.71% | 66.40% | 97.56% | 89.77% | 339 | 2.16 |
| + Title | 86.85% | 89.01% | 63.27% | 96.27% | 89.08% | 457 | — |
| + XL + Title | 87.70% | 91.20% | 66.40% | 98.19% | 89.50% | 359 | 2.18 |
| + XL + Words | 88.38% | 91.54% | 68.39% | 98.06% | 90.04% | 338 | 2.37 |
| + XL + Words + Title | 88.43% | 91.59% | 68.62% | 98.06% | 89.52% | 343 | 2.34 |

**XL + Words** gained 7.62 percentage points in cross-language accuracy and
1.21 points in Recall@3 over baseline. Its dev Recall@3 was 88.02% against
86.60%. XL alone contributed most of the gain. Differences of a few tenths
of a point need confirmation on new queries. Dynamic quantization can make
embeddings sensitive to batch composition.

Cached times are medians of three passes from raw text through prediction
on 8,000 pairs on an AMD Ryzen 9 7900X with native SpecEq, two CatBoost
threads and resident embeddings. Timings exclude fitting, loading and
building caches. The small timing difference between the last two rows
is within run variation. The cached pipeline checks predictions against
the full evaluation to within 1e-6.

The 8-bit ONNX model occupies 118.5 MB on disk. Loading the tokenizer and
model took 0.63 s. With six ONNX threads and batches of 64, separately
measured encoding costs were 12.02 s for 8,000 titles and 1.25 s for 800
queries. A single query took 2.77 ms median and 3.57 ms p95 over 80 calls.
For the combined model, adding those batch times to 2.34 s gives about
15.61 s without cached vectors or 3.59 s with only titles cached, excluding
word cache misses and model loading. These sums are estimates.

The entire synthetic corpus contains only 500 distinct words. Tokenization
and building the word index took 0.36 s with the model loaded. Its float32
vectors occupy 0.77 MB before dictionary overhead. Each new token or title
adds 1,536 bytes of vector data. Real catalogs with many rare words will
have different cache hit rates. Do not use these results to enable automatic
rejection.

### Reproduce the embedding comparison

Use the environment above on an AVX2 CPU. Download the pinned
[MiniLM model](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42)
into an ignored local directory. Run the encoder again whenever the CSV,
model or row ordering changes. The two arrays are positional caches.

```sh
python -m pip install tokenizers==0.22.2 onnxruntime==1.32.0 pytest
mkdir -p .venv/minilm
base=https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42
curl -fL "$base/tokenizer.json" -o .venv/minilm/tokenizer.json
curl -fL "$base/onnx/model_quint8_avx2.onnx" -o .venv/minilm/model_quint8_avx2.onnx
export TOKENIZERS_PARALLELISM=false
python -m benchmarks.ml.multilingual.embeddings .venv/minilm
python -m benchmarks.ml.multilingual.compare_ml .venv/minilm --timing
python -m benchmarks.ml.multilingual.compare_ml .venv/minilm --bench
python -m pytest benchmarks/ml/multilingual/test_multilingual.py
```
