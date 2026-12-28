"""Keep color and condition evidence on the item being described."""

import pytest

from speceq import compare, compare_many, extract, filter_results, parse, parse_many, rerank


@pytest.mark.parametrize(
    ("text", "field", "expected"),
    [
        ("Camera with a new battery", "condition", []),
        ("New battery for camera", "condition", ["new"]),
        ("Used camera with a new lens", "condition", ["used"]),
        ("Новый телефон с б/у зарядкой", "condition", ["new"]),
        ("Ноутбук с восстановленной клавиатурой", "condition", []),
        ("Móvil con batería nueva", "condition", []),
        ("Kamera mit neuem Akku", "condition", []),
        ("Black headphones with white cable", "color", ["black"]),
        ("Blue shoes with red laces", "color", ["blue"]),
        ("Чехол для красного телефона", "color", []),
        ("Синий рюкзак с красным логотипом", "color", ["blue"]),
        ("Helm rot mit schwarzem Gurt", "color", ["red"]),
        ("Tasche mit schwarzem Gurt", "color", []),
        ("Buty niebieskie z czerwonym logo", "color", ["blue"]),
        ("Funda azul con borde rojo", "color", ["blue"]),
        ("Lámpara negra de luz blanca", "color", ["black"]),
        ("Лампа чёрная, свет белый", "color", ["black"]),
        ("Lamp black, light white", "color", ["black"]),
        ("Desk lamp, cool white LED light", "color", []),
        ("Light blue shirt", "color", ["blue"]),
        ("Black light jacket", "color", ["black"]),
        ("White cable for phone", "color", ["white"]),
        ("Black case for iPhone 15", "color", ["black"]),
        ("Battery, new", "condition", ["new"]),
        ("Acme, new phone", "condition", ["new"]),
        ("Vento, black keyboard", "color", ["black"]),
        ("Лампа, корпус красный", "color", []),
        ("Лампа, белый корпус", "color", []),
        ("Camera, new battery", "condition", []),
        ("Телефон чёрный или белый", "color", ["black", "white"]),
    ],
)
def test_attachment(text, field, expected):
    for specs in (extract(text), parse(text).specs):
        assert [s.value for s in specs if s.attribute == field] == expected


@pytest.mark.parametrize(
    ("query", "titles"),
    [
        (
            "new camera",
            [
                "Camera with a new battery",
                "New camera with used lens",
                "Used camera with a new battery",
            ],
        ),
        (
            "red shoes",
            ["Shoes with red lining", "Red shoes with blue laces", "Blue shoes with red laces"],
        ),
    ],
)
def test_secondary_evidence_across_batches(query, titles):
    block = titles * 180
    reference = [compare(query, title) for title in titles]
    assert [r.status for r in reference] == ["unknown", "match", "conflict"]
    assert not reference[0].checks[0].actual
    assert reference[2].conflicts[0].actual[0].source == titles[2].split()[0]
    assert list(compare_many(query, block)) == reference * 180
    assert list(parse_many(block)) == [parse(t) for t in titles] * 180
    assert filter_results(query, block) == titles[:2] * 180
    assert filter_results(query, block, mode="strict") == [titles[1]] * 180
    assert rerank(query, block) == [titles[1]] * 180 + [titles[0]] * 180 + [titles[2]] * 180
