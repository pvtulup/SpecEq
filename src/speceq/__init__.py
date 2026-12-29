"""Explain explicit product specification conflicts."""

from ._results import Check, ProductResult, Relation, Result
from ._spec import Spec
from .core import compare, compare_many, extract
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
from .products import compare_products
from .quality import enrich, profile, validate
from .search import filter_results, rerank

# Keep pickle references on the public import path, also available in 0.12.
Check.__module__ = Result.__module__ = ProductResult.__module__ = __name__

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
    "enrich",
    "extract",
    "filter_results",
    "generate_negatives",
    "mine_negatives",
    "normalize",
    "parse",
    "parse_many",
    "profile",
    "rerank",
    "validate",
]
