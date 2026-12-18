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
