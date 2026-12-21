from decimal import Decimal, localcontext

import pytest

from speceq import compare, compare_many, compare_products
from speceq.integrations import compare_dataframe, compare_product_dataframe


def test_monitor_policy():
    a, b = "Monitor 23.8 inch Black", "Monitor 24 inch White"
    assert compare_products(a, b).differences == ["color", "diagonal"]
    for left, right in ((a, b), (b, a)):
        r = compare_products(left, right, ignore=["color"], tolerance={"diagonal": 0.2})
        assert r.is_match and r.differences == []
        assert [c.attribute for c in r.checks] == ["category", "diagonal"]
        assert r.checks[1].expected[0].source in left
        assert r.checks[1].actual[0].source in right
        assert compare_products(
            left, right, ignore="color", tolerance={"diagonal": 0.199}
        ).has_conflict
    assert compare_products(a, b).has_conflict


@pytest.mark.parametrize(
    ("a", "b", "attr", "limit"),
    [
        ("1 kg", "995 g", "mass", 5),
        ("0.5 L", "501 ml", "volume", 1),
        ("1 kW", "1005 W", "power", 5),
        ("SSD 1 TB", "SSD 990 GB", "storage", 10),
        ("16 GB RAM", "15 GB RAM", "ram", 1),
        ("120 Hz", "119 Hz", "frequency", 1),
        ("3 pcs", "4 pcs", "count", 1),
        ("5000 mAh", "4900 mAh", "battery", 100),
        ("23.8 inch", "24 inch", "diagonal", Decimal("0.2")),
    ],
)
def test_absolute_tolerance(a, b, attr, limit):
    with localcontext() as ctx:
        ctx.prec = 2
        for left, right in ((a, b), (b, a)):
            assert compare(left, right, tolerance={attr: limit}).is_match
            assert compare(left, right, tolerance={attr: 0}).has_conflict


def test_strict_limits_and_ambiguous_values():
    assert compare("at least 500 W", "499 W", tolerance={"power": 5}).has_conflict
    assert compare("128 or 256 GB", "255 GB", tolerance={"storage": 1}).has_conflict
    assert compare("SSD 128GB 256GB", "SSD 256 GB", tolerance={"storage": 128}).is_unknown
    assert compare("1 kg", "tea", tolerance={"mass": 500}).is_unknown
    assert compare("red", "white", ignore="color").is_unknown


def test_required_presence():
    assert compare("iPhone 15", "iPhone 15 128GB", required="storage").is_match
    assert compare("iPhone 15", "iPhone 15 128GB 256GB", required="storage").is_unknown
    assert compare("coffee 1kg", "coffee 1kg", required=["color"]).is_unknown
    assert compare("coffee 1kg", "coffee 2kg", required=["color"]).has_conflict
    for a, b in (
        ("iPhone 15", "iPhone 15"),
        ("iPhone 15 128GB", "iPhone 15"),
        ("SKU 012", "SKU 012"),
    ):
        for left, right in ((a, b), (b, a)):
            r = compare_products(left, right, required=["storage"])
            assert r.is_unknown and r.relation == "unknown"
            assert "storage" in r.relation_reason
            assert r.differences == []
    assert compare_products(
        "SSD 1TB", "SSD 999GB", required="storage", tolerance={"storage": 1}
    ).is_match


def test_ignored_values_and_context():
    assert compare("iPhone 15/128", "iPhone 16/256", ignore="storage").has_conflict
    assert compare_products("iPhone 15 black", "iPhone 15 white", ignore="color").relation == "same"
    assert compare_products("iPhone 15 new", "iPhone 15 used", ignore="condition").is_match
    assert compare_products("Galaxy S24 8/128", "Galaxy S24 8/256", ignore="storage").is_match
    r = compare_products("Galaxy S24 8/128", "Galaxy S24 12/256", ignore="storage")
    assert r.differences == ["ram"]
    assert compare_products("iPhone 15/256GB", "iPhone 15/256GB", required="ram").is_unknown


def test_derived_totals():
    a, b = "water 6x500ml", "water 6x499ml"
    assert compare(a, b, ignore="volume").is_match
    assert compare(a, b, tolerance={"volume": 1}).is_match
    assert compare(a, b, tolerance={"volume": 1, "total_volume": 5}).has_conflict
    assert compare(a, b, ignore="volume", required="total_volume").has_conflict


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"ignore": "colour"}, ValueError),
        ({"required": ["foo"]}, ValueError),
        ({"ignore": ["color"], "required": ["color"]}, ValueError),
        ({"ignore": "mass", "tolerance": {"mass": 1}}, ValueError),
        ({"tolerance": {"color": 5}}, ValueError),
        ({"tolerance": {"power": -1}}, ValueError),
        ({"tolerance": {"power": float("inf")}}, ValueError),
        ({"tolerance": {"power": float("nan")}}, ValueError),
        ({"tolerance": {"power": True}}, TypeError),
        ({"tolerance": {"power": "1"}}, TypeError),
        ({"tolerance": 1}, TypeError),
    ],
)
def test_invalid_options(options, error):
    for method in (compare, compare_products):
        with pytest.raises(error):
            method("1kg", "2kg", **options)
    with pytest.raises(error):
        list(compare_many("1kg", [], **options))


def test_batch_settings():
    out = compare_many(
        "red 1kg",
        ["white 998g", "blue 1kg", "1kg", "white 998g"],
        ignore=iter(["color"]),
        tolerance={"mass": 2},
        required="mass",
    )
    assert [r.status for r in out] == ["match"] * 4


@pytest.mark.parametrize("backend", ["pandas", "polars"])
def test_frame_policy(backend):
    lib = pytest.importorskip(backend)
    df = lib.DataFrame(
        {
            "a": ["monitor 23.8 inch red", "monitor", "monitor 23.8 inch red"],
            "b": ["monitor 24 inch white", "monitor", "monitor 24 inch white"],
        }
    )
    for method in (compare_dataframe, compare_product_dataframe):
        out = method(
            df,
            "a",
            "b",
            prefix="x_",
            ignore=iter(["color"]),
            tolerance={"diagonal": 0.2},
            required="diagonal",
        )
        assert list(out["x_status"]) == ["match", "unknown", "match"]
        assert "diagonal" in out["x_reason"][1]
        assert ("x_relation" in out.columns) == (method is compare_product_dataframe)
