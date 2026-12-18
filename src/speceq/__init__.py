"""Explain explicit product specification conflicts."""

from ._spec import Spec
from .core import Check, Result, compare, compare_many, extract
from .normalization import normalize
from .parsing import Product, parse
from .products import compare_products

__all__ = [
    "Check",
    "Product",
    "Result",
    "Spec",
    "compare",
    "compare_many",
    "compare_products",
    "extract",
    "normalize",
    "parse",
]
