"""Directional colors, condition vocabulary and explicit screen sizes."""

import pytest

from speceq import compare, compare_many, filter_results, parse, parse_many


@pytest.mark.parametrize(
    ("query", "match", "conflict", "unknown"),
    [
        ("blue", "Navy coat", "Scarlet coat", "Coat with a blue logo"),
        ("navy", "Navy blue", "Sky blue", "Dark blue"),
        ("burgundy", "Weinrot", "Scarlet", "Red"),
        ("rot", "Bordowe", "Blauer Helm", "Helm mit rotem Logo"),
        ("new", "Never used", "Second-hand", "Camera with a new lens"),
        ("wie neu", "Neuwertig", "Fabrikneu", "Kamera mit neuem Akku"),
        ("refurbished", "Generalüberholte Kamera", "A estrenar", "Camera"),
        ("Monitor 24 cale", "Display 60.96 cm", "Monitor 25 in", "Monitor 24 W"),
        ("TV 32 inch", "32-inch TV", "TV 31-Zoll", "TV 32 in stock"),
        ("монитор 23,8 дюйма", "Экран 60,452 см", "Монитор 25″", "Монитор 23 Вт"),
        ("Laptop 14 inch", "Laptop 14 cali", "Laptop 13 cala", "Laptop 13 / 14 inch"),
    ],
)
def test_attribute_decisions(query, match, conflict, unknown):
    titles = [match, conflict, unknown]
    results = [compare(query, title) for title in titles]
    assert [r.status for r in results] == ["match", "conflict", "unknown"]
    block = titles * 40
    assert list(compare_many(query, block)) == results * 40
    assert list(parse_many(block)) == [parse(t) for t in titles] * 40
    assert filter_results(query, block) == [match, unknown] * 40


def test_screen_conversion_keeps_source():
    result = compare("27 inch", "Monitor, 68.58 cm screen")
    (spec,) = result.checks[0].actual
    assert (spec.value, spec.unit, spec.source) == ("27", "in", "68.58 cm screen")
    assert compare("27 inch", "Monitor width 68.58 cm").is_unknown
    assert compare("27 inch", "Monitor, 68.6 cm screen").has_conflict


def test_native_block_boundary_preserves_order_and_evidence():
    from speceq._native import NATIVE_BLOCK_SIZE

    query = "blue"
    pool = ["Navy jacket", "Red jacket", "Jacket", "Blue coat 📦"]
    titles = (pool * (NATIVE_BLOCK_SIZE // len(pool) + 1))[: NATIVE_BLOCK_SIZE + 1]
    expected = {t: compare(query, t) for t in pool}
    products = {t: parse(t) for t in pool}
    assert list(parse_many(titles)) == [products[t] for t in titles]
    assert list(compare_many(query, titles)) == [expected[t] for t in titles]
    assert filter_results(query, titles) == [t for t in titles if not expected[t].has_conflict]
