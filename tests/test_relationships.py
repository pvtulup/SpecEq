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
    assert a.relation_reason and a.relation_reason == b.relation_reason
    assert a.to_dict()["relation_reason"] == a.relation_reason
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
    assert result.relation_reason == "Same model, different color, ram, storage."


@pytest.mark.parametrize(
    ("left", "right", "relation", "reason"),
    [
        (
            "EAN-13 4006381333931 SKU A123",
            "GTIN-14 04006381333931 SKU B123",
            "same",
            "Matching GTIN",
        ),
        ("UPC 036000291452", "GTIN 00036000291452", "same", "Matching GTIN"),
        ("EAN 96385074", "GTIN-8 96385074", "same", "Matching GTIN"),
        ("GTIN 4006381333931 MPN A1", "EAN 5901234123457 MPN A1", "unknown", "Different GTIN"),
        ("iPhone 15 EAN 4006381333931", "iPhone 15 EAN 5901234123457", "unknown", "Different GTIN"),
        ("EAN 4006381333931 EAN 5901234123457", "EAN 4006381333931", "unknown", "Multiple GTIN"),
        (
            "EAN 4006381333931 128GB",
            "EAN 4006381333931 256GB",
            "unknown",
            "Matching GTIN conflicts with storage",
        ),
        ("MPN: Ab-123 SKU 01", "P/N ab-123 SKU 02", "same", "Matching MPN"),
        ("MPN A-123 SKU 01", "part no. A123 SKU 01", "unknown", "Different MPN"),
        ("Apple MPN A123", "Samsung MPN A123", "unknown", "Matching MPN conflicts"),
        ("SKU 00123", "Артикул 123", "unknown", "Different SKU"),
        ("SKU 00123", "Артикул 00123", "same", "Matching SKU"),
        ("SKU 00123", "MPN 00123", "unknown", "No shared"),
        ("SKU 11 SKU 12", "SKU 11", "unknown", "Multiple SKU"),
        ("iPhone 15 128GB SKU 01", "iPhone 15 256GB SKU 01", "variant", "different storage"),
        ("iPhone 15 SKU 01", "case for iPhone 15 SKU 01", "accessory", "Accessory targets"),
        ("EAN 4006381333932 SKU 012", "SKU 012", "same", "Matching SKU"),
    ],
)
def test_identifier_priority(left, right, relation, reason):
    for pair in ((left, right), (right, left)):
        r = compare_products(*pair)
        assert r.relation == relation
        assert reason in r.relation_reason


@pytest.mark.parametrize(
    "title",
    [
        "EAN 4006381333932",
        "GTIN 00000000",
        "EAN-8 4006381333931",
        "GTIN 1234567",
        "GTIN 123456789012345",
    ],
)
def test_invalid_barcode_alone_is_not_identity(title):
    assert compare_products(title, title).relation == "unknown"
