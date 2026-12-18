"""Explain explicit product specification conflicts."""

from ._rules.engine import ProductConflictDetector
from .core import Check, Result, Spec, compare, compare_many, extract

__all__ = [
    "Check",
    "ProductConflictDetector",
    "Result",
    "Spec",
    "compare",
    "compare_many",
    "extract",
]
