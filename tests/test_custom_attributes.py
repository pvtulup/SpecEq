from decimal import Decimal, localcontext

import pytest

from speceq import Parser, compare, compare_products, parse


@pytest.fixture
def parser():
    return Parser(
        brands={"Acme": ["акме"]},
        categories={"compressor": ["компрессор"], "pump": ["насос"]},
        attributes={
            "pressure": {"unit": "bar", "units": {"бар": 1, "kPa": 0.01, "MPa": 10}},
            "voltage": {"unit": "V", "units": {"В": 1, "mV": 0.001, "kV": 1000}},
        },
    )


def test_parse_and_convert(parser):
    p = parser.parse("Компрессор Акме 0,8 MPa 220 В 1.5 kW")
    assert (p.category, p.brand) == ("compressor", "Acme")
    assert p.get("pressure") == "8 bar"
    assert p.get("voltage") == "220 V"
    assert p.get("power") == "1500 W"
    assert p.to_dict()["attributes"]["pressure"] == "8 bar"
    assert all(s.source in p.normalized for s in p.specs)
    assert [i.get("pressure") for i in parser.parse_many(["800kPa", "8бар", "8 bar"])] == [
        "8 bar"
    ] * 3
    assert parser.parse("X-800KPA 2barrel").get("pressure") is None
    assert parser.parse("6 bar 8 bar").get("pressure") is None


def test_comparison_evidence(parser):
    a, b = "Компрессор 8 бар", "Компрессор 800 kPa"
    assert parser.compare(a, b).is_match
    assert parser.compare_products(a, b).is_match
    r = parser.compare_products("Компрессор 8 бар", "Компрессор 790 kPa")
    assert r.differences == ["pressure"]
    assert r.conflicts[0].expected[0].source == "8 бар"
    assert r.conflicts[0].actual[0].source == "790 kPa"
    assert r.conflicts[0].actual[0].value == "7.9"
    for first, second in [(a, "Компрессор 790 kPa"), ("Компрессор 790 kPa", a)]:
        result = parser.compare_products(
            first, second, tolerance={"pressure": 0.1}, required=["pressure"]
        )
        assert result.is_match and result.differences == [] and result.relation == "unknown"
    assert parser.compare_products(a, "Насос 800kPa").has_conflict
    assert parser.compare_products("Acme 800kPa", "Акме 8 бар").is_match


def test_policy_and_batches(parser):
    assert parser.compare("8 bar 220 V", "0.8MPa 110 V", ignore="voltage").is_match
    assert parser.compare("8 bar 220 V", "0.8MPa 110 V").has_conflict
    assert parser.compare("8 bar", "800kPa", required="voltage").is_unknown
    assert parser.compare_products("8 bar", "8 bar", required="voltage").is_unknown
    assert parser.compare_products("8 bar", "790 kPa", tolerance={"pressure": 0.099}).has_conflict
    stream = parser.compare_many(
        "8 bar", iter(["790kPa", "7 bar", "compressor", "790kPa"]), tolerance={"pressure": 0.1}
    )
    assert [r.status for r in stream] == ["match", "conflict", "unknown", "match"]
    with pytest.raises(ValueError, match="pressure"):
        parser.compare("8 bar", "8 bar", ignore="pressure", required="pressure")


def test_linear_constraints(parser):
    assert parser.compare("от 7 бар до 0.9 MPa", "800kPa").is_match
    assert parser.compare("7-9 bar", "1000 kPa").has_conflict
    assert parser.compare(">=8 bar", "790 kPa", tolerance={"pressure": 1}).has_conflict
    assert parser.compare("220 or 240 V", "0.24kV").is_match
    assert parser.parse("at least 800 kPa").get("pressure") is None


def test_precision_and_literal_symbols():
    parser = Parser(
        attributes={
            "speed": {"unit": "m/s", "units": {"ft/s": Decimal("0.3048")}},
            "rotation": {"unit": "rpm", "units": {"об/мин": 1}},
            "charge": {"unit": "%"},
            "other": {"unit": "u.+"},
        }
    )
    with localcontext() as ctx:
        ctx.prec = 2
        assert parser.parse("3ft/s").get("speed") == "0.9144 m/s"
    assert parser.parse("1000 об/мин").get("rotation") == "1000 rpm"
    assert parser.parse("78%").get("charge") == "78 %"
    assert parser.parse("12u.+").get("other") == "12 u.+"
    assert parser.parse("12uABC").get("other") is None


def test_no_global_changes():
    factors = {"kPa": 0.01}
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": factors}})
    factors["kPa"] = 42
    second = Parser(attributes={"pressure": {"unit": "Pa", "units": {"kPa": 1000}}})
    for p, value in [(parser, "8 bar"), (second, "800000 Pa"), (parser, "8 bar")]:
        assert p.parse("800 kPa").get("pressure") == value
    assert parse("800 kPa").get("pressure") is None
    with pytest.raises(ValueError, match="pressure"):
        compare("8 bar", "7 bar", required="pressure")
    assert Parser().compare_products("SSD 1 TB", "SSD 1000 GB") == compare_products(
        "SSD 1 TB", "SSD 1000 GB"
    )


@pytest.mark.parametrize(
    "config",
    [
        {"mass": {"unit": "b"}},
        {"model": {"unit": "b"}},
        {"": {"unit": "b"}},
        {"pressure": {}},
        {"pressure": {"unit": " "}},
        {"pressure": {"unit": "bar", "offset": 10}},
        {"pressure": {"unit": "bar", "units": {"bar": 2}}},
        {"pressure": {"unit": "bar", "units": {"MPa": 10}}, "other": {"unit": "MPa"}},
        {"pressure": {"unit": "bar", "units": {"kg": 1}}},
        {"pressure": {"unit": "GB"}},
        {"pressure": {"unit": "Stück"}},
        {"pressure": {"unit": "bar", "units": {"UDS": 2}}},
        {"pressure": {"unit": "bar"}, "second": {"unit": "bar"}},
    ],
)
def test_invalid_config(config):
    with pytest.raises(ValueError):
        Parser(attributes=config)


@pytest.mark.parametrize("factor", [0, -1, float("inf"), float("nan"), True, "2", None])
def test_invalid_factor(factor):
    with pytest.raises((TypeError, ValueError), match="pressure"):
        Parser(attributes={"pressure": {"unit": "bar", "units": {"kPa": factor}}})
