"""Explain explicit product specification conflicts."""

from ._rules.engine import NumericChecks
from .core import Check, Result, Spec, compare, compare_many, extract

__all__ = ["Check", "NumericChecks", "Result", "Spec", "compare", "compare_many", "extract"]
