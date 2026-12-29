"""Bindings and row types for the optional Rust backend."""

import os
from collections.abc import Callable, Iterable
from importlib import import_module
from typing import Protocol, TypeGuard

_backend = None
if os.getenv("SPECEQ_DISABLE_NATIVE") != "1":
    try:
        _backend = import_module(".speceq_native", __package__)
    except ImportError:
        # Standalone builds from the native/ development project.
        try:
            _backend = import_module("speceq_native")
        except ImportError:
            pass
    # A standalone development extension can outlive its Python bindings.
    # Older ProductParser constructors lack the catalog prefix dictionary.
    if getattr(_backend, "API_VERSION", None) != 1:
        _backend = None


class Plan(Protocol):
    complete: bool
    hit: int | None

    def resolve(self, checks: tuple[object, ...], query: object, title: object) -> int | None: ...


BLOCK_SIZE = 256
# Materialized native batches amortize Python crossings and Rayon scheduling.
# Keep iterator lookahead and fallback caches independent of this size.
NATIVE_BLOCK_SIZE = 1024


def batchable(titles: Iterable[str]) -> TypeGuard[list[str] | tuple[str, ...]]:
    return (type(titles) is list or type(titles) is tuple) and len(titles) >= 32


Readings = list[tuple[str, str, str, str]]
BatchRow = tuple[str, Plan, Readings | None, list[int]]


class PatternFilter:
    def __init__(self, patterns: Iterable[str]) -> None:
        # Removing word boundaries can only add candidates. Always verify lookaheads.
        guards = ["" if "(?=" in p else p.replace(r"\b", "") for p in patterns]
        assert _backend is not None
        self.index = _backend.PatternSet(guards)
        self.count = len(guards)

    def __call__(self, text: str) -> list[int]:
        try:
            result: list[int] = self.index.matches(text)
            return result
        except UnicodeEncodeError:
            return list(range(self.count))


def prefilter(patterns: Iterable[str]) -> PatternFilter | None:
    return PatternFilter(patterns) if _backend is not None else None


tokenize: Callable[[str], tuple[list[str], str] | None] | None = getattr(_backend, "tokenize", None)
