import pytest

from speceq import Parser, parse, parse_many


@pytest.mark.parametrize(
    ("title", "sku"),
    [
        ("Samsung Galaxy S23 Ultra SM-S918B/DS 256GB", "SM-S918B/DS"),
        ("SSD Samsung MZ-V8P1T0BW 1TB", "MZ-V8P1T0BW"),
        ("Sony (WH-1000XM5)", "WH-1000XM5"),
        ("Чехол для Samsung SM-S918B/DS SKU: abc-12", "abc-12"),
        ("Артикул № 001235", "001235"),
        ("арт. аб-12.3", "аб-12.3"),
        ("P/N: ab_12/5", "ab_12/5"),
        ("WH-1000XM5 SKU: Shop-42", "Shop-42"),
        ("Кабель АБ-1234", "АБ-1234"),
        ("SKU 123 SKU 123", "123"),
    ],
)
def test_sku(title, sku):
    p = parse(title)
    assert p.sku == p.to_dict()["sku"] == sku
    assert sku in p.original


@pytest.mark.parametrize(
    "title",
    [
        "Apple iPhone 15 Pro 256GB",
        "RTX4060 8GB Ryzen 7 7735HS DDR5-5600 16GB/1TB",
        "LGA1700 R7-8845HS 16ГБ/1ТБ",
        "8/256GB 5000MAH 120HZ 1920X1080",
        "Чехол для Samsung SM-S918B/DS",
        "ABC-123 XYZ-456",
        "SKU: 001 SKU: 002",
        "123456789",
    ],
)
def test_skip_ambiguous_codes_and_specs(title):
    assert parse(title).sku is None


def test_custom_vocabulary():
    parser = Parser(brands={"Xiaomi": ["шаоми"]}, categories={"laptop": ["ноут"]})
    p = parser.parse("НОУТ Шаоми 15.6 FHD")
    assert (p.category, p.brand, p.get("diagonal")) == ("laptop", "Xiaomi", "15.6 in")
    assert parser.parse("Apple iPhone 15").brand == "Apple"
    assert parse("ноут шаоми").category is None
    assert parser.parse("ноут шаоми").normalized == parse("ноут шаоми").normalized


def test_matching_aliases():
    parser = Parser(
        brands={"AB": [], "AB Labs": ["a+b", "new labs"]}, categories={"tools": ["drill"]}
    )
    assert parser.parse("AB Labs").brand == "AB Labs"
    assert parser.parse("new  LABS drill").brand == "AB Labs"
    assert parser.parse("a+b").brand == "AB Labs"
    assert parser.parse("XAB drills").category is None
    assert parser.parse("XAB").brand is None
    assert parser.parse("AB and new labs").brand is None
    assert parser.parse("case for AB").brand is None


def test_category_override():
    p = Parser(categories={"smartphone": ["смартфон"]}).parse("Смартфон iPhone 15")
    assert (p.category, p.model, p.brand) == ("smartphone", "iPhone 15", "Apple")


@pytest.mark.parametrize(
    ("config", "error"),
    [
        ({"A": ["B"], "B": []}, ValueError),
        ({"A": ["aB"], "C": ["AB"]}, ValueError),
        ({"A": ["  "]}, ValueError),
        ({"A": "xy"}, TypeError),
        ({"A": [5]}, TypeError),
    ],
)
def test_invalid_aliases(config, error):
    with pytest.raises(error):
        Parser(brands=config)


def test_batches():
    parser = Parser(brands={"Acme": ["акме"]})
    titles = ["акме SKU 1", "акме SKU 2", "акме SKU 1"]
    assert list(parser.parse_many(iter(titles))) == [parser.parse(t) for t in titles]
    assert list(parse_many([])) == []
    with pytest.raises(TypeError):
        parse_many("abc")
    stream = parse_many(iter(["Apple iPhone 15", None]))
    assert next(stream).brand == "Apple"
    with pytest.raises(TypeError):
        next(stream)


@pytest.mark.parametrize(
    ("title", "brand", "model", "sku"),
    [
        ("TP Link Archer AX55 AX3000", "TP-Link", "Archer AX55", None),
        ("Hewlett-Packard EliteBook 840 G8", "HP", "EliteBook 840 G8", None),
        ("Lenovo ThinkPad T14 Gen 3 Intel Core i7-1260P", "Lenovo", "ThinkPad T14 Gen 3", None),
        ("Dell monitor U2723QE", "Dell", "U2723QE", "U2723QE"),
        ("LG TV OLED55C34LA", "LG", "OLED55C34LA", "OLED55C34LA"),
        ("Apple MacBook Air M3", "Apple", "MacBook Air M3", None),
        ("Sony WH-1000XM5", "Sony", "WH-1000XM5", "WH-1000XM5"),
        ("Кэнон EOS R6 Mark II", "Canon", "EOS R6 Mark II", None),
        (
            "ASUS K513EA-BQ684 ordenador portátil Intel Core i5-1135G7",
            "ASUS",
            "K513EA-BQ684",
            "K513EA-BQ684",
        ),
        ("BLACK & DECKER Modelo: bx-123 Referencia: 00012", "BLACK+DECKER", "bx-123", "00012"),
        ("Макита модель: DHP484Z артикул 00045", "Makita", "DHP484Z", "00045"),
        ("Modell: AA1234 Artikelnummer: 00129", None, "AA1234", "00129"),
        ("Modèle AC-123 Référence: AZ-001", None, "AC-123", "AZ-001"),
        ("Model No. ZX-123 MPN: m-45 SKU: seller-99", None, "ZX-123", "seller-99"),
        ("Spigen cable compatible with Samsung Galaxy S24 SM-S921B", "Spigen", None, None),
        ("Batería para Canon EOS R6 Mark II", None, None, None),
        ("P/N abc-12 SKU 77 SKU 88", None, None, None),
        ("Modelo: ABC-123 Model: XYZ-456", None, None, None),
        ("Model 128GB USB3.0", None, None, None),
        ("New Balance / PUMA", None, None, None),
    ],
)
def test_catalog_identity(title, brand, model, sku):
    # A custom dictionary forces the reference path even with the native wheel.
    expected = Parser(brands={"ExampleUnused": []}).parse(title)
    assert (expected.brand, expected.model, expected.sku) == (brand, model, sku)
    assert parse(title) == expected
    assert list(parse_many([title])) == [expected]


@pytest.mark.parametrize(
    "spec", ["HDCP2.2", "USB3.0", "IP68/IP69K", "12V-24V", "5V/2.4A", "GTX1050-4GB", "AX3000"]
)
def test_standard_is_not_an_inferred_sku(spec):
    assert parse(spec).sku is None
    assert parse("SKU: " + spec).sku == spec
    assert parse("AB-123 " + spec).sku == "AB-123"


def test_part_number_and_seller_code_have_distinct_priorities():
    from speceq import compare_products

    assert parse("MPN: x-42").sku == "x-42"
    result = compare_products("Teilenummer: ab-123 Artikelnummer: 45", "MPN: AB-123 SKU 78")
    assert result.relation == "same"
    assert result.relation_reason == "Matching MPN."


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("rockdove slippers", "RockDove"),
        ("Gritin holder for Phone 12", "Gritin"),
        ("Hanes men's socks", "Hanes"),
        ("Dickies Girl trousers", "Dickies Girl"),
        ("DICKIES trousers", "Dickies"),
        ("Oral-B toothbrush", "Oral-B"),
        ("WÜSTHOF knife", "Wüsthof"),
        ("Carter's baby clothes", "Carter's"),
        ("Neewer lens for Canon EOS R6", "Neewer"),
        ("3dRose mug", "3dRose"),
        ("RockDoveX shoes", None),
        ("Hanes_23", None),
        ("Socks by Hanes", None),
        ("Replacement case for Gritin", None),
        ("Hanes Apple Samsung", None),
    ],
)
def test_prefix_brand_scope(title, expected):
    ref = Parser(brands={"ExampleUnused": []}).parse(title)
    assert ref.brand == expected
    assert parse(title) == ref
    assert list(parse_many([title])) == [ref]


def test_prefix_brand_custom_override():
    assert Parser(brands={"Local": ["Hanes"]}).parse("Hanes socks").brand == "Local"


@pytest.mark.parametrize(
    "title",
    [
        "Hanes men’s T-shirt size XL",
        "【Gritin】 Cable 2 m",
        "Neewer trípode 360º 1ª edición",
        "¡Cámara Canon EOS R6! ¿Negro?",
        "★ Wüsthof cuchillo 20 cm ± 1 cm",
        "Samsung Galaxy S24 + charger",
        "Sansuang A54 + case",
        "Redmi Note 12 Pro + cable",
    ],
)
def test_native_catalog_fast_paths(title):
    ref = Parser(brands={"ExampleUnused": []}).parse(title)
    assert parse(title) == ref
    assert list(parse_many([title])) == [ref]
