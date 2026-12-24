"""Public examples for query predicates, product attributes and sizing."""

import pytest

from speceq import compare, compare_many, extract


@pytest.mark.parametrize(
    "query,title,status",
    [
        ("ноутбук до 15 дюймов", '17.3"', "conflict"),
        ("ноутбук до 15 дюймов", '14"', "match"),
        ("монитор от 24 до 27 дюймов", "25″", "match"),
        ("не менее 500 Вт", "0.6 kW", "match"),
        ("от 8 ГБ", "16 GB", "match"),
        ("RAM от 8 ГБ", "RAM 16 GB", "match"),
        ("SSD 128 или 256 ГБ", "SSD 256 GB", "match"),
        ("128 GB or 256 GB", "128 GB", "match"),
        ("SSD 128 GB or 256 GB", "SSD 512 GB", "conflict"),
        ("чехол iPhone 15", "чехол iPhone 16", "conflict"),
        ("чехол iPhone 15", "Case for iPhone 15", "match"),
        ("чехол iPhone 15", "защитное стекло iPhone 15", "conflict"),
        ("чехол iPhone 15", "чехол", "unknown"),
        ("кофе без кофеина", "кофе с кофеином", "conflict"),
        ("кофе без кофеина", "decaf coffee", "match"),
        ("black", "чёрный", "match"),
        ("натуральная кожа", "экокожа", "conflict"),
        ("новый", "refurbished", "conflict"),
        ("мужские кроссовки Nike EU 42", "Nike US 8.5", "match"),
        ("Nike women's shoes US 10", "Nike EU 42", "match"),
        ("EU 42", "US 9", "unknown"),
        ("белый", "weiß", "match"),
        ("черный", "negro", "match"),
        ("ноутбук от 8 ГБ", "Laptop mindestens 16 GB", "unknown"),
        ("co najmniej 500 W", "600 W", "match"),
        ("iPhone 15 Pro 128 GB", "iPhone 15 Pro Max 128 GB", "conflict"),
        ("SSD от 128 ГБ", "SSD 512 GB", "match"),
        ("SSD 128-512 GB", "SSD 256 GB", "match"),
        ("ноутбук до 15 дюймов", "ноутбук 14 дюймов", "match"),
        ("чехол Galaxy S23", "case for Samsung Galaxy S23", "match"),
        ("iPhone 15 128 или 256 ГБ", "iPhone 16 256 GB", "conflict"),
        ("500 г – 1 кг", "750 g", "match"),
        ("500 г – 1 кг", "1001 g", "conflict"),
        ("от 1 до 2 л", "1 l", "match"),
        ("от 1 до 2 л", "2 l", "match"),
        ("1–2 l", "water", "unknown"),
        ("2–1 l", "1 l", "unknown"),
        (">500 W", "500 W", "conflict"),
        (">=500 W", "500 W", "match"),
        ("<500 W", "500 W", "conflict"),
        ("<=500 W", "500 W", "match"),
        ("≥ 1 TB", "1000 GB", "match"),
        ("at least 8 GB RAM", "16 GB RAM", "match"),
        ("at least 8 GB RAM", "512 GB SSD", "unknown"),
        ("от 8 ГБ ОЗУ", "8/256 GB", "match"),
        ("512 GB or 1 TB", "1000 GB", "match"),
        ("128 or 256 GB", "128 GB / 256 GB", "unknown"),
        ("128 или 256 ГБ", "телефон", "unknown"),
        ("1 l", "от 1 до 2 л", "unknown"),
        ("SSD 128-512 GB", "SSD 256 GB black", "match"),
        ("SSD 128-512 GB black", "SSD 256 GB", "unknown"),
        ("SSD 128-512 GB black", "SSD 256 GB white", "conflict"),
        ("от 8 ГБ и до 16 ГБ", "32 GB", "conflict"),
        ("более 8 ГБ", "8 GB", "conflict"),
        ("не более 8 ГБ", "8 GB", "match"),
        ("менее 1 кг", "500 г", "match"),
        ("at most 1 kg", "1500 g", "conflict"),
        ("mindestens 500 W", "0,6 kW", "match"),
        ("hasta 1 kg", "1200 g", "conflict"),
        ("schwarz", "czarny", "match"),
        ("azul marino", "тёмно-синий", "match"),
        ("черный", "телефон", "unknown"),
        ("black", "black white", "unknown"),
        ("кофе без кофеина", "coffee", "unknown"),
        ("sugar-free", "с сахаром", "conflict"),
        ("sin azúcar", "bez cukru", "match"),
        ("Kunstleder", "skóra naturalna", "conflict"),
        ("genuine leather", "искусственная кожа", "conflict"),
        ("хлопок", "cotton", "match"),
        ("SSD 1 TB RAM 16 GB", "1000 GB SSD 16 GB RAM", "match"),
        ("RAM 24 GB Laptop", "Laptop 24 GB RAM 4000 GB SSD", "match"),
        ("Mini PC SSD 256 GB", "Mini PC RAM 32 GB", "unknown"),
        ("SSD 1 TB RAM 16 GB", "16 GB RAM", "unknown"),
        ("SSD 256 GB RAM 32 GB", "RAM 16 GB SSD 256 GB", "conflict"),
        ("RAM 16 GB SSD 1 TB", "SSD 512 GB RAM 16 GB", "conflict"),
        ("Laptop AB123 RAM 16 GB", "Laptop AB124 RAM 16 GB", "conflict"),
        ("Игровой монитор 42″ 75Hz", "Игровой монитор 75Hz", "unknown"),
        ("монитор 60 Гц", 'монитор 34"', "unknown"),
        ("монитор 42″ 75Hz", "монитор 75Hz 42″", "match"),
        ("монитор 27 75 Гц", "монитор 32 75 Гц", "conflict"),
        ("монитор 27″ 75 Гц", "монитор 27″ 60 Гц", "conflict"),
        ("Monitor 27″ 1920x1080", "Monitor 27″ 2560 × 1440", "conflict"),
        ("Monitor 27″ 1920x1080", "Monitor 27″ 1920х1080", "match"),
        ("Monitor 27″ 1920x1080", "Monitor 27″ 2560x1440 1920x1080", "match"),
        ("wie neu", "neu", "conflict"),
        ("как новый", "JAK NOWY", "match"),
        ("como nueva", "wie neu", "match"),
        ("como nuevos", "nuevos", "conflict"),
        ("nicht wie neu", "like new", "conflict"),
        ("jak nowe", "nowe", "conflict"),
        ("wie neu", "Kopfhörer", "unknown"),
        ("cuero auténtico blanco", "cuero sintético blanco", "conflict"),
        ("skóra syntetyczna", "Kunstleder", "match"),
        ("cuero autentico", "натуральная кожа", "match"),
        ("4 Stück", "8x1000ml", "conflict"),
        ("6 uds.", "500 ml x 6szt.", "match"),
        ("6 sztuk", "6 unidades", "match"),
        ("1 sztuka", "1 ud.", "match"),
        ("2 Stücke", "2 sztuki", "match"),
        ("2 pcs", "2 Stückpreis", "unknown"),
        ("2 pcs", "2 sztandar", "unknown"),
        ("used", "б/у", "match"),
        ("new", "не новый", "unknown"),
        ("не восстановленный", "refurbished", "conflict"),
        ("not used", "new", "match"),
        ("не черный", "black", "conflict"),
        ("not red", "blue", "match"),
        ("not red", "phone", "unknown"),
        ("not red", "red or blue", "unknown"),
        ("не экокожа", "genuine leather", "match"),
        ("new", "New Balance sneakers", "unknown"),
        ("новый", "używany", "conflict"),
        ("новый", "generalüberholt", "conflict"),
        ("новый", "reacondicionado", "conflict"),
        ("чехол для iPhone 15", "iPhone 15", "unknown"),
        ("чехол для iPhone 15 Pro", "case iPhone 15 Pro Max", "conflict"),
        ("защитное стекло Pixel 8", "screen protector Pixel 8", "match"),
        ("iPhone 15", "защитное стекло для iPhone 15", "conflict"),
        ("Galaxy S23", "Hülle Samsung Galaxy S23", "conflict"),
        ("iPhone 14", "funda iPhone 14", "conflict"),
        ("EU 42", "EU 43", "conflict"),
        ("Nike men's shoes EU 42", "Nike US 9", "conflict"),
        ("Nike men's shoes US 9", "Nike EU 42.5", "match"),
        ("Nike shoes US 9", "Nike EU 42", "unknown"),
        ("Nike men's shoes US 9", "Nike women's shoes EU 42", "unknown"),
        ("Adidas men's shoes US 9", "Adidas EU 42", "conflict"),
        ("Nike men's shoes US 14", "Nike EU 49", "unknown"),
        ("iPhone 15 до 256 ГБ", "iPhone 15 8 ГБ", "match"),
        ("iPhone 15 до 256 ГБ", "iPhone 16 128 ГБ", "conflict"),
        ("iPhone 15 до 256 ГБ", "iPhone 15 128 ГБ", "match"),
        ("RTX 4060 Ti", "RTX 4060 Ti", "unknown"),
    ],
)
def test_requirements(query, title, status):
    result = compare(query, title)
    assert result.status == status
    assert list(compare_many(query, [title])) == [result]
    for check in result.checks:
        assert all(spec.source in query for spec in check.expected)
        assert all(spec.source in title for spec in check.actual)


@pytest.mark.parametrize("title", ["500 ml x 6szt.", "6 Stück, 500 ml", "500 ml, 6 unidades"])
def test_localized_pack_total(title):
    specs = extract(title)
    assert [(s.value, s.unit) for s in specs if s.attribute == "count"] == [("6", "pcs")]
    assert [(s.value, s.unit) for s in specs if s.attribute == "total_volume"] == [("3000", "ml")]


def test_constraint_evidence():
    bounds = extract("кофе от 500 г до 1 кг")
    assert [(s.operator, s.value, s.unit) for s in bounds] == [
        ("ge", "500", "g"),
        ("le", "1000", "g"),
    ]
    assert {s.source for s in bounds} == {"от 500 г до 1 кг"}
    data = compare("не менее 500 Вт", "400 W").to_dict()
    assert data["checks"][0]["expected"][0]["operator"] == "ge"


def test_model_number_is_not_a_lower_bound():
    specs = extract("Radeon RX 6800 - 16 GB")
    assert [(s.operator, s.value) for s in specs] == [("eq", "16")]


def test_year_is_not_part_of_diagonal():
    assert extract('TV 2025,55"')[0].value == "55"


def test_accessory_evidence():
    result = compare("чехол для iPhone 15", "case for iPhone 16")
    assert result.conflicts[0].attribute == "device"
    assert result.conflicts[0].actual[0].source == "iPhone 16"
