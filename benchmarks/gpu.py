"""Optional CUDA microbenchmark. Compare one pre-extracted integer field.

This deliberately excludes parsing, unknown values and SpecEq rules. It is
a transfer-cost experiment, not an implementation of filter_results().
"""

from statistics import median
from time import perf_counter_ns

import cupy as cp
import numpy as np


def time_us(fn, runs):
    samples = []
    for _ in range(runs):
        start = perf_counter_ns()
        fn()
        samples.append((perf_counter_ns() - start) / 1000)
    return median(samples)


def measure(size, queries):
    # Synthetic storage capacities in GB, one contiguous vector per catalog.
    data = np.random.default_rng(42).integers(1, 2049, size=size, dtype=np.int32)
    limits = np.arange(256, 256 + queries, dtype=np.int32).reshape(-1, 1)
    device_data, device_limits = cp.asarray(data), cp.asarray(limits)
    host_out = np.empty((queries, size), dtype=np.bool_)
    downloaded_out = np.empty_like(host_out)
    device_out = cp.empty(host_out.shape, dtype=cp.bool_)

    def cpu():
        np.greater_equal(data, limits, out=host_out)

    def gpu():
        cp.greater_equal(device_data, device_limits, out=device_out)
        cp.cuda.get_current_stream().synchronize()

    def downloaded():
        cp.greater_equal(device_data, device_limits, out=device_out)
        device_out.get(out=downloaded_out)
        return downloaded_out

    def roundtrip():
        device_data.set(data)
        device_limits.set(limits)
        return downloaded()

    cpu()
    gpu()
    assert np.array_equal(host_out, device_out.get())
    assert np.array_equal(host_out, downloaded())
    assert np.array_equal(host_out, roundtrip())
    runs = 31 if host_out.size < 10_000_000 else 11
    times = [time_us(fn, runs) for fn in (cpu, gpu, downloaded, roundtrip)]
    print(size, queries, *(round(t, 2) for t in times))


if __name__ == "__main__":
    print("NumPy", np.__version__, "CuPy", cp.__version__)
    print("rows queries cpu_us gpu_resident_us gpu_download_us gpu_roundtrip_us")
    for n, q in [(1000, 1), (100_000, 1), (1_000_000, 1), (100_000, 64), (1_000_000, 64)]:
        measure(n, q)
