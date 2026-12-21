"""Optional prefilters. Python always verifies candidates and collects evidence."""

import os
from collections.abc import Callable, Iterable
from importlib import import_module

try:
    _backend = None if os.getenv("SPECEQ_DISABLE_NATIVE") == "1" else import_module("speceq_native")
except ImportError:
    _backend = None


def prefilter(patterns: Iterable[str]) -> Callable[[str], list[int]] | None:
    if _backend is None:
        return None
    # Dropping word boundaries can only add candidates. Lookaheads are
    # unsupported by Rust regex, so always verify those patterns in Python.
    guards = ["" if "(?=" in p else p.replace(r"\b", "") for p in patterns]
    matches: Callable[[str], list[int]] = _backend.PatternSet(guards).matches

    def candidates(text: str) -> list[int]:
        try:
            return matches(text)
        except UnicodeEncodeError:  # Python strings may contain lone surrogates.
            return list(range(len(guards)))

    return candidates


tokenize: Callable[[str], tuple[list[str], str] | None] | None = getattr(_backend, "tokenize", None)
