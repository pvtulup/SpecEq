import json

import pytest

from speceq import Product, normalize, parse


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("  Айфон15про\u00a0256гб\tчерн. ", "iPhone 15 Pro 256 GB Black"),
        ("Sаmsung галаксиС24ультра", "Samsung Galaxy S24 Ultra"),
        ("ыфьыгтп", "Samsung"),
        ("самсунг", "Samsung"),
        ("0,5 литра", "0.5 L"),
        ("6х500 г", "6 × 500 g"),
        ("SM-S918B/DS X-256GB 5W-30 AB12X34", "SM-S918B/DS X-256GB 5W-30 AB12X34"),
        ("Samsunq  неизвестный", "Samsunq неизвестный"),
        ("", ""),
    ],
)
def test_normalization(title, expected):
    assert normalize(title) == expected
    assert normalize(expected) == expected


@pytest.mark.parametrize("func", [parse, normalize])
def test_invalid_input(func):
    with pytest.raises(TypeError):
        func(None)


def test_product():
    title = "  Айфон15промакс 256гб черн. "
    p = parse(title)
    assert isinstance(p, Product)
    assert p.original == title
    assert p.normalized == "iPhone 15 Pro Max 256 GB Black"
    assert (p.category, p.brand, p.model) == ("phone", "Apple", "iPhone 15 Pro Max")
    assert (p.storage, p.color) == ("256 GB", "black")
    assert all(s.source in p.normalized for s in p.specs)
    data = json.loads(json.dumps(p.to_dict()))
    assert data["attributes"]["storage"] == p.storage
    assert data["specs"]


@pytest.mark.parametrize(
    ("title", "model"),
    [
        ("Galaxy S24 FE", "Galaxy S24 FE"),
        ("Samsung Galaxy A55", "Galaxy A55"),
        ("Xiaomi Redmi Note 13 Pro", "Redmi Note 13 Pro"),
        ("Google Pixel 8 Pro", "Pixel 8 Pro"),
    ],
)
def test_phone(title, model):
    p = parse(title + " 8/128")
    assert (p.category, p.model, p.ram, p.storage) == ("phone", model, "8 GB", "128 GB")


@pytest.mark.parametrize("model", ["iPhone 16", "iPhone 15", "Pixel 8", "Xiaomi 12"])
@pytest.mark.parametrize("suffix", ["/256 GB", "/256"])
def test_model_before_capacity(model, suffix):
    p = parse(model + suffix)
    assert (p.model, p.ram, p.storage) == (model, None, "256 GB")


def test_memory_context():
    assert parse("8/128").ram is None
    assert parse("Xiaomi 12 GB").model is None


def test_laptop():
    p = parse(
        "Ноутбук ASUS TUF Gaming 15.6 FHD AMD Ryzen 7 7735HS 16GB DDR5 SSD 1TB NVIDIA RTX4060 8GB"
    )
    assert (p.category, p.brand, p.series) == ("laptop", "ASUS", "TUF Gaming")
    assert (p.ram, p.storage, p.vram) == ("16 GB", "1000 GB", "8 GB")
    assert p.get("cpu") == "Ryzen 7 7735HS"
    assert p.get("gpu") == "RTX 4060"
    assert p.get("memory_type") == "DDR5"
    assert p.get("resolution") == "FHD"
    assert p.get("diagonal") == "15.6 in"


def test_identical_capacities():
    p = parse("Системный блок RAM 8 GB SSD 256 GB RTX 4060 8 GB")
    assert p.category == "desktop"
    assert (p.ram, p.storage, p.vram) == ("8 GB", "256 GB", "8 GB")


def test_accessory():
    p = parse("Logitech case for Apple iPhone 15")
    assert (p.category, p.brand, p.model, p.compatible_with) == (
        "accessory",
        "Logitech",
        None,
        "iPhone 15",
    )
    assert parse("Чехол для Samsung Galaxy S24").brand is None


def test_unknown():
    p = parse("QZX-913")
    assert p.brand is p.model is p.category is p.get("unknown") is None
    assert p.specs == ()


@pytest.mark.parametrize("title", ["SSD 128GB 256GB", "at least 128 GB"])
def test_ambiguous_or_conditional(title):
    p = parse(title)
    assert p.storage is None
    assert p.specs
    assert p.to_dict()["attributes"]["storage"] is None


def test_quantities():
    assert parse("6х500 г").get("total_mass") == "3000 g"
    assert parse("0,5 литра").get("volume") == "500 ml"


@pytest.mark.parametrize(
    "title",
    [
        "SSD 1 TB RAM 16 GB",
        "SSD: 1 TB RAM: 16 GB",
        "storage 1 TB RAM 16 GB",
        "1 TB SSD 16 GB RAM",
        "16 GB RAM 1 TB SSD",
        "HDD 1000GB RAM 16GB",
        "ОЗУ 16 ГБ накопитель 1 ТБ",
    ],
)
def test_capacity_labels_bind_once(title):
    product = parse(title)
    assert (product.ram, product.storage) == ("16 GB", "1000 GB")
