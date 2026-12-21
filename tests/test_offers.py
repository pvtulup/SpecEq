import pytest

from speceq import compare_products, parse
from speceq.integrations import compare_product_dataframe


@pytest.mark.parametrize(
    ("title", "extras"),
    [
        ("iPhone 15 + чехол", "case"),
        ("iPhone 15+чехол", "case"),
        ("iPhone 15 с чехлом", "case"),
        ("iPhone 15 with a case", "case"),
        ("iPhone 15 (чехол в комплекте)", "case"),
        ("iPhone 15 + зарядка", "charger"),
        ("iPhone 15 + case + charger", "case + charger"),
        ("iPhone 15 + charger, case", "case + charger"),
        ("iPhone 15 + чехол и защитное стекло", "case + protector"),
        ("iPhone 15 + cable SKU 012", "cable"),
    ],
)
def test_bundles(title, extras):
    item = parse(title)
    assert (item.category, item.model, item.compatible_with) == ("phone", "iPhone 15", None)
    assert item.get("bundle") == extras
    assert all(s.source in item.normalized for s in item.specs)
    a = compare_products("iPhone 15", title)
    b = compare_products(title, "iPhone 15")
    assert a.relation == b.relation == "bundle"
    assert a.differences == b.differences == ["bundle"]
    assert a.conflicts[0].actual == b.conflicts[0].expected
    assert a.conflicts[0].actual[0].source in title


@pytest.mark.parametrize(
    ("a", "b", "relation"),
    [
        ("iPhone 15 + charger + case", "iPhone 15 + чехол + зарядка", "same"),
        ("iPhone 15 + case", "iPhone 15 + charger", "bundle"),
        ("iPhone 15 + case", "iPhone 15 Pro", "related"),
        ("iPhone 15 + case", "case for iPhone 15", "accessory"),
        ("iPhone 15 GTIN 4006381333931", "iPhone 15 + case GTIN 4006381333931", "unknown"),
        ("iPhone 15 SKU A123", "iPhone 15 + case SKU A123", "bundle"),
        ("Galaxy S24+", "Galaxy S24+ + case", "bundle"),
        ("Galaxy S24+", "Galaxy S24+ case", "accessory"),
        ("Galaxy S24", "case for Galaxy S24/S24+", "unknown"),
        ("iPhone 15", "case for iPhone 15/16", "unknown"),
        ("iPhone 15", "iPhone 15 or 16", "unknown"),
        ("iPhone 15 8/64", "iPhone 15 8/128", "variant"),
        ("iPhone 15 new", "iPhone 15 new/used", "unknown"),
        ("iPhone 15 new", "iPhone 15 not new", "unknown"),
        ("iPhone 15 used", "iPhone 15 б/у", "same"),
        ("iPhone 15", "iPhone 15 open box", "unknown"),
        ("iPhone 15 Grade A", "iPhone 15 Grade A Grade B", "unknown"),
    ],
)
def test_offers(a, b, relation):
    for pair in ((a, b), (b, a)):
        assert compare_products(*pair).relation == relation


@pytest.mark.parametrize(
    ("a", "b", "field"),
    [
        ("new", "refurbished", "condition"),
        ("новый", "б/у", "condition"),
        ("new", "open box", "condition"),
        ("new", "like new", "condition"),
        ("новый", "как новый", "condition"),
        ("новый", "вскрытая упаковка", "condition"),
        ("used Grade A", "used Grade B", "grade"),
    ],
)
def test_condition_variants(a, b, field):
    result = compare_products("iPhone 15 " + a, "iPhone 15 " + b)
    assert result.relation == "variant"
    assert result.differences == [field]
    assert field in result.relation_reason


def test_ambiguous_model():
    assert parse("чехол для iPhone 15/16").compatible_with is None
    assert parse("iPhone 15 or 16").model is None
    assert parse("Galaxy S24+").model == "Galaxy S24 Plus"
    assert parse("case for iPhone 15 + charger").get("bundle") is None
    assert parse("iPhone 15 without charger").get("bundle") is None
    assert parse("iPhone 15 open-box").get("condition") == "open_box"
    assert parse("New Balance").get("condition") is None


@pytest.mark.parametrize("backend", ["pandas", "polars"])
def test_product_columns(backend):
    lib = pytest.importorskip(backend)
    out = compare_product_dataframe(
        lib.DataFrame(
            {
                "left": ["iPhone 15", "iPhone 15 new"],
                "right": ["iPhone 15 + charger", "iPhone 15 open box"],
            }
        )
    )
    assert list(out["relation"]) == ["bundle", "variant"]
    assert list(out["differences"]) == ["bundle", "condition"]
