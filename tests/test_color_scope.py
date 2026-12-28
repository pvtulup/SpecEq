"""Shared vocabulary, directed comparisons and main-product evidence."""

import pytest

from speceq import compare, compare_many, extract, filter_results, normalize, parse, parse_many
from speceq._colors import FAMILIES, TERMS


def colors(text):
    return [s.value for s in extract(text) if s.attribute == "color"]


def test_canonical_colors_round_trip():
    for name in TERMS:
        assert colors(name) == [name]
        assert colors(normalize(name)) == [name]
    for shade, broad in FAMILIES.items():
        assert compare(broad, shade).is_match
        assert compare(shade, broad).is_unknown
        assert compare("not " + broad, shade).has_conflict
        assert compare("not " + shade, broad).is_unknown


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("чёрный ноутбук с белыми клавишами", ["black"]),
        ("Белые клавиши для чёрного ноутбука", ["white"]),
        ("Наушники с белым зарядным кейсом", []),
        ("Рюкзак с красными вставками и жёлтой молнией", []),
        ("Laptop in black with case", ["black"]),
        ("Pink headset with yellow ear pads", ["pink"]),
        ("Phone with a black and white case", []),
        ("Silver watch with gold dial and brown strap", ["silver"]),
        ("Cámara con funda azul y correa roja", []),
        ("Zapatillas naranjas con cordones blancos", ["orange"]),
        ("Tasche mit neuem schwarzem Gurt", []),
        ("Violette Jacke mit gelben Knöpfen", ["purple"]),
        ("Zegarek ze srebrną tarczą", []),
        ("Żółta kurtka z różowymi guzikami", ["yellow"]),
        ("Koszula turkusowa", ["turquoise"]),
        ("Gray or beige", ["gray", "beige"]),
        ("Braun shaver", []),
    ],
)
def test_color_scope(text, expected):
    assert colors(text) == expected
    assert [s.value for s in parse(text).specs if s.attribute == "color"] == expected


def test_component_condition_and_color():
    assert not extract("Laptop with a new black case")
    assert compare("new", "New black case for laptop").is_match
    assert compare("new", "Used printer with new toner").has_conflict
    assert compare("new", "Impresora de nueva generación").is_unknown


@pytest.mark.parametrize(
    ("query", "titles"),
    [
        ("gray", ["Hellgrau", "Gris oscuro", "Biała torba", "Case with gray buttons"]),
        ("not green", ["Mint green", "Olive green", "Beige", "Gold watch"]),
        ("light brown", ["Dunkelbraun", "Brown", "Jasnobrązowy", "Light brown"]),
        ("purple", ["Lilac", "Сиреневая сумка", "Pink bag", "Bag with purple straps"]),
    ],
)
def test_color_batch_parity(query, titles):
    block = [f"{title} SKU T{i}" for i in range(12) for title in titles]
    results = [compare(query, title) for title in block]
    assert list(compare_many(query, block)) == results
    assert list(parse_many(block)) == list(map(parse, block))
    assert filter_results(query, block) == [
        t for t, r in zip(block, results, strict=True) if not r.has_conflict
    ]


def test_adjacent_colors_preserve_word_boundaries_and_original_evidence():
    titles = ["чёрный/жёлтый", "зелёный—синий", "red_blue", "infrared", "red-white"]
    assert [colors(t) for t in titles] == [
        ["black", "yellow"],
        ["green", "blue"],
        [],
        [],
        ["red", "white"],
    ]
    assert normalize(titles[0]) == "Black/Yellow"
    block = [f"{t} SKU K{i}" for i in range(10) for t in titles]
    results = list(compare_many("yellow", block))
    assert [s.source for s in results[0].checks[0].actual] == ["чёрный", "жёлтый"]
    assert results == [compare("yellow", t) for t in block]
    assert list(parse_many(block)) == list(map(parse, block))
