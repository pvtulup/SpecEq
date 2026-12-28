"""Verify the exact release and its native backend from a clean interpreter."""

import subprocess
import sys
import time
from importlib.metadata import version

expected = sys.argv[1]
for attempt in range(6):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pip",
            "install",
            "--only-binary=:all:",
            "--no-cache-dir",
            "--index-url",
            "https://pypi.org/simple/",
            f"speceq=={expected}",
        ],
        check=False,
    )
    if not result.returncode:
        break
    if attempt == 5:
        result.check_returncode()
    time.sleep(15)

import speceq  # noqa: E402
from speceq._native import _backend  # noqa: E402

assert version("speceq") == expected
assert _backend is not None, "Expected the platform wheel"
titles = ["TV 139.7 cm", "TV 60 inch", "TV"] * 16
assert [r.status for r in speceq.compare_many("TV 55 inch", titles)] == [
    "match",
    "conflict",
    "unknown",
] * 16
print(expected, _backend.__file__)
