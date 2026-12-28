import pytest

from speceq import Parser, _batch, compare, compare_many, filter_results, rerank, search

QUERY = "SSD 256 GB"
TITLES = ["SSD 512 GB", "SSD", "SSD 256 GB", "SSD 256 GB black", "SSD 128 GB", "SSD"]


def test_filter_and_stable_order():
    items = TITLES.copy()
    assert filter_results(QUERY, items) == items[1:4] + ["SSD"]
    assert filter_results(QUERY, items, mode="strict") == items[2:4]
    assert filter_results(QUERY, items, return_indices=True) == [1, 2, 3, 5]
    assert rerank(QUERY, iter(items), return_indices=True) == [2, 3, 1, 5, 0, 4]
    assert items == TITLES


@pytest.mark.parametrize("func", [filter_results, rerank])
def test_inputs(func):
    assert func(QUERY, []) == []
    with pytest.raises(TypeError):
        func(QUERY, "SSD")


def test_invalid_mode():
    with pytest.raises(ValueError, match="mode"):
        filter_results(QUERY, [], mode="other")


@pytest.mark.parametrize("size", [1, 31, 32, 255, 256, 257, 521])
@pytest.mark.parametrize(
    ("query", "settings"),
    [
        (QUERY, {}),
        ("SSD 256 GB black", {"ignore": ["color"]}),
        (QUERY, {"required": ["color"]}),
        (QUERY, {"tolerance": {"storage": 1}}),
        ("SSD >= 256 GB", {}),
        ("DDR4", {}),
        ("iPhone 15 128GB", {}),
    ],
)
def test_matches_full_comparison(query, settings, size):
    pool = TITLES + ["SSD 255 GB", "DDR3", "DDR4", "TV ８K", "iPhone 15 8/128 GB", "SSD 256 GB red"]
    items = tuple(pool[i % len(pool)] for i in range(size))
    results = list(compare_many(query, items, **settings))
    safe = [t for t, r in zip(items, results, strict=True) if not r.has_conflict]
    strict = [i for i, r in enumerate(results) if r.is_match]
    order = [
        i
        for status in ("match", "unknown", "conflict")
        for i, r in enumerate(results)
        if r.status == status
    ]
    assert filter_results(query, items, **settings) == safe
    assert (
        filter_results(query, iter(items), mode="strict", return_indices=True, **settings) == strict
    )
    assert rerank(query, items, return_indices=True, **settings) == order
    assert rerank(query, items, **settings) == [items[i] for i in order]


def test_custom_attributes():
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
    titles = ["1 MPa", "pump", "0.8 MPa"] * 12
    assert filter_results("8 bar", titles, parser=parser, mode="strict") == ["0.8 MPa"] * 12
    assert (
        rerank("8 bar", titles, parser=parser) == ["0.8 MPa"] * 12 + ["pump"] * 12 + ["1 MPa"] * 12
    )


@pytest.mark.parametrize("repeat", [1, 10])
def test_native_statuses(monkeypatch, repeat):
    if not _batch.available or not hasattr(_batch.compiler(), "statuses"):
        pytest.skip("native statuses unavailable")

    def unexpected(*args, **kwargs):
        pytest.fail("unexpected full comparison")

    monkeypatch.setattr(search, "_compare", unexpected)
    monkeypatch.setattr(search, "_compare_many", unexpected)
    assert filter_results(QUERY, TITLES * repeat, mode="strict") == TITLES[2:4] * repeat
    assert rerank(QUERY, TITLES * repeat)[: 2 * repeat] == TITLES[2:4] * repeat


@pytest.mark.parametrize(
    "query,title,status",
    [
        ("microSD Karte ab 256 GB", "Flash microSDXC 512 GB", "match"),
        ("microSD Karte ab 256 GB", "Flash microSD 1 TB", "match"),
        ("microSD ab 128 GB", "microSD 64 GB", "conflict"),
        ("microSD ab 128 GB", "SD card 256 GB", "conflict"),
        ("Laptop 32 GB RAM 1 TB SSD", "Notebook 32 GB Arbeitsspeicher SSD", "unknown"),
        ("Laptop 32 GB RAM 1 TB SSD", "Laptop 32 GB pamięci RAM dysk SSD", "unknown"),
        ("Laptop 16 GB RAM", "Notebook 32 GB Arbeitsspeicher", "conflict"),
        ("Laptop 16 GB RAM", "Laptop 16 GB pamięci RAM", "match"),
        ("Wasserkocher 1,7 l 2200 W", "Wasserkocher 1700 ml 2,2 kW", "match"),
        ("Kettle 1.5 L 1800 W", "Kettle 1500 ml 2 kW", "conflict"),
        ("Kettle X1200 1.7 L 2200 W", "Kettle X1350 1700 ml 2.2 kW", "conflict"),
        ("бумага А4 500 листов", "Бумага А4 5 пачек по 100 листов", "unknown"),
        ("Бумага А4 600 листов", "Бумага А4 4 пачки по 100 листов", "conflict"),
        ("Бумага А4 600 листов", "Бумага А3 3 упаковки по 200 листов", "conflict"),
        ("External SSD 1 TB", "SSD interno 1 TB", "conflict"),
        ("Внешний HDD 2 ТБ", "HDD zewnętrzny 2 TB", "match"),
        ("Schwarze Hülle", "Hülle tiefschwarz", "match"),
        ("Schwarze Hülle", "Weiße Hülle", "conflict"),
        ("Brown boots EU 42", "Black boots EU 42", "conflict"),
        ("Вода без газа 1 л", "Sparkling water 1 L", "conflict"),
        ("Kawa ziarnista bezkofeinowa", "Decaf coffee beans", "match"),
        ("Кофе в зёрнах 1 кг", "Ground coffee 1 kg", "conflict"),
        ("Café molido", "Kaffeekapseln", "conflict"),
        ("IP camera at least 4 MP 2.8mm", "IP-Kamera 6 MP 2,8 mm", "match"),
        ("IP camera 4MP 2.8mm", "IP camera 4 MP", "unknown"),
        ("IP camera 4MP 2.8mm", "IP camera 4 MP 6 mm", "conflict"),
        ("IP-камера от 5 Мп", "IP camera 4MP", "conflict"),
        ("PC power supply SFX 600W", "PSU SFX 600W ATX 3.1", "match"),
        ("Fuente de alimentación SFX como máximo 750 W", "PSU 650 W", "unknown"),
        ("Fuente de alimentación SFX como máximo 750 W", "PSU ATX 550 W", "conflict"),
        ("Harina de maíz como máximo 1 kg", "Harina de arroz 750 g", "conflict"),
        ("Karma dla psa łosoś maksymalnie 1 kg", "Karma dla psa wołowina 500 g", "conflict"),
        ("Dog food beef", "Dog food beef and lamb", "unknown"),
        ("como máximo 1 kg", "750 g", "match"),
        ("maksymalnie 2000 mAh", "2100 mAh", "conflict"),
        ("от 200 шт", "300 шт", "match"),
        ("at most 1000 pcs", "500 pcs", "match"),
        ("mindestens 100 Stück", "50 Stück", "conflict"),
        ("100-200 szt.", "150 szt.", "match"),
        ("Switch at least 8 LAN ports", "Switch 16 ports", "match"),
        ("Switch at least 8-port", "Switch 4 ports", "conflict"),
        ("Switch >=2.5 Gbps", "Switch 1000 Mbps", "conflict"),
        ("Fan >=120mm", "Fan 14 cm", "match"),
        ("Pan Ø24 cm", "Pan 240 mm", "match"),
        ("Шланг до 10 м 19 мм", "Garden hose 500 cm 19 mm", "match"),
        ("Шланг до 10 м 19 мм", "Garden hose 5 m 25 mm", "conflict"),
        ("Regular coffee", "Decaf coffee", "conflict"),
        ("Decaf coffee beans", "Coffee beans regular", "conflict"),
        ("Decaf coffee", "Coffee regular grind", "unknown"),
        ("LED warm white", "LED cool white", "conflict"),
        ("LED warm white", "LED blanco cálido", "match"),
        ("LED warm white", "LED 3000K", "unknown"),
        ("Leche 2 litros", "Leche 2000 ml", "match"),
        ("Leche 1 litro", "Leche 500 ml", "conflict"),
        ("2 litry", "2 литра", "match"),
    ],
)
def test_search_evidence(query, title, status):
    result = compare(query, title)
    assert result.status == status
    block = [title] * 32
    assert list(compare_many(query, block)) == [result] * 32
    assert filter_results(query, block) == ([] if status == "conflict" else block)
    assert filter_results(query, block, mode="strict") == (block if status == "match" else [])


def test_search_aliases_do_not_turn_codes_or_unrelated_words_into_requirements():
    from speceq import extract

    for title in ("Ground cable", "Bean bag", "SD video", "Internal battery", "Braun shaver"):
        assert not extract(title)
    assert all(s.operator == "eq" for s in extract("AB256 GB"))
    assert compare("microSD 128 GB", "microSDXC 256 GB").has_conflict


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("Monitor 24 inch", "Desk arm for 24 inch monitor"),
        ("Зарядка USB-C 45 Вт", "Кабель USB-C 45 Вт"),
        ("Adapter für microSD", "microSD Karte"),
        ("microSDXC 512 GB", "Adaptador para microSDXC 512 GB"),
        ("Engine oil", "Empty oil bottle"),
        ("Winter boots", "Thermal insoles"),
        ("Laptop 16 GB RAM", "Komputer stacjonarny 16 GB RAM"),
        ("Electric kettle", "Kettle base"),
        ("Bettbezug", "Bettdecke"),
        ("SSD externo", "HDD externo"),
        ("Leche sin lactosa", "Leche con lactosa"),
        ("Yogurt", "Milk"),
        ("Kask rowerowy", "Kask motocyklowy"),
        ("Листовой чай", "Чай в пакетиках"),
        ("Wandfarbe", "Grundierung"),
        ("Бумага А4", "Папка А4"),
        ("Backpack", "Backpack rain cover"),
        ("Backpack", "Duffel bag"),
        ("LED bulb", "Lamp holder"),
    ],
)
def test_product_type_conflicts(query, title):
    for left, right in ((query, title), (title, query)):
        result = compare(left, right)
        assert [c.attribute for c in result.conflicts] == ["product_type"]
        block = [right] * 32
        assert list(compare_many(left, block)) == [result] * 32
        assert filter_results(left, block) == []


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("monitor", "Monitor stand included"),
        ("monitor", "Monitor with adjustable stand"),
        ("monitor stand", "Stand for monitor"),
        ("microSD", "microSD adapter + card"),
        ("microSD", "microSD Karte mit Adapter"),
        ("зарядка", "Зарядка и кабель"),
        ("SSD", "SSD/HDD enclosure"),
        ("USB-C charger", "USB-C 65 W"),
        ("SSD portátil", "SSD externo"),
        ("Laptop", "Desktop charger"),
        ("Paint", "Primer and paint"),
        ("Laptop 16 GB RAM", "16 GB RAM"),
    ],
)
def test_ambiguous_types_do_not_contradict(query, title):
    assert not compare(query, title).has_conflict
    assert filter_results(query, [title] * 32) == [title] * 32


def test_reused_titles_do_not_cache_a_query_decision():
    titles = ["Cable", "Charger", "Hub"] * 16
    for query, rejected in [("Charger", "Cable"), ("Cable", "Charger"), ("Hub", None)]:
        assert filter_results(query, titles) == [t for t in titles if t != rejected]


def test_query_evidence_cache_respects_policy_and_clear():
    from speceq import cache, core

    cache.clear_parse_cache()
    q = "Switch 8 ports 2.5 Gbps"
    title = "Switch 8 ports 1 Gbps"
    assert filter_results(q, [title]) == []
    assert filter_results(q, [title], ignore="link_speed") == [title]
    assert compare(q, title).has_conflict
    cache.clear_parse_cache()
    assert core._query_specs.cache_info().currsize == 0


def test_network_quantities_and_count_limits():
    from speceq import extract, normalize

    assert normalize("2.5 Gbps") == "2.5 Gbps"
    assert not extract("10 GBps")
    assert [s.value for s in extract("8-port switch") if s.attribute == "port_count"] == ["8"]
    assert {s.attribute for s in extract("at least 10 pcs 500 ml")} == {"count", "volume"}
    assert compare("2.5 Gbps", "2490 Mbps", tolerance={"link_speed": 10}).is_match


def test_query_guards_follow_the_query_when_reusing_titles():
    titles = ["Фотоаппарат", "кольцо", "рубанок", "камера", "ремешок"] * 8
    for query, keep in [
        ("камера", {3}),
        ("смартфон камера", set(range(5))),
        ("кольцо", {1, 4}),
        ("ремешок кольцо", set(range(5))),
        ("рубанок", {2}),
        ("камера", {3}),
    ]:
        safe = [i for i in range(len(titles)) if i % 5 in keep]
        rejected = [i for i in range(len(titles)) if i % 5 not in keep]
        assert filter_results(query, titles, return_indices=True) == safe
        assert rerank(query, titles, return_indices=True) == safe + rejected
        assert list(compare_many(query, titles)) == [compare(query, t) for t in titles]
