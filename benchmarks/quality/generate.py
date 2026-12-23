"""Build the frozen synthetic comparison corpus. No SpecEq dependency or input files."""

import csv
from pathlib import Path

LANGS = ("en", "ru", "de", "es", "pl")
ROOT = Path(__file__).parent
COLUMNS = (
    "id",
    "split",
    "language",
    "title_language",
    "category",
    "family",
    "fields",
    "changed",
    "query",
    "title",
    "expected",
)

# One line per family. The final family of each category is held out across languages.
CATALOG = {
    ("mobile", "storage", "color"): """
Smartphone|Смартфон|Smartphone|Teléfono móvil|Smartfon
Tablet|Планшет|Tablet|Tableta|Tablet
E-reader|Электронная книга|E-Book-Reader|Lector electrónico|Czytnik e-booków
Music player|Аудиоплеер|Musikplayer|Reproductor de música|Odtwarzacz muzyczny
Portable console|Портативная консоль|Handheld-Konsole|Consola portátil|Konsola przenośna""",
    ("displays", "diagonal", "refresh"): """
Gaming monitor|Игровой монитор|Gaming-Monitor|Monitor gaming|Monitor gamingowy
Portable monitor|Портативный монитор|Tragbarer Monitor|Monitor portátil|Monitor przenośny
Office monitor|Офисный монитор|Büromonitor|Monitor de oficina|Monitor biurowy
Curved monitor|Изогнутый монитор|Gebogener Monitor|Monitor curvo|Zakrzywiony monitor
Smart TV|Умный телевизор|Smart-TV|Televisor inteligente|Telewizor Smart TV""",
    ("computers", "ram", "ssd"): """
Laptop|Ноутбук|Notebook|Portátil|Laptop
Mini PC|Мини-ПК|Mini-PC|Mini PC|Mini PC
Workstation|Рабочая станция|Workstation|Estación de trabajo|Stacja robocza
Gaming PC|Игровой ПК|Gaming-PC|PC gaming|Komputer gamingowy
All-in-one PC|Моноблок|All-in-One-PC|PC todo en uno|Komputer All-in-One""",
    ("audio", "color", "condition"): """
Headphones|Наушники|Kopfhörer|Auriculares|Słuchawki
Speaker|Колонка|Lautsprecher|Altavoz|Głośnik
Microphone|Микрофон|Mikrofon|Micrófono|Mikrofon
Soundbar|Саундбар|Soundbar|Barra de sonido|Soundbar
Turntable|Проигрыватель винила|Plattenspieler|Tocadiscos|Gramofon""",
    ("appliances", "power", "condition"): """
Blender|Блендер|Standmixer|Batidora|Blender
Vacuum cleaner|Пылесос|Staubsauger|Aspiradora|Odkurzacz
Food processor|Кухонный комбайн|Küchenmaschine|Robot de cocina|Robot kuchenny
Toaster|Тостер|Toaster|Tostadora|Toster
Electric grill|Электрогриль|Elektrogrill|Parrilla eléctrica|Grill elektryczny""",
    ("coffee", "weight", "caffeine"): """
Coffee beans|Кофе в зёрнах|Kaffeebohnen|Café en grano|Kawa ziarnista
Ground coffee|Молотый кофе|Gemahlener Kaffee|Café molido|Kawa mielona
Espresso blend|Смесь эспрессо|Espressomischung|Mezcla de espresso|Mieszanka espresso
Instant coffee|Растворимый кофе|Löslicher Kaffee|Café soluble|Kawa rozpuszczalna
Coffee pods|Кофе в чалдах|Kaffeepads|Monodosis de café|Saszetki z kawą""",
    ("drinks", "volume", "count"): """
Mineral water|Минеральная вода|Mineralwasser|Agua mineral|Woda mineralna
Apple juice|Яблочный сок|Apfelsaft|Zumo de manzana|Sok jabłkowy
Lemonade|Лимонад|Limonade|Limonada|Lemoniada
Iced tea|Холодный чай|Eistee|Té helado|Herbata mrożona
Oat drink|Овсяный напиток|Haferdrink|Bebida de avena|Napój owsiany""",
    ("footwear", "eu_size", "color"): """
Sneakers|Кроссовки|Sneaker|Zapatillas|Buty sportowe
Boots|Ботинки|Stiefel|Botas|Botki
Sandals|Сандалии|Sandalen|Sandalias|Sandały
Loafers|Лоферы|Loafer|Mocasines|Mokasyny
Slippers|Тапочки|Hausschuhe|Pantuflas|Kapcie""",
    ("apparel", "material", "color"): """
Jacket|Куртка|Jacke|Chaqueta|Kurtka
Vest|Жилет|Weste|Chaleco|Kamizelka
Trousers|Брюки|Hose|Pantalones|Spodnie
Skirt|Юбка|Rock|Falda|Spódnica
Gloves|Перчатки|Handschuhe|Guantes|Rękawiczki""",
    ("tyres", "tyre", "condition"): """
Winter tyre|Зимняя шина|Winterreifen|Neumático de invierno|Opona zimowa
Summer tyre|Летняя шина|Sommerreifen|Neumático de verano|Opona letnia
All-season tyre|Всесезонная шина|Ganzjahresreifen|Neumático todo tiempo|Opona całoroczna
SUV tyre|Шина для внедорожника|SUV-Reifen|Neumático SUV|Opona do SUV
Van tyre|Шина для фургона|Transporterreifen|Neumático de furgoneta|Opona dostawcza""",
}

VALUES = {
    "storage": (32, 64, 128, 256, 512),
    "diagonal": (24, 27, 32, 34, 42),
    "refresh": (60, 75, 120, 144, 165),
    "ram": (8, 16, 24, 32, 64),
    "ssd": (256, 512, 1000, 2000, 4000),
    "power": (600, 800, 1000, 1200, 1500),
    "weight": (100, 200, 250, 500, 1000),
    "volume": (250, 330, 500, 750, 1000),
    "count": (2, 4, 6, 8, 12),
    "eu_size": (37, 39, 40, 42, 44),
    "tyre": ("205/55 R16", "195/65 R15", "225/45 R17", "215/60 R16", "235/55 R18"),
    "color": (
        "black|чёрный|schwarz|negro|czarny",
        "white|белый|weiß|blanco|biały",
        "red|красный|rot|rojo|czerwony",
        "blue|синий|blau|azul|niebieski",
        "green|зелёный|grün|verde|zielony",
    ),
    "material": (
        "cotton|хлопок|Baumwolle|algodón|bawełna",
        "polyester|полиэстер|Polyester|poliéster|poliester",
        "genuine leather|натуральная кожа|Echtleder|cuero auténtico|skóra naturalna",
        "synthetic leather|искусственная кожа|Kunstleder|cuero sintético|skóra syntetyczna",
    ),
    "caffeine": (
        "with caffeine|с кофеином|mit Koffein|con cafeína|z kofeiną",
        "decaf|без кофеина|koffeinfrei|sin cafeína|bez kofeiny",
    ),
    "condition": (
        "new|новый|neu|nuevo|nowy",
        "used|б/у|gebraucht|usado|używany",
        "like new|как новый|wie neu|como nuevo|jak nowy",
    ),
}


def local(words, lang):
    return words.split("|")[LANGS.index(lang)]


def render(field, value, lang, style):
    space = (" ", "", " ")[style]
    if field == "tyre":
        return value.replace(" ", space)
    if isinstance(value, str):
        term = local(value, lang)
        return term.upper() if style == 1 else term
    if field == "diagonal":
        unit = local("inches|дюймов|Zoll|pulgadas|cali", lang)
        return (f'{value}"', f"{value}″", f"{value} {unit}")[style]
    if field == "eu_size":
        return f"EU{space}{value}"
    if field == "count":
        return f"{value} {local('pcs|шт|Stück|uds|szt', lang)}"
    unit = {
        "storage": "GB",
        "ram": "GB",
        "ssd": "GB",
        "refresh": "Hz",
        "power": "W",
        "weight": "g",
        "volume": "ml",
    }[field]
    if style == 2 and (unit in ("W", "g", "ml") or field == "ssd" and value >= 1000):
        value = f"{value / 1000:g}"
        if lang != "en":
            value = value.replace(".", ",")
        unit = {"W": "kW", "g": "kg", "ml": "L", "GB": "TB"}[unit]
    if lang == "ru" and style != 1:
        unit = {
            "GB": "ГБ",
            "TB": "ТБ",
            "Hz": "Гц",
            "W": "Вт",
            "kW": "кВт",
            "g": "г",
            "kg": "кг",
            "ml": "мл",
            "L": "л",
        }[unit]
    amount = f"{value}{space}{unit}"
    if field in ("ram", "ssd"):
        return f"{field.upper()} {amount}" if style else f"{amount} {field.upper()}"
    return amount


def phrase(names, facts, lang, variant):
    name = local(names, lang)
    style = variant % 3
    if "volume" in facts and "count" in facts:
        volume = render("volume", facts["volume"], lang, style)
        count = facts["count"]
        parts = [(f"{count} × {volume}", f"{count}x{volume}", f"{volume} x {count}")[style]]
    else:
        parts = [render(k, v, lang, style) for k, v in facts.items()]
    if variant % 2:
        parts.reverse()
    if variant % 4 == 2:
        parts.append(name)
    else:
        parts.insert(0, name)
    return (" ", ", ", " ", " | ")[variant % 4].join(parts)


def label(request, offer):
    for key, value in request.items():
        if key in offer and offer[key] != value:
            return "conflict", key
    for key in request:
        if key not in offer:
            return "unknown", key
    return "match", ""


def rows():
    for ci, ((category, a, b), families) in enumerate(CATALOG.items()):
        for fi, names in enumerate(families.strip().splitlines()):
            family = local(names, "en")
            split = "holdout" if fi == 4 else "dev"
            for li, lang in enumerate(LANGS):
                for qi, keys in enumerate(((a,), (b,), (a, b), (b, a))):
                    seed = ci + fi + li + qi
                    full = {
                        k: VALUES[k][(seed + i * 2) % len(VALUES[k])] for i, k in enumerate((a, b))
                    }
                    request = {k: full[k] for k in keys}
                    query = phrase(names, request, lang, seed)
                    # Preserve all requested values, change exactly one or omit one.
                    seen = {query}
                    for slot in range(5):
                        j = (slot * 2 + seed + fi) % 5
                        offer = dict(full)
                        key = keys[j % len(keys)]
                        if j in (2, 3):
                            values = VALUES[key]
                            step = 2 if j == 3 and len(keys) == 1 and len(values) > 2 else 1
                            offer[key] = values[(values.index(full[key]) + step) % len(values)]
                        elif j == 4:
                            del offer[key]
                        elif j == 0:
                            offer = dict(request)
                        if keys == ("volume",) and j != 4:
                            offer.pop("count", None)
                        title_lang = LANGS[(li + 1 + ci % 4) % 5] if (seed + j) % 5 == 0 else lang
                        for offset in range(12):
                            variant = seed * 7 + slot * 5 + offset
                            title = phrase(names, offer, title_lang, variant)
                            if title not in seen:
                                seen.add(title)
                                break
                        else:
                            raise ValueError(query)
                        expected, changed = label(request, offer)
                        yield (
                            f"{lang}-{ci}{fi}{qi}{slot}",
                            split,
                            lang,
                            title_lang,
                            category,
                            family,
                            "+".join(sorted(keys)),
                            changed,
                            query,
                            title,
                            expected,
                        )


if __name__ == "__main__":
    with (ROOT / "pairs.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows())
