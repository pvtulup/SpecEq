import json

import pytest

from speceq import Parser, compare_products, normalize, parse


def test_product_card():
    a = {
        "title": "SSD 512GB",
        "brand": "Samsung",
        "model": "990 Pro",
        "attributes": {"storage": "1 TB"},
    }
    b = {
        "title": "SSD",
        "brand": "samsung",
        "model": "990 Pro",
        "attributes": {"storage": "1000 GB"},
    }
    before = json.dumps(a)
    result = compare_products(a, b)
    assert result.is_match and result.relation == "same"
    assert result.features(a, b)["brand.exact"] == 1
    assert json.dumps(a) == before
    b["attributes"] = {"storage": "500 GB"}
    result = compare_products(a, b)
    assert result.relation == "variant"
    assert result.differences == ["storage"]
    assert compare_products(a, b, ignore=["storage"]).is_match
    assert json.loads(json.dumps(result.to_dict()))["differences"] == ["storage"]


def test_memory_roles():
    a = {"model": "Z1", "attributes": {"ram": "8 GB", "storage": "16 GB"}}
    b = {"model": "Z1", "attributes": {"ram": "8 GB", "storage": "128 GB"}}
    assert compare_products(a, b).differences == ["storage"]
    assert compare_products(
        a, {"model": "Z1", "attributes": {"ram": "16 GB", "storage": "16 GB"}}
    ).differences == ["ram"]


def test_custom_cards():
    parser = Parser(attributes={"fluxx": {"unit": "uxx", "units": {"kuxx": 1000}}})
    a = {"model": "B1", "attributes": {"fluxx": "1 kuxx"}}
    b = {"model": "B1", "attributes": {"fluxx": "999 uxx"}}
    assert parser.compare_products(a, b).differences == ["fluxx"]
    assert parser.compare_products(a, b, tolerance={"fluxx": 1}).is_match
    assert parser.compare_products(a, a, required=["mass"]).is_unknown


def test_mixed():
    p = parse("iPhone 15 128GB")
    assert compare_products(p, p.original).relation == "same"
    assert compare_products(p, {"title": "iPhone 15 256GB"}).relation == "variant"


def test_identifiers():
    a = {"gtin": "4006381333931", "sku": "A01", "mpn": "AB-12"}
    b = {"gtin": "04006381333931", "sku": "B02", "mpn": "ab-12"}
    result = compare_products(a, b)
    assert result.relation == "same" and "GTIN" in result.relation_reason
    row = result.features(a, b)
    assert row["gtin.exact"] == row["mpn.exact"] == 1
    assert row["sku.exact"] == 0
    assert compare_products(a, dict(a, gtin="5012345678900")).relation == "unknown"


def test_card_features():
    a = {"title": "Camera AB-123", "description": "body only"}
    b = {"title": "Digital camera", "description": "Camera body AB123 2 TB"}
    result = compare_products(a, b)
    assert result == compare_products(a, dict(b, description=None))
    row = result.features(a, b)
    assert row == compare_products(b, a).features(b, a)
    assert row["description.jaccard"] > 0
    assert row["codes.longest_shared"] == 5
    assert result.relation == "unknown"
    with pytest.raises(TypeError):
        result.features(a)


@pytest.mark.parametrize(
    ("data", "error"),
    [
        ({"gtin": "4006381333932"}, ValueError),
        ({"model": 12}, TypeError),
        ({"name": "Phone"}, ValueError),
        ({"attributes": []}, TypeError),
        ({"attributes": {"storage": "2 kg"}}, ValueError),
        ({"attributes": {"storage": 128}}, TypeError),
    ],
)
def test_bad_card(data, error):
    with pytest.raises(error):
        compare_products(data, "Phone")


def test_unit_boundary():
    assert "2600X" in normalize("Ryzen 5 2600X 3.6GHz")
    assert "×" in normalize("2x8GB")


def test_product_numeric_context():
    left = "RX-7600 Max"
    right = "GPU RX 7600 Max 8 GB"
    row = compare_products(left, right).features(left, right)
    assert row == compare_products(right, left).features(right, left)
    assert row["detail.number_containment"] == row["detail.word_containment"] == 1
    assert row["detail.longest_shared"] == 4
    assert row["detail.longest_unshared"] == 1
    assert row["detail.context_shared"] == 1
    assert row["detail.context_conflicts"] == 0
    other = "RX 7800 Max"
    changed = compare_products(left, other).features(left, other)
    assert changed["detail.context_conflicts"] == 1
    assert changed["detail.context_jaccard"] == 0


def test_product_detail_empty():
    a, b = {"brand": "Acme"}, {"title": "Camera"}
    row = compare_products(a, b).features(a, b)
    assert all(value == 0 for key, value in row.items() if key.startswith("detail."))


def test_product_category_hints():
    left, right = "Mouse MX-104", "Мышь MX-104"
    row = compare_products(left, right).features(left, right)
    assert row["category.available"] == row["category.exact"] == row["category.has.mouse"] == 1
    assert row == compare_products(right, left).features(right, left)
    assert not parse(left).category
    for other in ("Keyboard mouse kit", "MX-104"):
        row = compare_products(left, other).features(left, other)
        assert row["category.one_missing"] == 1
        assert row["category.exact"] == row["category.available"] == 0


def test_product_categories_prioritize_metadata():
    a = {"category": "Custom", "title": "Keyboard"}
    b = {"category": "CUSTOM", "title": "Toner"}
    row = compare_products(a, b).features(a, b)
    assert row["category.exact"] == 1
    assert not any(key.startswith("category.has.") for key in row)
    b["category"] = "mouse"
    row = compare_products(a, b).features(a, b)
    assert row["category.available"] == 1 and row["category.exact"] == 0
    assert row["category.has.mouse"] == 1
