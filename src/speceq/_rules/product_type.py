"""Explicit incompatible product types. Unknown types supply no evidence."""

import re
from functools import lru_cache

from .._native import PatternFilter, prefilter
from .parsing import _PARSE_CACHE_MAX_TEXT_LENGTH, _QUERY_PARSE_CACHE_SIZE

# Accessory phrases include the host name, which must not count as a second item.
_ACCESSORIES = {
    "monitor": (
        r"monitor|монитор",
        r"monitor[- ]?(?:stand|mount|arm|halterung)|(?:stand|mount|arm) for (?:[\w.,″\"-]+ ){0,5}monitor|(?:подставка|кронштейн) для монитора|halterung für monitor|soporte para monitor|uchwyt do monitora",
    ),
    "microsd": (
        r"micro[- ]?sd(?:xc|hc)?",
        r"(?:adapter (?:for|do|für)|адаптер для|adaptador para) micro[- ]?sd(?:hc|xc)?|micro[- ]?sd(?:xc|hc)?[- ]?adapter",
    ),
    "kettle": (
        r"kettle|wasserkocher|чайник|hervidor|czajnik",
        r"kettle base|base for (?:electric )?kettle|sockel für wasserkocher|подставка для чайника|base para hervidor|podstawa do czajnika",
    ),
    "backpack": (
        r"backpack|рюкзак|rucksack|mochila|plecak",
        r"(?:rain )?cover for backpack|backpack (?:rain )?cover|чехол для рюкзака|regenhülle für rucksack|funda para mochila|pokrowiec na plecak",
    ),
    "bulb": (
        r"bulbs?|лампочка|glühbirne|bombilla|żarówka",
        r"lamp holder|bulb (?:socket|holder)|патрон для лампы|lampenfassung|portalámparas|oprawka do żarówki",
    ),
}

# If both sides occur, the product may be a bundle or support both formats.
_ALTERNATIVES = {
    "power": (
        r"charger|зарядное устройство|зарядка|ladegerät|cargador|ładowarka",
        r"cables?|кабель|kabel",
    ),
    "computer": (
        r"laptop|notebook|ноутбук|ordenador portátil|portátil .{0,32}\bram",
        r"desktop (?:pc|computer)|системный блок|настольный компьютер|standrechner|desktop-pc|(?:pc|ordenador) de sobremesa|komputer stacjonarny",
    ),
    "oil": (
        r"engine oil|motor oil|моторное масло|motoröl|aceite de motor|olej silnikowy",
        r"empty oil (?:can|bottle)|пустая канистра (?:от|для) масла|leerer ölkanister|envase vacío de aceite|pusty kanister po oleju",
    ),
    "boots": (
        r"boots|ботинки|сапоги|stiefel|botas|buty",
        r"insoles?|стельки|einlegesohlen|plantillas|wkładki",
    ),
    "bedding": (
        r"duvet cover|пододеяльник|bettbezug|funda nórdica|poszwa",
        r"comforter|одеяло|bettdecke|edredón|kołdra",
    ),
    "drive": (r"ssd", r"hdd"),
    "dairy": (
        r"milk|молоко|milch|leche|mleko",
        r"yogh?urt|йогурт|joghurt|yogur|jogurt",
    ),
    "lactose": (
        r"lactose[- ]free|без лактозы|laktosefrei\w*|sin lactosa|bez laktozy",
        r"with lactose|с лактозой|mit laktose|con lactosa|z laktozą",
    ),
    "helmet": (
        r"(?:bike|bicycle|cycling) helmet|велошлем|fahrradhelm|casco de bicicleta|kask rowerowy",
        r"motorcycle helmet|мотошлем|motorradhelm|casco de moto|kask motocyklowy",
    ),
    "tea": (
        r"loose[- ]leaf tea|листовой чай|loser tee|té en hojas|herbata liściasta",
        r"tea bags?|чай в пакетиках|teebeutel|té en bolsitas|herbata w torebkach",
    ),
    "paint": (
        r"paint|краска|wandfarbe|pintura|farba",
        r"primer|грунтовка|grundierung|imprimación|grunt",
    ),
    "paper": (
        r"printer paper|бумага|druckerpapier|papel de impresora|papier do drukarki",
        r"binder|папка|aktenordner|carpeta|segregator",
    ),
    "bag": (
        r"backpack|рюкзак|rucksack|mochila|plecak",
        r"duffel bag|спортивная сумка|sporttasche|bolsa de deporte|torba sportowa",
    ),
}

BUNDLE = re.compile(
    r"\+|\b(?:with(?! lactose)|includes?|included|including|bundle|kit|с(?! лактозой)|со|комплект|mit(?! laktose)|inkl|con(?! lactosa)|z(?! laktozą)|zestaw)\b",
    re.I,
)

PATTERNS: list[re.Pattern[str]] = []
_PAIRS = []
for name, (main, other) in {**_ACCESSORIES, **_ALTERNATIVES}.items():
    index = len(PATTERNS)
    _PAIRS.append((index, index + 1, name in _ACCESSORIES))
    PATTERNS.extend(re.compile(rf"\b(?:{source})\b", re.I) for source in (main, other))

# Required marker for a conflict and an optional veto marker.
Test = tuple[int, int | None]


@lru_cache(maxsize=1)
def _index() -> PatternFilter | None:
    return prefilter(rx.pattern for rx in PATTERNS)


def incompatible(query: str) -> tuple[Test, ...]:
    if len(query) > _PARSE_CACHE_MAX_TEXT_LENGTH:
        return _tests(query)
    return _cached(query)


def _tests(query: str) -> tuple[Test, ...]:
    index = _index()
    pairs = _PAIRS if index is None else [_PAIRS[i] for i in sorted({i // 2 for i in index(query)})]
    if not pairs or BUNDLE.search(query):
        return ()
    tests: list[Test] = []
    for main, other, accessory in pairs:
        if PATTERNS[other].search(query):
            if accessory or not PATTERNS[main].search(query):
                tests.append((main, other))
        elif PATTERNS[main].search(query):
            tests.append((other, None if accessory else main))
    return tuple(tests)


_cached = lru_cache(maxsize=_QUERY_PARSE_CACHE_SIZE)(_tests)


def type_conflict(query: str, title: str) -> bool:
    for hit, veto in incompatible(query):
        if PATTERNS[hit].search(title) and not (veto is not None and PATTERNS[veto].search(title)):
            return not BUNDLE.search(title)
    return False
