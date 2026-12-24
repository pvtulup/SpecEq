"""Cross-language catalog requirements in the scalar and batch APIs."""

import pytest

from speceq import (
    compare,
    compare_many,
    compare_products,
    filter_results,
    parse,
    parse_many,
    rerank,
)


@pytest.mark.parametrize(
    "field,query,equivalent,other,missing",
    [
        ("memory_type", "DDR5", "DDR-5", "DDR4", "RAM"),
        ("memory_type", "LPDDR5X", "LPDDR 5X", "LPDDR5", "RAM"),
        ("graphics_memory_type", "GDDR6X", "GDDR-6X", "GDDR6", "GPU"),
        ("memory_speed", "DDR5-5600", "DDR5 5600 MT/s", "DDR5-6000", "DDR5"),
        ("memory_form_factor", "SO-DIMM", "SODIMM", "DIMM", "RAM"),
        ("memory_buffering", "UDIMM", "unbuffered DIMM", "RDIMM", "DIMM"),
        ("memory_ecc", "non-ECC", "без ECC", "ECC", "RAM"),
        ("motherboard_form_factor", "micro-ATX", "mATX", "Mini ITX", "Motherboard"),
        ("cpu_socket", "LGA1700", "LGA 1700", "LGA1851", "Motherboard"),
        ("cpu_socket", "AM4", "Socket AM4", "AM5", "CPU"),
        ("drive_form_factor", "SSD M.2", "SSD m.2", "SSD U.2", "SSD NVMe"),
        ("m2_size", "SSD M.2 2280", "SSD M.2-2280", "SSD M.2 2230", "SSD M.2"),
        ("finish", "Краска матовая", "Farba głęboki mat", "Pintura brillante", "Paint"),
        ("finish", "Paint semi-gloss", "Полуглянцевая краска", "Paint glossy", "Paint"),
        ("finish", "Paint satin", "Farbe seidenmatt", "Краска матовая", "Paint"),
        ("coating", "Zinc-plated bolt", "Оцинкованный болт", "Chrome-plated bolt", "Bolt"),
        ("coating", "Powder coated", "Pulverbeschichtet", "Ocynkowana", "Bolt"),
        ("tire_season", "Winterreifen", "Шины зима", "Summer tire", "Tire"),
        ("tire_season", "All-season tyres", "Opona całoroczna", "Neumático de verano", "Tyre"),
        ("tire_load_index", "205/55 R16 91V", "205/55R16 91 V", "205/55 R16 94V", "205/55 R16"),
        (
            "tire_speed_rating",
            "225/45 ZR17 94W",
            "225/45 ZR17 94w",
            "225/45 ZR17 94H",
            "225/45 ZR17",
        ),
        ("waist", "Jeans W32L34", "Jeans W32 L34", "Jeans W30 L34", "Jeans"),
        ("inseam", "Jeans W32L34", "Jeans W32/L34", "Jeans W32 L32", "Jeans"),
        ("aperture", "Lens f/1.8", "Объектив F1,80", "Objetivo f/2.8", "Lens"),
        ("aperture", "Lens F3.5-5.6", "Obiektyw f/3,5–5,6", "Lens F4", "Lens"),
        ("focal_length", "Lens 50 mm", "Объектив 50мм", "Objektiv 85mm", "Lens"),
        ("focal_length", "Lens 24–70mm", "Objetivo 24-70 mm", "Lens 24-105mm", "Lens"),
        ("lamp_base", "Lamp E27", "Лампа Е 27", "Bombilla E14", "Lamp"),
        ("lamp_base", "Lamp GU5.3", "Żarówka GU5,3", "Lampe GU10", "Lamp"),
        ("color_temperature", "Lamp 3000K", "Лампа 3000 К", "LED 4000 K", "Lamp"),
        ("luminous_flux", "800 lm", "800 лм", "600 lumens", "LED 8W"),
        (
            "energy_class",
            "Fridge class A++",
            "Холодильник класс А++",
            "Klasa energetyczna A+",
            "Fridge",
        ),
        (
            "energy_class",
            "Energy class B",
            "Clase energética B",
            "Energieeffizienzklasse D",
            "Washer",
        ),
        ("thread", "Bolt M8", "Гайка М8", "Schraube M6", "Bolt"),
        ("thread_pitch", "Bolt M8x1.25", "Śruba M8 × 1,250", "Tornillo M8x1.5", "Bolt M8"),
        ("fastener_length", "Bolt M8x30", "Болт М8 х 30 мм", "Tornillo M8×40", "Bolt M8"),
    ],
)
def test_domain_fields(field, query, equivalent, other, missing):
    assert parse(query).get(field) == parse(equivalent).get(field) is not None
    titles = [equivalent, other, missing]
    results = [compare(query, title) for title in titles]
    assert [r.status for r in results] == ["match", "conflict", "unknown"]
    assert field in {c.attribute for c in results[1].conflicts}
    assert field in compare_products(query, other).differences
    assert list(parse_many(titles * 12)) == list(map(parse, titles)) * 12
    assert list(compare_many(query, titles * 12)) == results * 12
    assert filter_results(query, titles * 12) == [equivalent, missing] * 12
    assert rerank(query, titles * 12) == [equivalent] * 12 + [missing] * 12 + [other] * 12


@pytest.mark.parametrize(
    "title,field",
    [
        ("Yoga mat", "finish"),
        ("Yerba mate", "finish"),
        ("Satin dress", "finish"),
        ("Winter jacket XL", "tire_season"),
        ("Laptop 91W", "tire_load_index"),
        ("Lamp 32 W", "waist"),
        ("ThinkPad E14", "lamp_base"),
        ("BMW M8", "thread"),
        ("MacBook M2", "thread"),
        ("Core i7 9700K", "color_temperature"),
        ("Lens filter 67 mm", "focal_length"),
        ("Cable 50 mm", "focal_length"),
        ("Keyboard F2", "aperture"),
        ("Amplifier class A", "energy_class"),
        ("Monitor 4K", "color_temperature"),
    ],
)
def test_model_numbers_are_not_specs(title, field):
    assert parse(title).get(field) is None
    assert all(product.get(field) is None for product in parse_many([title] * 32))


def test_thread_dimensions():
    title = "Болт М8 × 1,25 × 30 мм"
    product = parse(title)
    assert product.get("thread") == "M8"
    assert product.get("thread_pitch") == "1.25 mm"
    assert product.get("fastener_length") == "30 mm"
    assert product.get("dimensions") is None
    assert all(s.source == title[5:] for s in product.specs)
    assert list(parse_many([title] * 32)) == [product] * 32
    assert compare(title, "Bolt M8x1.25x30").is_match


@pytest.mark.parametrize(
    "query,title,status",
    [
        ("adidas men's shoes US 9", "adidas EU 42 2/3", "match"),
        ("adidas men's shoes US 9", "adidas EU 42⅔", "match"),
        ("adidas women's shoes US 8", "adidas UK 6.5", "match"),
        ("adidas men's shoes US 8", "adidas EU 41⅓", "match"),
        ("adidas men's shoes US 9", "adidas EU 42", "conflict"),
        ("Nike men's shoes UK 8", "Nike EU 42.5", "match"),
        ("Nike women's shoes UK 7.5", "Nike US 10", "match"),
        ("Nike men's shoes UK 6", "Nike EU 40", "unknown"),
        ("adidas men's shoes US 9", "adidas kids EU 42", "unknown"),
        ("adidas men's shoes US 9", "adidas EU 42 / EU 43", "unknown"),
        ("adidas shoes US 9", "adidas EU 42", "unknown"),
        ("Шины 205/55 R16 91V", "Шины 205/55 R16 94H", "conflict"),
        ("DDR5-5600 16GB", "16GB DDR5 5600 MT/s", "match"),
        ("SSD M.2 2280", "SSD M.2 2230/2280", "unknown"),
        ("DDR5-5600", "DDR5-5600/6000", "unknown"),
        ("DDR4", "DDR4/DDR5", "unknown"),
        ("AM4", "AM4/AM5", "unknown"),
        ("Lamp 3000K", "Lamp 2700–6500 K", "unknown"),
        ("Lens 50 mm f/1.8", "Canon RF 50mm F1.8", "match"),
        ("Fridge class A++", "Холодильник А++", "match"),
        ("Bolt M8x1x30", "Bolt M8x1.25x30", "conflict"),
        ("Lamp E27", "Lamp E14/E27", "unknown"),
        ("Lamp 3000 K", "Lamp 3000K/4000K", "unknown"),
        ("Bolt M8", "Bolt M6/M8", "unknown"),
        ("Fridge 250 L class A", "Fridge 250 L class F", "conflict"),
    ],
)
def test_domain_variants(query, title, status):
    result = compare(query, title)
    assert result.status == status
    assert list(compare_many(query, [title] * 32)) == [result] * 32
    assert list(parse_many([title] * 32)) == [parse(title)] * 32


def test_domain_policies():
    assert compare("Lamp E27 10W", "Lamp E14 10W", ignore=["lamp_base"]).is_match
    assert compare("Lamp 800 lm", "Lamp 810 lm", tolerance={"luminous_flux": 10}).is_match
    assert compare("Lens 50mm", "Lens 50mm", required=["aperture"]).is_unknown


def test_tire_indices_are_independent():
    q = "205/55 R16 91V"
    other = "205/55 R16 94H"
    assert [c.attribute for c in compare(q, other).conflicts] == [
        "tire_load_index",
        "tire_speed_rating",
    ]
    assert compare(q, "205/55 R16 94V", ignore=["tire_load_index"]).is_match
    assert compare(q, other, ignore=["tire_load_index"]).has_conflict
    assert parse("195/75 R16 107/105R").get("tire_load_index") == "107/105"
    assert compare("Paint not glossy", "Paint glossy").has_conflict


def test_electronics_context():
    assert parse("SO-DIMM 32 GB").get("ram") == "32 GB"
    assert parse("DDR5-5600 16 GB").get("ram") == "16 GB"
    assert parse("GDDR6 8 GB").get("vram") == "8 GB"
    assert parse("DDR5 5600 MHz").get("memory_speed") is None
    assert parse("M.2 2280").get("storage_interface") is None
    assert parse("Phone 2280").get("m2_size") is None
    assert compare("DDR5-5600", "DDR5-6000", ignore=["memory_speed"]).is_match
    assert compare("SSD M.2", "SSD M.2", required=["m2_size"]).is_unknown
