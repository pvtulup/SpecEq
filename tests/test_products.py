import json
import subprocess
import sys

import pytest

from speceq import compare, compare_products


@pytest.mark.parametrize(
    "left,right,status",
    [
        (
            "Apple iPhone 15 Pro 256GB Natural Titanium",
            "Смартфон Apple iPhone 15 Pro 256 ГБ Titanium",
            "match",
        ),
        ("Apple iPhone 15", "iPhone 15", "match"),
        ("Galaxy S23", "Samsung Galaxy S23", "match"),
        ("iPhone 15 128GB", "Samsung Galaxy S23 128 GB", "conflict"),
        ("RTX 4060 Ti", "GeForce RTX 4060 Ti", "match"),
        ("RTX 4060 Ti", "RTX 4060", "conflict"),
        ("SSD 1TB", "HDD 1 TB", "conflict"),
        ("SSD Samsung 980 1TB", "SSD Samsung 990 1TB", "conflict"),
        ("SSD Samsung 980 PRO 1TB", "SSD Samsung 980 1TB", "conflict"),
        ("SSD Samsung 1 TB", "SSD Kingston 1 TB", "conflict"),
        ("SSD 1 TB", "SSD 1000 GB", "match"),
        ("coffee 1kg", "кофе 1000 г", "match"),
        ("coffee 1kg", "чай 1kg", "conflict"),
        ("case for iPhone 15", "iPhone 15", "conflict"),
        ("iPhone 15", "iPhone 15 128 GB", "unknown"),
        ("SSD 1 TB", "1TB", "unknown"),
        ("Samsung SSD 1 TB", "SSD 1TB", "unknown"),
        ("black headphones", "black headphones", "unknown"),
        ("1kg", "1000 g", "unknown"),
        ("headphones", "headphones", "unknown"),
        ("iPhone 15 128 GB black", "iPhone 15 128 GB", "unknown"),
        ("iPhone 15 128 GB black", "iPhone 15 256 GB", "conflict"),
        ("SSD 128 or 256 GB", "SSD 128 GB", "unknown"),
        ("", "iPhone 15", "unknown"),
        ("", "", "unknown"),
    ],
)
def test_order_independent(left, right, status):
    forward = compare_products(left, right)
    reverse = compare_products(right, left)
    assert forward.status == reverse.status == status
    assert [(c.attribute, c.status, c.expected, c.actual) for c in forward.checks] == [
        (c.attribute, c.status, c.actual, c.expected) for c in reverse.checks
    ]


def test_directional_search_remains_distinct():
    assert compare("SSD 1 TB", "SSD 1 TB black").is_match
    assert compare_products("SSD 1 TB", "SSD 1 TB black").is_unknown


def test_products_cli():
    out = subprocess.check_output(
        [sys.executable, "-m", "speceq", "products", "SSD 1 TB", "HDD 1 TB"]
    )
    assert json.loads(out)["has_conflict"] is True
    assert json.loads(out)["relation"] == "unrelated"
    assert json.loads(out)["relation_reason"] == "Different product categories."
    assert json.loads(out)["differences"] == ["category"]
