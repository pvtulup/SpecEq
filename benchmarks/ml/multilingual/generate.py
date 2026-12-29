"""Create the frozen synthetic search pools without model or catalog inputs."""

import csv
import json
from pathlib import Path
from random import Random

ROOT = Path(__file__).parent
LANG = "en ru de es pl".split()
# Two related product types per family, with comparable specifications.
# Split entire families before generating offers, including all translations.
FAMILIES = """
train|audio|Bluetooth headphones|Bluetooth-наушники|Bluetooth-Kopfhörer|auriculares Bluetooth|słuchawki Bluetooth|wireless speaker|беспроводная колонка|Funklautsprecher|altavoz inalámbrico|głośnik bezprzewodowy|color|hours|tech
train|heat|convector heater|конвектор|Konvektor|convector eléctrico|grzejnik konwektorowy|fan heater|тепловентилятор|Heizlüfter|termoventilador|termowentylator|heat|color|home
train|paper|sketchbook|скетчбук|Skizzenbuch|cuaderno de dibujo|szkicownik|notebook for writing|блокнот|Notizbuch|libreta|notes|paper|sheets|plain
train|soap|liquid soap|жидкое мыло|Flüssigseife|jabón líquido|mydło w płynie|shower gel|гель для душа|Duschgel|gel de ducha|żel pod prysznic|volume|scent|plain
train|charge|wall charger|сетевое зарядное устройство|Netzladegerät|cargador de pared|ładowarka sieciowa|car charger|автомобильная зарядка|Autoladegerät|cargador de coche|ładowarka samochodowa|charge|port|tech
train|fabrics|pillowcase|наволочка|Kissenbezug|funda de almohada|poszewka na poduszkę|cushion insert|подушка для декора|Kissenfüllung|relleno de cojín|wkład do poduszki|size|fabric|plain
train|display|gaming monitor|игровой монитор|Gaming-Monitor|monitor para juegos|monitor gamingowy|office monitor|офисный монитор|Büromonitor|monitor de oficina|monitor biurowy|screen|panel|tech
train|pet|dry cat food|сухой корм для кошек|Katzentrockenfutter|pienso para gatos|sucha karma dla kotów|dry dog food|сухой корм для собак|Hundetrockenfutter|pienso para perros|sucha karma dla psów|mass|flavor|plain
train|storage|external SSD|внешний SSD|externe SSD|SSD externo|zewnętrzny SSD|USB flash drive|USB-флешка|USB-Stick|memoria USB|pamięć USB|storage|color|tech
train|light|desk lamp|настольная лампа|Tischlampe|lámpara de mesa|lampka biurkowa|wall lamp|настенный светильник|Wandleuchte|aplique de pared|kinkiet|kelvin|lumens|home
train|clothes|sports shirt|спортивная футболка|Sportshirt|camiseta deportiva|koszulka sportowa|hoodie|худи|Kapuzenpullover|sudadera con capucha|bluza z kapturem|clothing|color|sport
train|computer|desktop PC|настольный компьютер|Desktop-PC|ordenador de sobremesa|komputer stacjonarny|mini PC|мини-ПК|Mini-PC|miniordenador|minikomputer|ram|cpu|tech
dev|drinks|travel mug|термокружка|Thermobecher|taza térmica|kubek termiczny|sports bottle|спортивная бутылка|Sportflasche|botella deportiva|bidon sportowy|volume|color|plain
dev|cables|charging cable|кабель зарядки|Ladekabel|cable de carga|kabel ładowania|extension cable|кабель-удлинитель|Verlängerungskabel|cable alargador|przedłużacz|length|port|tech
dev|kitchen|electric kettle|электрочайник|Wasserkocher|hervidor eléctrico|czajnik elektryczny|coffee machine|кофемашина|Kaffeemaschine|cafetera|ekspres do kawy|heat|color|home
dev|graphics|graphics card|видеокарта|Grafikkarte|tarjeta gráfica|karta graficzna|external GPU enclosure|внешний бокс с видеокартой|externe GPU mit Gehäuse|GPU externa con carcasa|zewnętrzny układ graficzny z obudową|gpu|finish|tech
test|mobile|smartphone|смартфон|Smartphone|teléfono inteligente|smartfon|tablet computer|планшет|Tablet-PC|tableta|tablet|storage|ram|tech
test|food|rolled oats|овсяные хлопья|Haferflocken|copos de avena|płatki owsiane|breakfast cereal|сухой завтрак|Frühstücksflocken|cereales de desayuno|płatki śniadaniowe|mass|taste|plain
test|garden|garden hose|садовый шланг|Gartenschlauch|manguera de jardín|wąż ogrodowy|drip irrigation line|линия капельного полива|Tropfschlauch|tubo de goteo|linia kroplująca|garden|diameter|plain
test|laptops|gaming laptop|игровой ноутбук|Gaming-Notebook|portátil gaming|laptop gamingowy|workstation laptop|мобильная рабочая станция|mobile Workstation|estación de trabajo portátil|mobilna stacja robocza|cpu|ram|tech
""".strip().splitlines()


def units(numbers, unit, ru=None):
    return [[f"{x} {unit}", f"{x} {ru or unit}", f"{x}{unit}"] for x in numbers.split()]


def terms(*rows):
    return [s.split("|") for s in rows]


FIELDS = {
    "hours": units("8 12 16 24 32", "h", "ч"),
    "heat": units("800 1000 1200 1500 2000", "W", "Вт"),
    "charge": units("18 25 45 65 100", "W", "Вт"),
    "color": terms(
        "black|черный|schwarz|negro|czarny",
        "white|белый|weiß|blanco|biały",
        "blue|синий|blau|azul|niebieski",
        "red|красный|rot|rojo|czerwony",
        "green|зеленый|grün|verde|zielony",
    ),
    "paper": [[s] for s in ("A4", "A5", "A6", "B5", "B6")],
    "sheets": [
        [f"{n} sheets", f"{n} листов", f"{n} Blatt", f"{n} hojas", f"{n} kartek"]
        for n in (40, 60, 80, 100, 120)
    ],
    "volume": units("250 300 500 750 1000", "ml", "мл"),
    "mass": units("250 500 750 1000 2000", "g", "г"),
    "scent": terms(
        "lemon|лимон|Zitrone|limón|cytryna",
        "mint|мята|Minze|menta|mięta",
        "rose|роза|Rose|rosa|róża",
        "lavender|лаванда|Lavendel|lavanda|lawenda",
    ),
    "port": terms("USB-C|USB Type-C", "USB-A|USB Type-A", "Micro USB|Micro-USB", "Lightning"),
    "size": [[f"{n} x {n} cm", f"{n} × {n} см", f"{n}×{n} cm"] for n in (30, 35, 40, 45, 50)],
    "fabric": terms(
        "cotton|хлопок|Baumwolle|algodón|bawełna",
        "polyester|полиэстер|Polyester|poliéster|poliester",
        "linen|лен|Leinen|lino|len",
        "silk|шелк|Seide|seda|jedwab",
    ),
    "screen": [
        [f"{n} inch", f"{n} дюймов", f"{n} Zoll", f"{n} pulgadas", f"{n} cali", f"{n}″"]
        for n in (24, 27, 28, 32, 34)
    ],
    "panel": terms("IPS", "VA", "TN", "OLED"),
    "flavor": terms(
        "salmon|лосось|Lachs|salmón|łosoś",
        "turkey|индейка|Pute|pavo|indyk",
        "beef|говядина|Rind|ternera|wołowina",
        "chicken|курица|Huhn|pollo|kurczak",
    ),
    "storage": units("64 128 256 512 1000", "GB", "ГБ"),
    "ram": [[f"{n} GB RAM", f"{n} ГБ ОЗУ", f"RAM {n}GB"] for n in (4, 8, 16, 24, 32)],
    "kelvin": units("2700 3000 4000 5000 6500", "K"),
    "lumens": units("300 500 700 900 1200", "lm", "лм"),
    "clothing": terms("XS", "S", "M", "L", "XL"),
    "cpu": terms("Ryzen 5 5600", "Ryzen 7 5700", "Core i5-12400", "Core i7-12700", "Ryzen 5 7600"),
    "length": units("1 2 3 4 5", "m", "м"),
    "garden": units("10 15 20 25 30", "m", "м"),
    "diameter": units("12 16 19 25", "mm", "мм"),
    "gpu": terms("RTX 3060", "RTX 4060", "RTX 4070", "RX 7600", "RX 7700"),
    "finish": terms(
        "matte|матовый|matt|mate|matowy",
        "glossy|глянцевый|glänzend|brillante|błyszczący",
        "satin|сатиновый|seidenmatt|satinado|satynowy",
        "brushed|брашированный|gebürstet|cepillado|szczotkowany",
    ),
    "taste": terms(
        "vanilla|ваниль|Vanille|vainilla|wanilia",
        "chocolate|шоколад|Schokolade|chocolate|czekolada",
        "honey|мед|Honig|miel|miód",
        "apple flavor|со вкусом яблока|Apfelgeschmack|sabor a manzana|smak jabłkowy",
    ),
}
FIELDS["storage"][-1].extend(["1 TB", "1 ТБ"])
FIELDS["mass"][-2].extend(["1 kg", "1 кг"])
FIELDS["mass"][-1].extend(["2 kg", "2 кг"])
FIELDS["volume"][-1].extend(["1 L", "1 л"])
BRANDS = {
    "tech": "ASUS Lenovo Samsung HP Acer Dell Sony Xiaomi".split(),
    "home": "Philips Bosch LG Panasonic Siemens".split(),
    "sport": "Nike Adidas Puma Reebok".split(),
}


def write(name, columns, rows):
    with (ROOT / name).open("w", encoding="utf8", newline="") as f:
        out = csv.DictWriter(
            f, fieldnames=columns.split(), extrasaction="ignore", lineterminator="\n"
        )
        out.writeheader()
        out.writerows(rows)


def main():
    rng = Random(17041)
    lex = []

    def register(kind, aliases):
        lex.append(dict(kind=kind, value=aliases[0], aliases=list(dict.fromkeys(aliases))))

    for kind, values in FIELDS.items():
        for aliases in values:
            register(kind, aliases)
    for brands in BRANDS.values():
        for name in brands:
            register("brand", [name])
    rows = []
    pairs = set()
    queries = set()
    for g, line in enumerate(FAMILIES):
        split, family, *rest = line.split("|")
        f1, f2, sector = rest[-3:]
        types = [rest[:5], rest[5:10]]
        for names in types:
            register("type", names)
        for side in range(2):
            combos = [(i, j) for i in range(len(FIELDS[f1])) for j in range(len(FIELDS[f2]))]
            rng.shuffle(combos)
            for k, (i, j) in enumerate(combos[:20]):
                code = f"SKU Q{g:02d}{side}-{k:03d}"
                other = code + "B"
                for alias in (code, other):
                    register("sku", [alias])
                for lang, lc in enumerate(LANG):
                    attrs = {"type": types[side], f1: FIELDS[f1][i], f2: FIELDS[f2][j]}
                    if sector != "plain" and rng.random() < 0.66:
                        attrs["brand"] = [rng.choice(BRANDS[sector])]
                    if k % 4 == 0:
                        attrs["sku"] = [code]

                    def render(values, locale):
                        def phrase(options):
                            if (
                                len(options) == 5
                                and locale == 4
                                and options[-1] in ("1 ТБ", "1 кг", "2 кг", "1 л")
                            ):
                                return options[3]
                            if len(options) >= 5:
                                return (
                                    options[locale]
                                    if len(options) == 5 or rng.random() < 0.72
                                    else options[-1]
                                )
                            if len(options) == 1:
                                return options[0]
                            if len(options) == 2:
                                return rng.choice(options)
                            if locale == 1:
                                return options[1]
                            return rng.choice([options[0], options[2]])

                        parts = [phrase(v) for v in values.values()]
                        rng.shuffle(parts)
                        text = rng.choice([" ", " ", " ", ", ", " · ", " | ", "; "]).join(parts)
                        return text.upper() if rng.random() < 0.13 else text

                    query = render(attrs, lang)
                    while query.casefold() in queries:
                        query = render(attrs, lang)
                    queries.add(query.casefold())
                    group = f"{lc}-{g:02d}-{side}-{k:02d}"
                    kinds = list(attrs)[1:]
                    yes, unknown = rng.randint(2, 4), rng.randint(1, 3)
                    plans = ["yes"] * yes + ["unsure"] * unknown + ["no"] * (10 - yes - unknown)
                    rng.shuffle(plans)
                    for rank, label in enumerate(plans, 1):
                        for _ in range(150):
                            locale = (
                                rng.choice([a for a in range(5) if a != lang])
                                if rng.random() < 0.22
                                else lang
                            )
                            offer = attrs.copy()
                            if label == "unsure":
                                del offer[rng.choice(kinds)]
                            if label == "no":
                                change = rng.choice(kinds + ["type"])
                                if change == "type":
                                    offer["type"] = types[1 - side]
                                elif change == "brand":
                                    offer["brand"] = [
                                        rng.choice(
                                            [v for v in BRANDS[sector] if v != attrs["brand"][0]]
                                        )
                                    ]
                                elif change == "sku":
                                    offer["sku"] = [other]
                                else:
                                    offer[change] = rng.choice(
                                        [v for v in FIELDS[change] if v != attrs[change]]
                                    )
                                if rng.random() < 0.24:
                                    del offer[rng.choice([v for v in kinds if v != change])]
                            if sector != "plain" and "brand" not in attrs and rng.random() < 0.65:
                                offer["brand"] = [rng.choice(BRANDS[sector])]
                            title = render(offer, locale)
                            pair = (query.casefold(), title.casefold())
                            if pair not in pairs and pair[0] != pair[1]:
                                pairs.add(pair)
                                break
                        else:
                            raise ValueError(group)
                        rows.append(
                            dict(
                                pool=group,
                                split=split,
                                family=family,
                                lang=lc,
                                title_lang=LANG[locale],
                                rank=rank,
                                query=query,
                                title=title,
                                plan=label,
                            )
                        )
    rng.shuffle(rows)
    for i, r in enumerate(rows):
        r["id"] = f"P{i:05d}"
    assert len(rows) == 40000 and len(queries) == 4000
    (ROOT / "lexicon.json").write_text(json.dumps(lex, ensure_ascii=False), "utf8")
    write("blind.csv", "id query title", rows)
    sample = [
        next(
            r
            for r in rows
            if r["lang"] == lc and r["family"] == family and r["pool"].split("-")[2] == str(side)
        )
        for lc in LANG
        for family in sorted({r["family"] for r in rows})
        for side in range(2)
    ]
    rng.shuffle(sample)
    write("sample.csv", "id query title", sample)
    write("design.csv", "id pool split family lang title_lang rank plan", rows)


if __name__ == "__main__":
    main()
