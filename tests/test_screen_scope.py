"""Keep a device's screen separate from bundle and compatibility sizes."""

import pytest

from speceq import compare, compare_many, extract, filter_results, parse, parse_many


@pytest.mark.parametrize(
    ("title", "source", "value"),
    [
        ("Notebook 14” with free 21” monitor", "14”", "14"),
        ("Tablet 11-inch plus sleeve for 10–12 inch devices", "11-inch", "11"),
        ("Ридер 6″ с чехлом на 6–8″", "6″", "6"),
        ("Lesegerät 6 Zoll inklusive Hülle für Geräte bis 8 Zoll", "6 Zoll", "6"),
        ("Lector de 8 pulgadas con funda de 9 pulgadas", "8 pulgadas", "8"),
        ("Czytnik 7″ z etui na urządzenia do 9 cali", "7″", "7"),
        ("Reader with case for 8 inch devices, 7 inch display", "7 inch", "7"),
        ("Reader 17 inch with case for 7 inch", "17 inch", "17"),
        ("Reader 7 inch with case for 7 inch", "7 inch", "7"),
        ("Case for reader 7 inch", "7 inch", "7"),
        ("Laptop with case, 15 inch display", "15 inch", "15"),
        ("Monitor 24-calowy", "24-calowy", "24"),
        ("Smart TV 60in HDR", "60in", "60"),
        ("TV OLED 139.7 cm", "139.7 cm", "55"),
        ("Televisor LED de 101,6 cm", "101,6 cm", "40"),
        ("Tableta con pantalla de 25,4 cm", "pantalla de 25,4 cm", "10"),
    ],
)
def test_main_diagonal(title, source, value):
    specs = [s for s in extract(title) if s.attribute == "diagonal"]
    assert [(s.source, s.value, s.unit) for s in specs] == [(source, value, "in")]
    assert parse(title).get("diagonal") == f"{value} in"


@pytest.mark.parametrize(
    "title",
    [
        "TV 139.7 cm wide",
        "TV 139.7 cm x 70 cm",
        "TV stand 139.7 cm",
        "TV 55 in stock",
        "Monitor width 139.7 cm",
        "TV with case for 55 inch devices",
    ],
)
def test_unrelated_numbers_are_not_screen_evidence(title):
    assert not any(s.attribute == "diagonal" for s in extract(title))
    assert compare("TV 55 inch", title).is_unknown


@pytest.mark.parametrize(
    ("query", "titles"),
    [
        ("TV 55 inch", ["4K Smart TV 139.7 cm", "TV 58in HDR", "TV 55 in stock"]),
        (
            "телевизор 43 дюйма",
            ["Телевизор 109,22 см", "Смарт-телевизор 109 см", "Телевизор 43 Вт"],
        ),
        (
            "15 to 16 inch notebook",
            [
                "Notebook 15.6” with free 24” monitor",
                "Notebook 17 inch with case for 15 inch",
                "Notebook",
            ],
        ),
        (
            "monitor od 24 do 27 cali",
            ["Monitor IPS 27-calowy", "Monitor 28-calowy", "Monitor 24 W"],
        ),
        (
            "weißer Schreibtisch",
            [
                "Schreibtisch weiß",
                "Schreibtisch natur mit weißen Metallbeinen",
                "Schreibtisch mit weißen Metallbeinen",
            ],
        ),
    ],
)
def test_batch_screen_and_finish_decisions(query, titles):
    assert [compare(query, title).status for title in titles] == ["match", "conflict", "unknown"]
    block = [f"{title} SKU T{i}" for i in range(16) for title in titles]
    results = [compare(query, title) for title in block]
    assert list(compare_many(query, block)) == results
    assert list(parse_many(block)) == list(map(parse, block))
    assert filter_results(query, block) == [
        t for t, r in zip(block, results, strict=True) if not r.has_conflict
    ]


def test_natural_finish_requires_furniture_context():
    assert compare("Schreibtisch natur", "Tisch naturfarben").is_match
    assert not any(s.attribute == "color" for s in extract("Joghurt natur"))
    assert not any(s.attribute == "color" for s in extract("Chair in natural leather"))
