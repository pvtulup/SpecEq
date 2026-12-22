"""Explain explicit product specification conflicts."""

from ._spec import Spec
from .core import Check, Result, compare, compare_many, extract
from .datasets import AuditIssue, Negative, audit, mine_negatives
from .normalization import normalize
from .parsing import Parser, Product, parse, parse_many
from .products import ProductResult, Relation, compare_products

__all__ = [
    "AuditIssue",
    "Check",
    "Negative",
    "Parser",
    "Product",
    "ProductResult",
    "Relation",
    "Result",
    "Spec",
    "audit",
    "compare",
    "compare_many",
    "compare_products",
    "extract",
    "mine_negatives",
    "normalize",
    "parse",
    "parse_many",
]
