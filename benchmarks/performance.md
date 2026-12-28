# SpecEq performance

## 1.0.0 · search after preparing the query once per block

Rust now evaluates query-only conditions once per block instead of scanning
the query for each title. This preserves the order of the rules. No title
cache settings or worker counts changed. [Raw paired results](windows-1.0-search.csv)
include p95, RSS, throughput and a separate column identifying the baseline.

Windows 11 x86-64, CPython 3.13.5, four Rayon workers, cache size 5,000.
The [benchmark](performance.py) uses the query `Laptop 32 GB RAM 1 TB SSD`
and multilingual titles with distinct SKU suffixes. Each pair of processes
alternated which ran first. Cold scans clear the title cache after warmup.
Repeat scans immediately reuse it. With 10,000 rows only half fit in cache.

Median milliseconds per 10,000 titles, 21 rounds. Compare each row within
its own run. The two 1.0 builds have the same version number.

| Baseline | Operation | Cold baseline → optimized | Repeat baseline → optimized |
| --- | --- | ---: | ---: |
| Previous 1.0 | filter_results | 41.63 → 39.50 | 20.07 → 17.83 |
| Previous 1.0 | rerank | 41.82 → 38.45 | 20.31 → 17.74 |
| Previous 1.0 | compare_many | 46.67 → 43.70 | 23.95 → 21.46 |
| 0.13.0 | filter_results | 39.25 → 39.22 | 19.10 → 17.59 |
| 0.13.0 | rerank | 39.13 → 39.08 | 19.05 → 17.72 |
| 0.13.0 | compare_many | 44.03 → 43.03 | 23.13 → 20.74 |

On 1,000 fully cached titles, filter time fell from 0.55 to 0.34 ms
and rerank time from 0.55 to 0.35 ms versus the previous candidate.
Results vary between runs. A second 15-round comparison against 0.13.0
on 10,000 cold titles measured 39.04 → 38.67 ms for filtering and
38.78 → 39.97 ms for reranking. On 50,000 cold titles the optimized build
was still slightly slower, 167.12 → 169.54 ms and 169.86 → 170.89 ms.
These measurements show near parity with 0.13.0 on cold input.

Streaming a million unique titles through the optimized filter in batches
of 1,000 used 116.98 MiB RSS at 500,000 and 116.99 MiB at one million.
The native cache stayed at 5,000 entries. The reference 0.13.0 run ended
at 114.79 MiB. The local Rust builds use GNU and the 0.13.0 wheel uses MSVC.

## Earlier 1.0.0 candidate vs 0.13.0

Windows 11 x86-64, CPython 3.13.5, four Rayon workers, cache limit 5,000.
[Full results](windows-1.0.csv) include p95, first scan, throughput and peak RSS.
The [benchmark](performance.py) alternated the two processes for 21 rounds.
Times below are median milliseconds for 10,000 distinct titles. A repeat hits
at most 5,000 cached titles. Parsing does not cache products.

| Operation | Cold 0.13 → 1.0 | Repeat 0.13 → 1.0 | Cold rows/s in 1.0 |
| --- | ---: | ---: | ---: |
| parse_many | 56.27 → 51.67 | 54.89 → 50.01 | 193,532 |
| compare_many | 45.23 → 45.71 | 23.82 → 23.44 | 218,762 |
| filter_results | 39.58 → 42.33 | 19.91 → 20.43 | 236,224 |
| rerank | 39.67 → 42.68 | 19.18 → 20.71 | 234,312 |

Cold parsing improved by 8%. Cold comparison took 1% longer, filtering
7% longer and reranking 8% longer. The expanded rules still have a cost.
For 1,000 titles, repeated comparison fell from 0.84 to 0.69 ms.
The candidate used a local GNU Rust build and the baseline used the
published Windows wheel, so compiler differences can affect the measurements.

A separate `python benchmarks/memory_stream.py --batches 1000` run filtered
one million unique titles in batches of 1,000. RSS reached 116.82 MiB at
500,000 and 117.18 MiB at one million (0.13.0 ended at 114.79 MiB).
The title cache stayed at 5,000 entries after filling. Clearing it left
110.32 MiB resident. Process RSS includes allocator and regex caches.

## 0.13.0 vs 0.12.0

[Measurements including throughput, p95 and RSS](windows-0.13.csv). Windows 11,
Ryzen 9 7900X, CPython 3.13.5, psutil 7.2.2, four Rust workers. The baseline
was installed from PyPI. The development build used the same Windows x64
native binary because the Rust sources were unchanged. Each method and
size ran in two fresh processes. After one warmup, the processes took turns,
alternating which ran first. Background load varied. Compare within each pair.

Each cell shows **0.12.0 → 0.13.0-dev**. Times are median milliseconds.
Peak RSS includes Python, input titles, workers and caches. The CSV also
reports median RSS immediately after each scan. Timings exclude cache clearing
and memory sampling. Cold scans clear SpecEq caches but retain compiled rules.

| Rows | Native method | Cold ms | Repeat ms | Peak MiB |
| ---: | --- | ---: | ---: | ---: |
| 1,000 | parse | 16.50 → 16.53 | 16.18 → 16.23 | 57.13 → 57.13 |
| 1,000 | parse_many | 6.05 → 6.03 | 5.98 → 5.76 | 88.80 → 89.96 |
| 1,000 | compare | 96.82 → 95.91 | 27.14 → 26.96 | 42.94 → 42.72 |
| 1,000 | compare_many | 5.27 → 5.34 | 0.93 → 0.96 | 98.33 → 98.21 |
| 1,000 | filter_results | 5.33 → 5.41 | 0.74 → 0.74 | 94.67 → 95.05 |
| 1,000 | rerank | 5.18 → 5.27 | 0.76 → 0.76 | 94.08 → 94.46 |
| 100,000 | parse_many | 688.12 → 680.28 | 678.40 → 686.34 | 103.25 → 103.34 |
| 100,000 | compare_many | 410.15 → 408.63 | 383.74 → 384.00 | 121.85 → 122.28 |
| 100,000 | filter_results | 364.12 → 369.53 | 346.35 → 348.95 | 124.29 → 124.74 |
| 100,000 | rerank | 370.32 → 365.56 | 346.39 → 347.73 | 125.42 → 125.20 |

The multilingual input generator appends unique SKUs. The native title
cache served 1,000 of 1,000 titles on repeat for batch comparison and search.
At 100,000 rows it served just 5,000. Parsing does not cache products.
A first 1,000-row run suggested a 28% repeat slowdown in compare_many.
Six fresh process pairs with reversed start order failed to reproduce it
(median of repeat medians 1.170 → 1.171 ms before streaming changes).

With Rust disabled, 1,000-row cold and repeat times varied by up to 3.5%
for comparison and search. Peak RSS stayed within 0.1 MiB. On a separate
duplicate-heavy iterator (100,000 strings cycling through 64 SSD capacities),
indexed validation increased compare_many time from about 5.7 to 9.7 ms.
Fusing validation and cache lookup reduced it to 6.9 ms. The remaining
overhead is about 12 ns per row. This path validates before lookup and
evicts the oldest inserted result at capacity. Profiling retains LRU order.

For a separate memory run, filter_results consumed 1,000 batches of 1,000
unique titles. The cache stayed at 5,000 entries after filling. At 100,000
and 1,000,000 rows RSS reached 109.78 and 110.73 MiB on 0.12.0, versus
109.79 and 112.65 MiB on the candidate. Clearing caches left zero entries
and 104.80 versus 106.52 MiB resident. Allocators may retain freed memory.

### Reproduce

Install each version and psutil in its own environment. Run from the
candidate environment with `SPECEQ_THREADS=4`. Substitute the path to the
baseline interpreter. Repeat the stream command in both environments.

```sh
python benchmarks/performance.py --against /path/to/old/python --sizes 1000 --runs 25
python benchmarks/performance.py --against /path/to/old/python --sizes 1000 --runs 51 --methods compare_many
python benchmarks/performance.py --against /path/to/old/python --sizes 100000 --runs 9 --methods filter_results rerank compare_many parse_many
python benchmarks/memory_stream.py --batches 1000
```

For Python-only runs set `SPECEQ_DISABLE_NATIVE=1`. The CSV records each
run count. The numbers describe this workload and hardware.

## Large catalogs · 0.12 development

Cold scans over 50,000 distinct titles on Windows with four Rust workers.
Each row reports median milliseconds for nine alternating runs per revision
after two warmups. The baseline is the local 0.12 build immediately before
the large-catalog changes. Each run cleared parse caches outside the timed
region. Neither interpreter startup nor one-time compilation is included.

| Method | Before (ms) | After (ms) | Time saved |
| --- | ---: | ---: | ---: |
| `filter_results` | 253.65 | 185.92 | 26.7% |
| `rerank` | 259.27 | 185.96 | 28.3% |
| `compare_many` | 270.65 | 215.22 | 20.5% |
| `parse_many` | 336.83 | 289.13 | 14.2% |

The [benchmark](performance.py) cycles through multilingual v1 titles and
appends a different SKU to each row. This creates unique strings with
repeated product families. The comparison query is `Laptop 32 GB RAM 1 TB SSD`.
Run the following with the desired build and `psutil` installed, and set
`SPECEQ_THREADS=4` before starting Python.

```sh
python benchmarks/performance.py --sizes 50000 --runs 9 --methods filter_results rerank compare_many parse_many
```

Compare the `cold_ms` values between builds. Throughput depends on the
query, catalog and cache capacity. Search benefits most beyond the default
5,000-title cache limit. A model or brand in the query can require additional
work. The pure Python path uses its existing implementation.

The native and reference paths agreed on both relevance datasets. Comparing
the previous and updated builds on 11,051 unique titles also preserved
parsed products, full comparison results, both filter modes and ranking
order for nine queries, including Unicode, brand and policy cases.

## 0.9.0 results

The [release comparison](windows-0.9-final.csv) uses the same Windows machine
and local GNU Rust toolchain as the development tests below. The build column
identifies 0.8.0 (base), commit 204c029 (before) and the 0.9.0 code before the
metadata version bump (final). Each cell is the median of 21 scans over 1,000
distinct multilingual titles with four workers, in milliseconds. Cold scans
clear title caches but keep compiled patterns. Parsing does not cache products.

| Method | 0.8.0 cold | Before cold | Final cold | Final repeat |
| --- | ---: | ---: | ---: | ---: |
| parse | 27.87 | 16.81 | 14.54 | 14.49 |
| parse_many | 18.63 | 8.83 | 6.03 | 5.96 |
| compare_many | 33.55 | 5.28 | 5.24 | 0.94 |
| filter_results | 33.08 | 4.97 | 4.90 | 0.72 |
| rerank | 34.49 | 4.99 | 5.01 | 0.73 |

Native normalization fell back to Python for 102 of these titles before the
final changes and zero afterward. The final changes mainly improved parsing.
Cold search times at 1,000 rows were effectively unchanged. At 6,000 rows,
peak process RSS for filtering dropped from 74.82 to 72.05 MiB. At 1,000 rows,
parse_many peak RSS rose from 54.89 to 55.43 MiB.

Early conflicts benefit most from allocating context on demand. With the same
worker protocol and 5,000 titles formatted as `SSD 256 GB SKU Q{i:06d}` for
query `SSD 1 TB`, peak RSS fell from 44.51 to 38.21 MiB and cold filtering
from 6.26 to 4.46 ms. These are synthetic inputs, not general speed guarantees.

## 0.8.0 baseline

Measured with the **0.8.0 PyPI wheel**, Windows 11 x64, CPython 3.13.5,
Ryzen 9 7900X (12 cores, 24 logical CPUs), four Rayon workers and a 5,000-title
cache unless specified. [All 38 measurements](windows-0.8.0.csv) include
first-call timing, median, p95, throughput, cache statistics and process RSS.
These numbers describe a single machine and a synthetic workload.

## 0.9 development update

The [three-build comparison](windows-0.9-dev.csv) uses the same machine,
inputs and 21-run protocol as the baseline. All three builds use the local
Windows GNU Rust toolchain. The package metadata still reads 0.8.0. Use the
`build` column to distinguish the 0.8.0 control (`base`), the earlier
Latin-only experiment (`latin`) and the updated implementation (`next`).
Each measurement runs in a new process. Build order rotates between cases.

### Mixed titles

Milliseconds per pass over 1,000 titles, four workers. Cold runs retain
compiled patterns. The previous version fell back to Python for 194 rows.
The sample benefits from its high share of accented Latin text. Separate
ASCII-only SSD and Cyrillic TV controls at the same size had changes of
about 6% or less in either direction.

| Method | Cold, base → next | Repeat, base → next |
| --- | ---: | ---: |
| parse | 29.64 → 17.39 | 29.59 → 17.58 |
| parse_many | 18.52 → 8.08 | 18.73 → 8.12 |
| compare_many | 33.89 → 5.29 | 13.66 → 0.94 |
| filter_results | 34.04 → 4.95 | 13.55 → 0.72 |
| rerank | 33.39 → 5.07 | 13.41 → 0.73 |

Native title checks now accept Latin-1 letters, Polish letters and uppercase
ẞ. Combining marks and exceptional case mappings still trigger the reference
path where necessary. All 30,918 serialized records in the equivalence check
below agreed with the control. Search relevance scores were unchanged in
each of the five language pools.

### Scans larger than the cache

Repeated `filter_results()` scans at the default limit. The prefix of a
scan can enter the native title cache. Subsequent blocks skip it so that
streaming the tail cannot evict the entire prefix. This helps most when
input order is stable. A reordered scan can have fewer hits, and frequent
titles appearing only in the tail will be parsed again.

| Titles | Base ms | Latin only ms | Next ms | Next native hits |
| ---: | ---: | ---: | ---: | ---: |
| 5,000 | 70.68 | 4.38 | 4.14 | 5,000 |
| 5,001 | 96.07 | 29.14 | 4.28 | 5,000 |
| 6,000 | 115.63 | 37.23 | 11.14 | 5,000 |

### Concurrency and memory

Peak process RSS in MiB on the same 1,000 titles. Pools above eight
workers split each short block into fewer pieces, reducing the number
of concurrent regex scratch buffers. The full pool remains available
to concurrent callers.

| Configured workers | filter_results, base → next | parse_many, base → next |
| ---: | ---: | ---: |
| 4 | 62.9 → 61.7 | 56.1 → 54.6 |
| 8 | 82.7 → 81.3 | 72.8 → 74.5 |
| 12 | 99.2 → 69.4 | 91.8 → 61.5 |
| 24 | 136.6 → 79.9 | 135.8 → 81.1 |

At 24 workers this saves memory at some cost to parallelism. Compared
with the Latin-only build, cold parse_many rose from 12.78 to 14.81 ms.
Four workers remained faster for this workload. With four workers and
100,000 unique streamed titles, final RSS fell from 100.6 to 76.2 MiB.
After clearing caches the corresponding readings were 82.0 and 66.0 MiB.

## Reproduce

Run from the repository root in an isolated environment. The benchmark starts
a fresh Python process per method and size, using the installed package.
`psutil` is only a benchmark dependency.

```console
python -m pip install speceq==0.8.0 psutil==7.2.2
python benchmarks/performance.py --sizes 1 10 32 1000
python benchmarks/performance.py --methods filter_results --sizes 5000 5001 6000 10000
python benchmarks/memory_stream.py
```

For the worker sweep set `SPECEQ_THREADS` to 1, 4, 8, 12 or 24, then run
`python benchmarks/performance.py --sizes 1000 --methods parse_many filter_results`.
For the cache sweep use four workers, set `SPECEQ_TITLE_PARSE_CACHE_SIZE`
to 0, 5000 or 10000, then run
`python benchmarks/performance.py --sizes 6000 --methods filter_results`.
Each output line is a JSON object.

The input interleaves the five [search pools](relevance/), cycles through
their 480 titles and appends a unique SKU to each row. Comparisons use
`Laptop 32 GB RAM 1 TB SSD` against the entire mixed catalog. These titles
exercise parsing and Unicode coverage. They do not model production traffic.
Scalar methods run once per title. Iterators are exhausted without retaining
their output. Search helpers return lists, which are discarded after each call.

- **First** includes lazy initialization after import and input preparation.
  For one title, first-call latency was 26.0 ms for parse and 20.4 ms for
  filter_results. Each is a single observation in an independent process.
- **Cold** clears SpecEq parse caches before timing. Compiled patterns remain.
  **Repeat** scans the same list immediately, in the same order. It may miss
  the cache. Neither measurement includes the time to clear caches.
- Medians and nearest-rank p95 use 21 runs each. Peak RSS is the process
  high-water mark including Python, input, native code and worker memory.
  Baseline RSS after constructing 1,000 inputs was about 31 MiB.

## 1,000 titles per pass

| Method | Cold median ms | Cold p95 ms | Repeat median ms | Cold rows/s | Repeat rows/s | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| parse | 28.26 | 28.38 | 28.23 | 35,392 | 35,419 | 41.3 |
| parse_many | 18.61 | 20.51 | 18.49 | 53,728 | 54,092 | 55.3 |
| compare | 129.97 | 130.11 | 52.47 | 7,694 | 19,060 | 37.1 |
| compare_many | 33.30 | 34.32 | 13.65 | 30,031 | 73,271 | 61.2 |
| filter_results | 32.81 | 33.57 | 13.40 | 30,475 | 74,628 | 61.3 |
| rerank | 32.81 | 34.43 | 13.40 | 30,475 | 74,621 | 61.3 |

## Where time goes

In a separate instrumented pass, 194 of 1,000 titles went through the
Python comparator, taking 12.7 of 13.7 ms on repeat. Many have Latin
letters with diacritics outside the native title allowlist.

A **local experiment** built the same source twice with the Windows GNU
toolchain. The experimental build added the letters
`áéíóúüñäößąćęłńśźż` and their single-character uppercase equivalents
to `supported_title` in `native/src/lib.rs`. No text was transliterated.
The released 0.8.0 wheel retains the original allowlist.

| Method | Cold ms, control → experiment | Repeat ms, control → experiment |
| --- | ---: | ---: |
| parse_many | 18.89 → 8.40 | 18.77 → 8.38 |
| compare_many | 33.91 → 5.34 | 13.55 → 0.95 |
| filter_results | 33.24 → 5.19 | 13.49 → 0.75 |

All 30,918 serialized records agreed across these two builds (1,539
products, 29,320 comparisons and 59 pairs of search outputs). This is
a targeted equivalence check. Additional checks in the 0.9 work covered combining marks, mixed scripts,
case folding, word boundaries and SKU punctuation.

## Memory and concurrency

| Workers | parse_many cold ms | filter_results cold ms | Filter peak MiB |
| ---: | ---: | ---: | ---: |
| 1 | 23.98 | 40.44 | 45.8 |
| 4 | 18.61 | 32.81 | 61.3 |
| 8 | 18.39 | 32.53 | 82.5 |
| 12 | 20.38 | 32.95 | 99.6 |
| 24 | 21.35 | 33.10 | 137.0 |

Four workers are a reasonable default here. Eight give a small improvement
at a cost of about 21 MiB. Increasing workers does little for Python fallback.

A sequential scan of 5,000 unique titles had 5,000 native cache hits on
repeat. With 5,001, every access evicted the next title needed. Repeat
latency rose from 68.5 to 92.0 ms. For 6,000 titles we measured the following trade-off.

| Cache limit | Repeat native hits | Repeat ms | Peak MiB |
| ---: | ---: | ---: | ---: |
| 0 | 0 | 202.4 | 61.0 |
| 5,000 | 0 | 110.7 | 77.9 |
| 10,000 | 6,000 | 83.8 | 79.9 |

The setting also controls the Python title cache. Native hits alone do
not account for the difference between 0 and 5,000. The 0.9 results above measure the effect of limiting cache admission.

In a separate stream of 100 batches of 1,000 new titles, RSS was 30.8 MiB
before processing, 75.0 at 5,000 rows, 100.3 at 50,000, and 100.7 at 100,000.
Clearing parse caches and collecting garbage reduced it to 85.4 MiB.
Resident memory includes allocator retention and compiled patterns. This
short experiment cannot establish the absence of leaks.

## Optional CUDA feasibility test

Run [gpu.py](gpu.py) separately with NumPy and a compatible
[CuPy installation](https://docs.cupy.dev/en/stable/install.html).
The package itself has no GPU dependencies. The experiment compares
one int32 capacity against one or 64 minimums and emits a dense boolean
mask. There are no strings, missing values, rule decisions or Python
result objects. It compares NumPy with CuPy, independent of SpecEq's parser.

RTX 4070 Ti SUPER, NumPy 2.5.5, CuPy 14.3.0. Median microseconds over
31 runs (11 for 64 million outputs), after warmup. Each operation writes to
preallocated buffers. Resident timing includes stream synchronization.
Download includes copying the mask back. Round trip also uploads inputs.

| Rows | Queries | CPU µs | GPU resident µs | GPU + download µs | GPU round trip µs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 1 | 1.5 | 10.2 | 18.9 | 31.1 |
| 100,000 | 1 | 5.4 | 10.7 | 28.1 | 90.3 |
| 1,000,000 | 1 | 48.0 | 15.0 | 120.6 | 317.1 |
| 100,000 | 64 | 309.8 | 37.5 | 384.5 | 435.6 |
| 1,000,000 | 64 | 3,397.4 | 280.6 | 3,324.5 | 3,490.1 |

The narrow case worth exploring is a pre-parsed catalog already on the GPU
with filtering and top-k selection on that same device. Measure compact
index transfer and end-to-end latency before adding an optional backend.
See [CUDA transfer guidance](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html#data-transfer-between-host-and-device)
and [CuPy timing guidance](https://docs.cupy.dev/en/stable/user_guide/performance.html).


## Native batch follow-up after 0.13.0

Windows, CPython 3.13, four Rayon workers. Times in milliseconds for
10,000 distinct titles. Cycle through the 480 original relevance titles
in sorted CSV file order and append a unique five-digit SKU starting with X.
Use the query `new black laptop`, exhaust each result, and clear the parse
caches before every run. Medians of 12 runs after one warm-up, rotating
the order of the three configurations. The first column reconstructs the
earlier component-only vocabulary, the second includes the new screen,
color and condition rules, and the last adds the batch optimizations.

| Operation | Component rules | Expanded rules | Optimized |
| --- | ---: | ---: | ---: |
| parse_many | 84.80 | 85.56 | 75.15 |
| compare_many | 77.37 | 76.23 | 68.77 |
| filter_results | 65.17 | 66.06 | 62.18 |

With Art. Q identifiers instead of SKU X, optimized medians were 66.26,
51.76 and 46.97 ms versus 73.47, 54.40 and 49.73 ms before optimization
(six measured runs). Gains depend on wording and load. On the 300 attribute
titles with Q identifiers, filtering took 42.12 versus 34.71 ms in that
short run. A 24-run repeat gave 47.50 versus 51.37 ms, so the apparent
slowdown did not reproduce consistently.

Native list and tuple blocks now hold up to 1,024 titles. This can delay
the first result. Iterator processing and fallback cache sizes are unchanged.
Separate processes running all three operations in sequence on 50,000
titles peaked at 118.9 MiB before and 119.4 MiB after optimization.


## Condition and wear

The same 10,000-title cold-cache catalog protocol compared the expanded
color version with the condition and wear changes. Median times in ms
over 12 interleaved runs were 52.36 → 51.99 for parsing, 53.60 → 52.84
for comparison and 65.93 → 66.17 for filtering. On the separate attribute
templates these were 44.79 → 45.10, 40.45 → 41.64 and 34.41 → 35.06.
Peak working set in separate 50,000-title processes rose from 128.5 to
132.5 MiB. The native regex set now allows a larger DFA cache to avoid
repeatedly rebuilding states on mixed-language input.
