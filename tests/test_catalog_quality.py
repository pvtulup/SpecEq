import json

import pytest

from speceq import Parser, compare_products, enrich, profile, validate


def test_conflicting_card():
    card = {
        "title": "Apple iPhone 15 Pro 256GB Black",
        "brand": "Samsung",
        "attributes": {"storage": "128 GB", "color": None},
        "description": "256 GB",
    }
    before = json.dumps(card)
    report = validate(card, required=["brand", "color", "ram", "title"])
    assert report["missing"] == ["color", "ram"]
    assert report["conflicts"] == {
        "brand": {"title": "Apple", "card": "Samsung"},
        "storage": {"title": "256 GB", "description": "256 GB", "card": "128 GB"},
    }
    assert report["suggestions"]["color"] == "black"
    result = enrich(card)
    assert result["brand"] == "Samsung"
    assert result["attributes"] == {"storage": "128 GB", "color": "black"}
    assert json.dumps(card) == before
    assert enrich(result) == result


def test_units_and_required():
    card = {"title": "1 TB", "attributes": {"storage": "1000 GB"}}
    assert validate(card, required=["storage"])["quality_score"] == 1
    assert validate(card, required=["storage", "mass"])["quality_score"] == 0.5
    assert validate("1 TB", required=["storage"])["missing"] == ["storage"]
    assert validate({})["quality_score"] is None
    assert validate({}, required=["title"])["quality_score"] == 0
    assert enrich({"description": "черный 256 ГБ"})["attributes"]["storage"] == "256 GB"


@pytest.mark.parametrize(
    "text,field",
    [("Black or Red", "color"), ("128 GB or 256 GB", "storage"), ("at least 128 GB", "storage")],
)
def test_ambiguous(text, field):
    assert field in validate(text)["ambiguous"]
    assert field not in enrich(text).get("attributes", {})


def test_model_code_is_not_a_seller_sku():
    title = "Sony WH-1000XM5"
    assert "sku" not in enrich(title)
    assert not validate({"title": title, "sku": "SHOP-123"})["conflicts"]


def test_invalid_and_codes():
    card = {
        "gtin": "123",
        "title": "SSD 256 GB",
        "attributes": {"storage": "128 kg", "mass": "0 kg"},
    }
    assert validate(card)["invalid"] == ["gtin", "mass", "storage"]
    assert enrich(card)["attributes"] == card["attributes"]
    assert enrich("GTIN 4006381333931")["gtin"] == "04006381333931"
    assert validate({"title": "SKU AX-12", "sku": "AX-13"})["conflicts"]["sku"]["title"] == "AX-12"


@pytest.mark.parametrize(
    "text",
    [
        "Monitor 27 inch IPS 144 Hz 4K",
        "2 x 500 ml",
        "Laptop 16 GB RAM 512 GB SSD",
        "телефон 256 ГБ",
        "手機 128 GB",
    ],
)
def test_round_trip(text):
    result = enrich(text)
    assert not validate(result)["invalid"]
    assert enrich(result) == result
    assert not compare_products(result, result).has_conflict


def test_profile():
    cards = [
        "phone 100 g",
        {"title": "phone", "attributes": {"mass": "0.2 kg"}},
        {"title": "phone 1 kg", "attributes": {"mass": "300 g"}},
        "phone",
        "laptop 15 kg",
        "unknown",
    ]
    result = profile(iter(cards))
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert result["phone"]["count"] == 4
    assert result["phone"]["fields"]["mass"] == {
        "count": 2,
        "filled": 2,
        "coverage": 0.5,
        "invalid": 0,
        "conflicts": 1,
        "ambiguous": 0,
        "ranges": {"g": [100, 200]},
    }
    assert result[""]["count"] == 1
    assert profile([]) == {}
    report = validate("phone 15 kg", reference=result)
    assert report["outliers"] == ["mass"]
    assert "mass" not in report["suggestions"]
    assert "mass" not in enrich("phone 15 kg", reference=result).get("attributes", {})
    assert not validate("phone 100 g", reference=result)["outliers"]
    assert not validate("laptop 15 kg", reference=result)["outliers"]
    assert not validate("15 kg", reference=result)["outliers"]


def test_profile_blocks():
    assert profile("phone 2 kg" for _ in range(2050))["phone"]["fields"]["mass"]["count"] == 2050


def test_custom():
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
    card = {"title": "2 MPa", "category": "pump", "attributes": {"pressure": "20 bar"}}
    assert not validate(card, parser=parser)["conflicts"]
    assert enrich("2 MPa", parser=parser)["attributes"] == {"pressure": "20 bar"}
    assert profile([card], parser=parser)["pump"]["fields"]["pressure"]["ranges"] == {
        "bar": [20, 20]
    }


@pytest.mark.parametrize(
    "func,arg,error",
    [
        (profile, "title", TypeError),
        (profile, {}, TypeError),
        (validate, {"title": 42}, TypeError),
        (enrich, {"attributes": []}, TypeError),
        (validate, {"storage": "1 TB"}, ValueError),
        (validate, {"attributes": {"foo": "123"}}, ValueError),
    ],
)
def test_bad_input(func, arg, error):
    with pytest.raises(error):
        func(arg)


def test_bad_options():
    with pytest.raises(TypeError):
        validate("phone", required="brand")
    with pytest.raises(ValueError):
        validate("phone", required=["typo"])
    with pytest.raises(ValueError):
        validate(
            "phone 15 kg", reference={"phone": {"fields": {"mass": {"ranges": {"g": [2, 1]}}}}}
        )


def test_inferred_requirements_and_explicit_override():
    cards = [{"category": "phone", "sku": str(i), "title": "black 256 GB"} for i in range(27)]
    cards += [{"category": "phone", "title": "black", "attributes": {"color": "red"}}] * 3
    cards += ["laptop 15 inch"] * 29
    ref = profile(iter(cards))
    assert ref["phone"]["required"] == ["color", "storage"]
    assert ref["laptop"]["required"] == []
    assert profile(cards, required_coverage=0.91)["phone"]["required"] == []
    assert profile(["128 GB"] * 50)[""]["required"] == []
    card = {"category": "phone", "title": "Black 256 GB"}
    assert validate(card, reference=ref)["missing"] == ["color", "storage"]
    assert validate(card, reference=ref, required=["brand"])["missing"] == ["brand"]
    assert validate(card, reference=ref, required=[])["missing"] == []
    assert not validate(enrich(card, reference=ref), reference=ref)["missing"]
    assert not validate("laptop", reference=ref)["missing"]


def test_contaminated_reference():
    cards = [f"phone {i} g" for i in range(150, 190)] + ["phone 15 kg"]
    ref = json.loads(json.dumps(profile(cards), allow_nan=False))
    mass = ref["phone"]["fields"]["mass"]
    assert mass["ranges"] == {"g": [150, 15000]}
    factor = (180 / 160) ** 1.5
    assert mass["bounds"]["g"] == pytest.approx([160 / factor, 180 * factor])
    for value in (135, 150, 214):
        assert validate(f"phone {value} g", reference=ref)["outliers"] == []
    for value in ("134 g", "215 g", "5 kg"):
        card = {"title": f"phone {value}"}
        report = validate(card, reference=ref)
        assert report["outliers"] == ["mass"]
        assert "mass" not in report["suggestions"]
        assert "mass" not in enrich(card, reference=ref).get("attributes", {})
    explicit = {"category": "phone", "attributes": {"mass": "5 kg"}}
    assert enrich(explicit, reference=ref) == explicit
    assert validate(explicit, reference=ref)["outliers"] == ["mass"]
    assert not validate("laptop 5 kg", reference=ref)["outliers"]


def test_skewed_values_keep_a_positive_lower_bound():
    ref = profile([f"laptop {i} g" for i in range(1000, 3001, 50)] + ["laptop 15 g"])
    assert validate("laptop 180 g", reference=ref)["outliers"] == ["mass"]
    assert validate("laptop 1.8 kg", reference=ref)["outliers"] == []


def test_repeated_values_and_sparse_measurements():
    cards = ["phone 180 g"] * 29 + ["phone"]
    assert "bounds" not in profile(cards)["phone"]["fields"]["mass"]
    ref = profile(cards, min_samples=20)
    assert ref["phone"]["fields"]["mass"]["bounds"] == {"g": [90, 360]}
    assert not validate("phone 181 g", reference=ref)["outliers"]
    assert validate("phone 1800 g", reference=ref)["outliers"] == ["mass"]
    legacy = {"phone": {"fields": {"mass": {"ranges": {"g": [100, 200]}}}}}
    assert validate("phone 250 g", reference=legacy)["outliers"] == ["mass"]


def test_reservoir_reproducibility_and_backend_parity(monkeypatch):
    from speceq import quality

    cards = [f"phone {i % 100 + 100} g" for i in range(3000)] + ["phone 500 g"] * 1500
    ref = profile(cards, min_samples=3000)
    assert ref["phone"]["fields"]["mass"]["bounds"]["g"][1] > 500
    assert profile(iter(cards), min_samples=3000) == ref
    monkeypatch.setattr(quality, "_summary", quality._summary_python)
    assert profile(cards, min_samples=3000) == ref


@pytest.mark.parametrize(
    "options,exception",
    [
        ({"min_samples": True}, TypeError),
        ({"min_samples": 3}, ValueError),
        ({"required_coverage": False}, TypeError),
        ({"required_coverage": 0}, ValueError),
        ({"required_coverage": 1.1}, ValueError),
        ({"required_coverage": float("nan")}, ValueError),
    ],
)
def test_bad_profiling_options(options, exception):
    with pytest.raises(exception):
        profile([], **options)


@pytest.mark.parametrize(
    "description,key,value",
    [
        ("Expandable to 1 TB", "storage", "256 GB"),
        ("Includes white charger", "color", "black"),
        ("AMD processor", "brand", "Dell"),
        ("Supports up to 64 GB RAM", "ram", "16 GB"),
        ("Кабель в подарок", "color", "blue"),
    ],
)
def test_secondary_description(description, key, value):
    card = {"title": "Laptop", "description": description}
    if key == "brand":
        card[key] = value
    else:
        card["attributes"] = {key: value}
    assert key not in validate(card)["conflicts"]
    assert key not in validate(card)["ambiguous"]
    assert profile([card])["laptop"]["fields"][key]["count"] == 1


def test_keep_other_clauses_and_do_not_mutate_description():
    desc = "Storage: 512 GB. Includes black cable. 16 GB RAM"
    card = {"title": "Laptop", "description": desc}
    result = enrich(card)
    assert result["description"] == desc
    assert result["attributes"] == {"storage": "512 GB", "ram": "16 GB"}
    assert "color" not in validate(card)["suggestions"]


def test_seller_and_target_are_separate():
    assert not validate({"title": "Cartridge compatible with Canon", "brand": "Acme"})["conflicts"]
    assert (
        "brand"
        in validate({"title": "Canon cartridge compatible with HP", "brand": "Acme"})["conflicts"]
    )


def test_quality_unicode_colors():
    assert enrich("Casque noir")["attributes"]["color"] == "black"
    assert enrich("чорний")["attributes"]["color"] == "black"


def test_repeated_description_isolation():
    from speceq import cache
    from speceq.quality import _description_fields

    cache.clear_parse_cache()
    card = {"description": "128 GB"}
    assert "storage" in validate({"title": "256 GB", **card})["conflicts"]
    assert enrich(card)["attributes"]["storage"] == "128 GB"
    assert _description_fields.cache_info().hits == 1
    enrich({"description": "word " * 50})
    assert _description_fields.cache_info().currsize == 1
    cache.clear_parse_cache()
    assert _description_fields.cache_info().currsize == 0
