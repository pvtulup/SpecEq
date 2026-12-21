import json

import pytest

from speceq import Parser, compare, compare_many, compare_products, parse
from speceq._rules.parsing import _EVALUATION_CACHE
from speceq._rules.series import _series_sig
from speceq.integrations import compare_dataframe, compare_product_dataframe


def test_applied_rules_are_observed_not_just_configured():
    opts = dict(
        ignore=["color", "grade"], required="diagonal", tolerance={"diagonal": 0.2, "mass": 1}
    )
    a, b = "Monitor 23.8 inch Black", "Monitor 24 inch White"
    expected = {"ignored": ["color"], "required": ["diagonal"], "tolerance": {"diagonal": 0.2}}
    for r in (
        compare(a, b, **opts),
        compare_products(a, b, **opts),
        compare_products(b, a, **opts),
    ):
        assert r.applied_rules == expected
        assert json.loads(json.dumps(r.to_dict()))["applied_rules"] == expected
    assert compare(a, a, tolerance={"diagonal": 1}).applied_rules == {}
    assert "applied_rules" not in compare(a, a).to_dict()
    assert compare(a, "monitor", required="mass").applied_rules == {"required": ["mass"]}


def test_compact_sizes():
    assert parse("EU42").get("shoe_size") == "42 EU"


def test_stream_result_snapshot():
    first, second = compare_many(
        "red 1 kg", ["blue 999g"] * 2, ignore="color", tolerance={"mass": 1}
    )
    first.applied_rules.clear()
    assert second.applied_rules == {"ignored": ["color"], "tolerance": {"mass": 1}}


@pytest.mark.parametrize(("small", "large"), [("mW", "MW"), ("мВт", "МВт")])
def test_power_prefixes(small, large):
    assert compare(f"1 {small}", f"1 {large}").has_conflict
    assert compare(f"1000{small}", "1 W").is_match
    assert compare(f"1{large}", "1000 kW").is_match
    assert compare(f"1 {small} - 1 {large}", "1 W").is_match
    assert parse(f"1{small}").get("power") == "0.001 W"
    assert parse(f"1{large}").get("power") == "1000000 W"
    assert compare_products(f"1{large}", f"1{small}").differences == ["power"]


def test_symbols_are_explicit():
    p = Parser(
        attributes={"voltage": {"unit": "V", "units": {"mV": 0.001, "MV": 1000000, "мВ": 0.001}}}
    )
    assert p.compare("1 mV", "1 MV").has_conflict
    assert p.compare("1 мВ", "0.001 V").is_match
    assert p.compare("0.001 V - 1 MV", "1000mV").is_match
    assert p.parse("1 mv").get("voltage") is None
    assert p.parse("1 MV").get("voltage") == "1000000 V"
    assert p.parse("1 kg").get("mass") == "1000 g"
    assert parse("1 KG").get("mass") == "1000 g"


@pytest.mark.parametrize("backend", ["pandas", "polars"])
def test_custom_frame(backend):
    lib = pytest.importorskip(backend)
    parser = Parser(
        attributes={"pressure": {"unit": "bar", "units": {"kPa": 0.01}}},
        categories={"pump": ["насос"], "compressor": ["компрессор"]},
    )
    data = lib.DataFrame(
        {
            "a": ["насос 8 bar", "насос 8 bar", None, "насос 8 bar"],
            "b": ["насос 790 kPa", "насос 700 kPa", "a", "насос 790 kPa"],
        }
    )
    for fn in (compare_dataframe, compare_product_dataframe):
        out = fn(
            data,
            "a",
            "b",
            parser=parser,
            prefix="x_",
            required="pressure",
            tolerance={"pressure": 0.1},
        )
        assert list(out["x_status"]) == ["match", "conflict", "unknown", "match"]
        assert out["x_reason"][1] == "pressure"
        with pytest.raises(ValueError):
            fn(data, "a", "b", required="pressure")
    mixed = lib.DataFrame({"left": ["насос 8 bar"], "right": ["компрессор 800 kPa"]})
    assert compare_product_dataframe(mixed, parser=parser)["differences"][0] == "category"


def test_reuse_is_pair_local(monkeypatch):
    assert _EVALUATION_CACHE.get() is None
    import speceq._rules.series as series

    seen = []
    original = series._series_sig_uncached

    def spy(text):
        seen.append(text)
        return original(text)

    monkeypatch.setattr(series, "_series_sig_uncached", spy)
    compare_products("RTX 4060", "RTX 4060")
    assert len(seen) == 1
    assert _EVALUATION_CACHE.get() is None
    assert _series_sig("rtx 4060")
    assert len(seen) == 2
