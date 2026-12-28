# Development and performance

[SpecEq](../README.md) · [All guides](README.md) · [Development](#development) · [Rust acceleration](#rust-acceleration) · [Caching](#caching)

## Development

Create and activate a virtual environment. With pip 25.1 or later run

```console
python -m pip install -e ".[pandas,polars]" --group dev
python -m pytest
ruff check .
ruff format --check .
mypy src
python -m build
twine check --strict dist/*
```

Run `python benchmarks/search.py` to compare both search helpers against
equivalent operations with `compare_many()` on cold and warm parse caches.
Use `--csv pairs.csv` to include a local UTF-8 dataset with `query,title` columns.

Hatchling builds the portable Python distribution. To build a local
platform wheel with Rust, use a stable Rust toolchain and a linker, then run
the following commands in the repository root.

```console
python -m pip install "maturin>=1.8,<2"
maturin build --release --locked --out dist -i python
python -m pip install --no-index --find-links dist --force-reinstall speceq
python -c "from speceq import speceq_native; print(speceq_native.__file__)"
```

The tests use synthetic examples. Regression tests measure expected behavior on
those cases and do not estimate accuracy on a production catalog.

SpecEq uses the [MIT license](../LICENSE).

## Python and Rust parity

From the repository root with a matching native build installed, run
`python -I benchmarks/parity.py`. The script starts two isolated Python
processes using the same interpreter. It explicitly disables the extension in
one and requires it in the other. The accelerated process retains normal
Python fallbacks for unsupported inputs.

The check uses the 4,000 development pairs, both search datasets (5,480 pairs)
and 997 additional pairs, including 450 attribute review examples. The 1,000 reserved pairs are excluded. Short candidate
lists repeat to reach the 32-item batch threshold. A 516-item list exceeds
the 256-entry test cache. Separate stress tests cover search block boundaries.

- Compare JSON without sorting keys for normalized text, extracted attributes,
  parsed products, query comparisons and listing relationships. Check sources,
  operators, applied settings, ordered evidence and explanations.
- Check scalar results against batches. Derive safe and strict indices and
  stable ranking from the individual verdicts. Check both titles and indices.
- Exercise dataset review, negative mining and generation, custom units,
  and the five CLI commands. Compare both DataFrame adapters when pandas
  or Polars is installed.

A mismatch fails the command. The first differing record per operation is
printed and temporary snapshots are removed. The Linux x86-64 glibc wheel
job runs this check on the installed distribution.

Local 1.0 candidate run on Windows x86-64 with CPython 3.13 and both frame
libraries installed: 10,477 pairs, 1,588 candidate lists and 78,116 matching
output records. These counts include multiple operations on each example.
Parity measures agreement on the tested inputs. Quality evaluation uses
[separate metrics](../benchmarks/quality/README.md).

## Rust acceleration

Standard CPython 3.10–3.14 wheels are built for the following platforms.

| Platform | Architectures |
| --- | --- |
| Linux (glibc 2.28+) | x86-64, ARM64 |
| Alpine Linux (musl 1.2+) | x86-64, ARM64 |
| Windows | x86-64, ARM64 |
| macOS | Intel, Apple Silicon |

Use a current pip version so Alpine can select the musllinux wheel.
The platform wheels bundle the extension. A universal Python wheel remains
available when a compatible platform wheel is missing.

`compare_many()` prepares the query once in Python. Rayon workers process
raw titles outside the GIL, extracting attributes, quantities, ranges,
dimensions and model variants. They check explicit requirements and
evaluate up to 39 ordered conflict rules, stopping at the first conflict.
Since 0.8.0, prefilters narrow down candidate attribute
and model patterns. The original patterns verify each hit. When explicit
specifications already conflict, the comparison skips model and code parsing.
Later queries can still request those details for the same cached title.

The Rust engine computes query-only checks once per block. Workers share
the prepared query, while cached title evidence remains independent of
the query. The same ordered rules handle single and batched comparisons.

The extension reuses identical frozen checks and results within each block,
preserving the exact source text. Creating Python objects requires the GIL.

The native path processes lists and tuples of at least 32 items in order.
Parsing and full comparisons use blocks of up to 1,024 titles. Search uses
up to 5,000 status bytes per block to align with the default cache size.
Streaming comparisons stay lazy. Custom units and diagnostics use the
sequential comparison path.

Since 0.8.0, `parse()` and `parse_many()` use Rust for
built-in product metadata, SKU detection and specification extraction.
`parse_many()` parallelizes both normalization and product parsing. The first
call has a one-time cost to compile patterns. Python handles Unicode cleanup,
custom vocabularies and units, and unsupported rows. Both paths return the
same `Product` and `Spec` types. Run `python benchmarks/throughput.py` to
compare the first pass with repeated runs on the same inputs.

Some inputs, including ambiguous phone models and unsupported Unicode
characters, use the Python comparator for individual rows.

See the [performance report](../benchmarks/performance.md) for reproducible CPU and memory measurements and an optional CUDA experiment.

The pool defaults to four workers capped by available CPUs. Set
`SPECEQ_THREADS=1` before starting Python for a single-threaded baseline.
Run the benchmark in a new process for each thread count. Since 0.9,
pools larger than eight workers use coarser tasks to limit memory
usage per block. The thread count is an upper bound.
Use `python benchmarks/throughput.py --batch` to measure a single query
after clearing the parse caches, then six queries with warm caches.
The cold measurement excludes one-time initialization. Two additional warm
runs compare synthetic SSD titles with repeated or distinct capacities.
Each title has a unique SKU and the same color. The separate native timing
measures the raw batch call, including conversion to intermediate rows.

Set `SPECEQ_DISABLE_NATIVE=1` before starting Python to compare the same
installation in pure Python mode. Add `--callers 4` to the batch benchmark
to measure four independent queries sharing one Rayon pool.

## Caching

The process keeps separate LRU caches of parsed queries and titles. Configure
`SPECEQ_QUERY_PARSE_CACHE_SIZE` (512), `SPECEQ_TITLE_PARSE_CACHE_SIZE`
(5000) and `SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH` (1024 characters) before
import. Set both sizes to zero to disable retention between calls. Inspect
`speceq.cache.parse_cache_stats()` or call `speceq.cache.clear_parse_cache()`
after importing `speceq.cache`.

For native search and batch comparisons, `query_specs` counts cached
attribute tuples and `native_query` counts prepared rule inputs after
applying comparison options. Each uses the query cache limits. Unsupported
text follows the Python path. To measure a cold pass and immediate repeat
over the same search pools, run
`python benchmarks/relevance/evaluate.py --dataset v2 --timing`.

Since 0.9, native `compare_many()`, `filter_results()`
and `rerank()` limit cache admission to the beginning of each scan. At the
default limit a scan of 6,000 distinct short titles caches the first 5,000.
The remaining titles bypass the cache and its hit/miss counters.
For whole blocks beyond that limit, native search sends strings directly
to Rust workers. Each worker releases its temporary evidence after scoring.
For one-off comparisons, a query without brand, model code, phone, series
or model suffix can skip title identification. Cached titles retain full
context so later queries can ask about different attributes.

For native `compare_many()`, a separate LRU keeps up to 64 titles of
1,025–4,096 characters by default. Its capacity is capped at one sixteenth
of the title cache size, rounded down. Longer titles are processed in full
without retaining their native evidence. Setting
`SPECEQ_PARSE_CACHE_MAX_TEXT_LENGTH` explicitly disables the extra LRU and
uses your limit for all titles. Check `native_title` and `native_long_title`
in `parse_cache_stats()` for hits, misses and entry counts.

Product comparisons use the title cache for both inputs and share intermediate
rule results only within one pair. To measure local throughput, run
`python benchmarks/throughput.py` from a checkout with the desired version
installed. Optionally add `--csv pairs.csv` for a UTF-8 file with `query,title`
columns. The script reports the first pass after clearing parse caches and
the median of five subsequent passes, excluding CSV loading.

## Publishing a release

Set the version in `pyproject.toml` and add a matching `## X.Y.Z` section to
`CHANGELOG.md`. Start with a short paragraph for What's New, then list the
details. Preview the README and release notes with Python 3.11 or newer
using `python .github/scripts/release_notes.py --notes release.md`.

Run **Build and publish SpecEq** on main with **publish** enabled.
The workflow renders the README before building the packages. After PyPI
accepts the upload, it creates a GitHub Release at the build commit and
pushes the README update to main. Windows ARM64-only uploads skip this step.
If the announcement fails, rerun only the failed job. If main has advanced,
regenerate the README on the updated branch before committing it.
