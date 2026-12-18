import json
from decimal import localcontext
from itertools import product

import pytest

from speccheck import Spec, compare, compare_many, extract


@pytest.mark.parametrize(
    "query,title",
    [
        ("кофе 1 кг", "coffee 1000 g"),
        ("масло 5W-30", "Oil 5w30"),
        ("205/55 R16", "205/55р16"),
        ("1 TB", "1000 ГБ"),
        ("8/256 GB", "8 GB RAM 256 GB"),
        ("8/256 GB", "ОЗУ 8 ГБ, 256 ГБ"),
        ("16 GB RAM", "RAM: 16 GB"),
        ("1.5 kW", "1500 Вт"),
        ("120hz", "120 Гц"),
        ("5000 мАч", "5000 mAh"),
        ("24 pcs", "24 шт."),
        ("10 x 20 cm", "100х200 мм"),
        ("1×2×0,5 м", "1000 * 2000 * 500 mm"),
        ("8/1 TB", "8 ГБ ОЗУ 1000 ГБ"),
        ("2 × 125 г", "0,125 kg x 2 pcs"),
        ("256 GB", "8/256 ГБ"),
        ("1 l", "1000 ml, 1 l"),
        ("SSD 1 TB", "SSD 1 TB 5 W"),
        ("6 × 500 ml", "500 мл, 6 шт"),
        ("2 x 500 g", "2 pcs 500 g"),
    ],
)
def test_match(query, title):
    result = compare(query, title)
    assert result.status == "match"
    assert result.is_match is True
    assert not result.conflicts


@pytest.mark.parametrize(
    "query,title,attribute",
    [
        ("Pixel 8 256 ГБ", "Pixel 8 128 GB", "storage"),
        ("8/128 GB", "12/128 GB", "ram"),
        ("8/128 GB", "256 GB", "storage"),
        ("1 TB", "1024 GB", "storage"),
        ("205/55R16", "205/60 R16", "tire"),
        ("5W30", "5W-40", "viscosity"),
        ("5 кг", "5 г", "mass"),
        ("6x500 ml", "6x0.4 l", "volume"),
        ("3 pcs", "2 штуки", "count"),
        ("20x30cm", "30x20cm", "dimensions"),
        ("120 Hz", "60 Гц", "frequency"),
        ("2 kW", "2 W", "power"),
        ("3500 mAh", "5000 мАч", "battery"),
    ],
)
def test_conflict(query, title, attribute):
    r = compare(query, title)
    assert r.has_conflict is True
    assert attribute in {c.attribute for c in r.conflicts}
    assert json.loads(json.dumps(r.to_dict()))["status"] == "conflict"


@pytest.mark.parametrize(
    "query,title",
    [
        ("", ""),
        ("phone", "phone"),
        ("1 kg", "кофе"),
        ("256 GB", "RAM 256 GB"),
        ("8/256 GB", "256 GB"),
        ("128 GB", "128 GB / 256 GB"),
        ("128 GB or 256 GB", "128 GB"),
        ("1l", "1kg"),
        ("10 шт", ""),
        ("X256GB", "128GB"),
        ("5W-30", "5 W"),
        ("8GB", "8GBps"),
        ("12 GB RAM", "12 GB"),
        ("6x500ml", "500ml"),
        ("5 kg", "-5 kg"),
        ("5 kg", "0.12345675 kg"),
    ],
)
def test_unknown(query, title):
    r = compare(query, title)
    assert r.status == "unknown"
    assert r.is_unknown is True
    assert not r.conflicts


@pytest.mark.parametrize(
    "times,volume,reverse", list(product("xх×*", ["500ml", "0.5 l", "0,500 Л"], [True, False]))
)
def test_pack_variants(times, volume, reverse):
    parts = ["6", volume]
    title = times.join(reversed(parts) if reverse else parts)
    assert compare("6 x 500 мл", title).status == "match"


def test_same_total_different_pack():
    r = compare("water 6x500 ml", "water 3 × 1 L")
    assert {c.attribute for c in r.conflicts} == {"count", "volume"}
    assert r.checks[-1].attribute == "total_volume"
    assert r.checks[-1].status == "match"


def test_evidence():
    assert extract("pack 0,500 кг!") == (Spec("mass", "500", "g", "0,500 кг"),)


def test_decimal_context_does_not_change_results():
    with localcontext() as context:
        context.prec = 2
        assert compare("0.123 kg", "124 g").status == "conflict"


def test_iterator_is_lazy_and_preserves_order():
    def candidates():
        yield "1 kg"
        yield "10 g"
        raise RuntimeError("stop")

    results = compare_many("1000g", candidates())
    assert next(results).status == "match"
    assert next(results).status == "conflict"
    with pytest.raises(RuntimeError):
        next(results)


def test_input_errors():
    with pytest.raises(TypeError):
        extract(None)
    with pytest.raises(TypeError):
        list(compare_many("1 kg", "1 kg"))


@pytest.mark.parametrize(
    "title,expected",
    [
        ("1 kg", (True, False, False)),
        ("500 g", (False, True, False)),
        ("coffee", (False, False, True)),
    ],
)
def test_exclusive_booleans(title, expected):
    result = compare("coffee 1 kg", title)
    assert result == next(compare_many("coffee 1 kg", [title]))
    data = result.to_dict()
    for key, value in zip(("is_match", "has_conflict", "is_unknown"), expected, strict=True):
        assert getattr(result, key) is value
        assert data[key] is value
