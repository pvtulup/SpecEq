import json

import pytest

from speceq import ProductResult, Result, compare, compare_products


@pytest.mark.parametrize(
    ("left", "right", "relation"),
    [
        ("iPhone 15 128GB", "Айфон 15 128ГБ", "same"),
        ("SKU: 001234", "Артикул: 001234", "same"),
        ("Samsung Galaxy A55", "Samsung Galaxy A55", "same"),
        ("iPhone 15 128GB", "iPhone 15 256GB", "variant"),
        ("iPhone 15 black", "iPhone 15 white", "variant"),
        ("Samsung Galaxy S24 8/128", "Samsung Galaxy S24 8/256", "variant"),
        ("SSD Samsung 980 PRO 1TB", "SSD Samsung 980 PRO 2TB", "variant"),
        ("iPhone 15", "iPhone 15 Pro", "related"),
        ("RTX 4060", "RTX 4060 Ti", "related"),
        ("iPhone 15", "Чехол для iPhone 15", "accessory"),
        ("iPhone 15", "Schutzglas iPhone 15", "accessory"),
        ("iPhone 15", "Чехол для iPhone 14", "incompatible"),
        ("Galaxy S24 Ultra", "case for Samsung Galaxy S24", "incompatible"),
        ("Galaxy S24", "case for Galaxy S24+", "incompatible"),
        ("Galaxy S24", "case for Galaxy S24 FE", "incompatible"),
        ("iPhone 15", "Samsung Galaxy S24", "unrelated"),
        ("SSD 1 TB", "HDD 1 TB", "unrelated"),
        ("coffee 1kg", "чай 1kg", "unrelated"),
        ("Смартфон Apple", "iPhone 15", "unknown"),
        ("iPhone 15", "iPhone 15 128GB", "unknown"),
        ("iPhone 15", "iPhone 15 8/128", "unknown"),
        ("iPhone 15", "case for iPhone 15/16", "unknown"),
        ("iPhone 15", "case for iPhone 15 and iPhone 14", "unknown"),
        ("case for iPhone 15", "case for iPhone 15", "unknown"),
        ("case", "iPhone 15", "unknown"),
        ("SSD 1 TB", "SSD 1000 GB", "unknown"),
        ("iPhone 15 SKU: A123", "iPhone 15 SKU: B123", "unknown"),
        ("iPhone 15 128 or 256 GB", "iPhone 15 128 GB", "unknown"),
        ("", "", "unknown"),
    ],
)
def test_relationship(left, right, relation):
    a = compare_products(left, right)
    b = compare_products(right, left)
    assert isinstance(a, ProductResult) and isinstance(a, Result)
    assert a.relation == b.relation == relation
    assert a.differences == b.differences
    assert a.status == b.status
    assert json.loads(json.dumps(a.to_dict()))["relation"] == relation


def test_differences():
    result = compare_products("iPhone 15 black 8/128 GB", "iPhone 15 white 12/256 GB")
    assert result.has_conflict and result.relation == "variant"
    assert result.differences == ["color", "ram", "storage"]
    assert result.to_dict()["differences"] == result.differences
    assert compare_products("iPhone 15", "iPhone 15 black").differences == []
    assert compare_products("SSD 1 TB", "SSD 1000 GB").is_match
    assert "relation" not in compare("SSD", "SSD 1 TB").to_dict()
