"""Explain explicit product specification conflicts."""

from ._spec import Spec
from .core import Check, Result, compare, compare_many, extract
from .datasets import (
    AuditIssue,
    AuditSummary,
    Negative,
    SyntheticNegative,
    audit,
    generate_negatives,
    mine_negatives,
)
from .normalization import normalize
from .parsing import Parser, Product, parse, parse_many
from .products import ProductResult, Relation, compare_products
from .search import filter_results, rerank

__all__ = [
    "AuditIssue",
    "AuditSummary",
    "Check",
    "Negative",
    "Parser",
    "Product",
    "ProductResult",
    "Relation",
    "Result",
    "Spec",
    "SyntheticNegative",
    "audit",
    "compare",
    "compare_many",
    "compare_products",
    "extract",
    "filter_results",
    "generate_negatives",
    "mine_negatives",
    "normalize",
    "parse",
    "parse_many",
    "rerank",
]
