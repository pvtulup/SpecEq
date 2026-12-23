# Performance baseline for 0.9 development

Measured with the **0.8.0 PyPI wheel**, Windows 11 x64, CPython 3.13.5,
Ryzen 9 7900X (12 cores, 24 logical CPUs), four Rayon workers and a 5,000-title
cache unless specified. [All 38 measurements](windows-0.8.0.csv) include
first-call timing, median, p95, throughput, cache statistics and process RSS.
These numbers describe a single machine and a synthetic workload.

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
The production allowlist is unchanged.

| Method | Cold ms, control → experiment | Repeat ms, control → experiment |
| --- | ---: | ---: |
| parse_many | 18.89 → 8.40 | 18.77 → 8.38 |
| compare_many | 33.91 → 5.34 | 13.55 → 0.95 |
| filter_results | 33.24 → 5.19 | 13.49 → 0.75 |

All 30,918 serialized records agreed across these two builds (1,539
products, 29,320 comparisons and 59 pairs of search outputs). This is
a targeted equivalence check. Before broadening coverage, test independent
examples with combining marks, mixed scripts, case folding, word boundaries
and SKU punctuation. Repeat the worker and cache experiments after that change.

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
not account for the difference between 0 and 5,000. For scans larger
than the cache, test an admission policy that retains frequently reused
items during one-off scans.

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
