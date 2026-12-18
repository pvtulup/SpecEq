"""Explain explicit product specification conflicts."""

from ._spec import Spec
from .core import Check, Result, compare, compare_many, extract
from .normalization import normalize
from .parsing import Parser, Product, parse, parse_many
from .products import ProductResult, Relation, compare_products

__all__ = [
    "Check",
    "Parser",
    "Product",
    "ProductResult",
    "Relation",
    "Result",
    "Spec",
    "compare",
    "compare_many",
    "compare_products",
    "extract",
    "normalize",
    "parse",
    "parse_many",
]
