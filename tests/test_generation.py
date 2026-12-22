import random

import pytest

from speceq import Parser, compare, extract, generate_negatives


def test_reproducible_without_global_random_state():
    title = "iPhone 15 Pro 128GB Black"
    state = random.getstate()
    first = generate_negatives(title, seed=7)
    assert len(first) == 3
    assert {n.attribute for n in first[:2]} == {"storage", "color"}
    assert generate_negatives(title, seed=7, limit=1) == first[:1]
    assert generate_negatives(title, seed=7) == first
    assert generate_negatives(title, seed=8) != first
    assert random.getstate() == state


@pytest.mark.parametrize(
    "title,field",
    [
        ("SSD 256 GB", "storage"),
        ("SSD 1TB", "storage"),
        ("DDR4 16GB RAM", "ram"),
        ("Monitor 23.8 inch", "diagonal"),
        ("Экран 144 Гц", "frequency"),
        ("батарея 5000 мАч", "battery"),
        ("Кофе 0,5 кг", "mass"),
        ("Молоко 500 мл", "volume"),
        ("Charger 65W", "power"),
        ("Pencils 6 pcs", "count"),
        ("Куртка ЧЁРНАЯ", "color"),
    ],
)
def test_builtin_edits_preserve_text_and_have_real_evidence(title, field):
    variants = generate_negatives(title)
    assert variants
    for v in variants:
        assert v.attribute == field
        assert v.result == compare(title, v.title)
        (conflict,) = v.result.conflicts
        assert conflict.attribute == field
        before, after = conflict.expected[0], conflict.actual[0]
        assert before.value != after.value and before.unit == after.unit
        assert title.replace(before.source, after.source, 1) == v.title
        if field == "color":
            assert after.source.isupper() and after.source.endswith("Я")
        if field == "mass":
            assert "." not in after.source


def test_memory_pairs_do_not_change_models_or_ram():
    for original in ("iPhone 15/256 GB", "Galaxy S23 8/256 GB"):
        variants = generate_negatives(original)
        assert any("512 GB" in n.title for n in variants)
        for n in variants:
            assert n.attribute == "storage"
            assert n.title.partition("/")[0] == original.partition("/")[0]
            assert n.result == compare(original, n.title)
    assert not generate_negatives("iPhone 15/256 GB", replacements={"ram": ["16/256 GB"]})


def test_change_one_numeric_span_even_when_one_number_ends_with_another():
    original = "8 GB RAM 128 GB"
    assert [n.title for n in generate_negatives(original, replacements={"ram": ["16 GB"]})] == [
        "16 GB RAM 128 GB"
    ]


def test_only_single_verified_change_and_no_duplicate_canonical_values():
    title = "SSD 1 TB Black"
    variants = generate_negatives(
        title,
        limit=50,
        replacements={
            "storage": [
                "1000 GB",
                "512 GB",
                "512 GB",
                "0.512 TB",
                "256 GB Red",
                "256 GB Pro",
                "20 W",
                "2 TB",
            ],
            "color": ["Black", "black", "White", "Blue 10 W", "not white"],
        },
    )
    assert len(variants) == 3
    assert {(v.attribute, v.result.conflicts[0].actual[0].value) for v in variants} == {
        ("color", "white"),
        ("storage", "512"),
        ("storage", "2000"),
    }
    for n in variants:
        original = {s.attribute: s.value for s in extract(title)}
        actual = {s.attribute: s.value for s in extract(n.title)}
        assert original.keys() == actual.keys()
        assert [k for k in actual if original[k] != actual[k]] == [n.attribute]
        assert n.result == compare(title, n.title)


@pytest.mark.parametrize(
    "title",
    [
        "iPhone 15 Pro",
        "SSD 128GB 256GB",
        "SSD 256GB 256GB",
        "от 128 до 256 ГБ",
        "not black",
        "coffee 2 x 500 g",
        "milk 500 ml, 6 pcs",
    ],
)
def test_skip_ambiguous_unsupported_and_derived_values(title):
    assert not generate_negatives(title)


def test_packs_can_still_change_independent_fields():
    variants = generate_negatives("2 x 500 g black")
    assert variants and all(n.title.startswith("2 x 500 g ") for n in variants)
    assert all(n.attribute == "color" for n in variants)


def test_policy_and_custom_units():
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"kPa": 0.01}}})
    title = "Pump 8 bar black"
    opts = dict(
        parser=parser,
        replacements={"pressure": ["800 kPa", "805 kPa", "9 bar"], "color": ["white"]},
        tolerance={"pressure": 0.1},
        ignore="color",
    )
    (n,) = generate_negatives(title, **opts)
    assert n.title == "Pump 9 bar black"
    assert n.result == parser.compare(title, n.title, ignore="color", tolerance={"pressure": 0.1})
    assert not generate_negatives(title, required="mass", **opts)
    assert not generate_negatives("SSD 256GB", ignore="storage")


@pytest.mark.parametrize(
    "options",
    [
        {"limit": 0},
        {"limit": True},
        {"seed": None},
        {"replacements": {"bad": ["32 GB"]}},
        {"replacements": {"storage": "128 GB"}},
        {"replacements": {"storage": [""]}},
    ],
)
def test_invalid_arguments(options):
    with pytest.raises(ValueError):
        generate_negatives("SSD 256GB", **options)


@pytest.mark.parametrize(
    "title,attribute",
    [
        ("Phone Grade A", "grade"),
        ("Phone used", "condition"),
        ("Камера новая", "condition"),
        ("Кофе с сахаром", "sugar"),
        ("Кофе без кофеина", "caffeine"),
        ("shirt Cotton", "material"),
        ("wallet genuine leather", "material"),
    ],
)
def test_verified_categorical_changes(title, attribute):
    changes = generate_negatives(title)
    assert changes
    for v in changes:
        assert v.attribute == attribute
        assert v.result == compare(title, v.title)
        assert [c.attribute for c in v.result.conflicts] == [attribute]


def test_exclude_fills_limit_from_remaining_variants():
    title = "SSD 256 GB black"
    all_items = generate_negatives(title, limit=20)
    reserved = {n.title for n in all_items[:2]}
    assert generate_negatives(title, limit=2, exclude=reserved) == all_items[2:4]
    assert not generate_negatives(title, exclude=(v.title for v in all_items))
