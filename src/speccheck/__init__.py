"""Explain explicit product specification conflicts."""

from ._spec import Spec
from .core import Check, Result, compare, compare_many, extract

__all__ = [
    "Check",
    "Result",
    "Spec",
    "compare",
    "compare_many",
    "extract",
]
