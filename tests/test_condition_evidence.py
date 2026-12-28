"""Sale grade, operation and cosmetic wear are different observations."""

import pytest

from speceq import (
    compare,
    compare_many,
    compare_products,
    extract,
    filter_results,
    parse,
    parse_many,
    rerank,
)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Camera has minor scratches", ["cosmetic_wear"]),
        ("Kamera mit starken Gebrauchsspuren", ["worn"]),
        ("Часы с потёртостями", ["cosmetic_wear"]),
        ("Смартфон с трещиной на экране", ["damaged"]),
        ("Laptop with broken screen", ["damaged"]),
        ("Tablet with cracked screen protector", []),
        ("New camera with broken charger", ["new"]),
        ("Laptop in damaged packaging", []),
        ("Новый телефон в повреждённой коробке", ["new"]),
        ("New tablet with no scratches", ["new"]),
        ("Телефон в рабочем состоянии", ["working"]),
        ("Не в рабочем состоянии", ["broken"]),
        ("Ноутбук не использовался", ["new"]),
        ("Never worn jacket", ["new"]),
        ("Исправный ноутбук с б/у зарядкой", ["working"]),
        ("Teléfono sin marcas de uso", ["no_wear"]),
        ("Aparat bez śladów użytkowania", ["no_wear"]),
        ("Ex-display fridge", ["display"]),
        ("Планшет на запчасти", ["for_parts"]),
        ("Telefon nie włącza się", ["broken"]),
        ("Роутер не вскрывался", ["new"]),
        ("Наушники не работают", ["broken"]),
        ("Ноутбук после года работы, аккумулятор новый", ["used"]),
        ("Велосипед с пробегом 0 км", []),
        ("Новая серия принтеров", []),
    ],
)
def test_condition_sources(title, expected):
    for specs in (extract(title), parse(title).specs):
        assert [s.value for s in specs if s.attribute == "condition"] == expected


@pytest.mark.parametrize(
    ("query", "match", "conflict", "unknown"),
    [
        ("used", "Used and fully functional", "Factory sealed", "Fully functional"),
        ("broken", "Used laptop won't power on", "Used, works perfectly", "Scratched laptop"),
        ("like new", "Wie neu", "Laptop with cracked screen", "Works perfectly"),
        ("new", "New, no signs of wear", "Ex-display unit", "No signs of wear"),
        ("not new", "Used, fully functional", "Factory sealed", "Working"),
        ("used and fully functional", "Used, works perfectly", "Used but broken", "Used"),
        ("б/у", "Сильно изношен", "Новый", "Новый или б/у"),
        ("неисправен", "Не включается", "Полностью исправен", "На запчасти"),
        ("без следов износа", "Ohne Gebrauchsspuren", "Minor scratches", "Used"),
        ("for parts", "На запчасти", "Like new", "Broken"),
    ],
)
def test_mixed_evidence(query, match, conflict, unknown):
    titles = [match, conflict, unknown]
    assert [compare(query, t).status for t in titles] == ["match", "conflict", "unknown"]
    block = [f"SKU A{i:04d} {t}" for i in range(16) for t in titles]
    results = [compare(query, t) for t in block]
    assert list(compare_many(query, block)) == results
    assert list(parse_many(block)) == list(map(parse, block))
    assert filter_results(query, block) == [
        t for t, r in zip(block, results, strict=True) if not r.has_conflict
    ]
    assert rerank(query, block) == [
        t
        for status in ("match", "unknown", "conflict")
        for t, r in zip(block, results, strict=True)
        if r.status == status
    ]


def test_condition_policy_and_product_order():
    used = "iPhone 15 used, fully functional"
    faulty = "iPhone 15 used, broken"
    for a, b in ((used, faulty), (faulty, used)):
        assert compare_products(a, b).relation == "variant"
        assert compare_products(a, b, ignore="condition").relation == "same"
    check = compare("broken", used).checks[0]
    assert [s.source for s in check.actual] == ["used", "fully functional"]
    assert compare("phone", "phone", required="condition").is_unknown
    assert compare("phone", "phone used, fully functional", required="condition").is_match
    assert compare("phone", "phone new/used", required="condition").is_unknown
