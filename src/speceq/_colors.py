"""Shared color vocabulary for extraction, normalization and comparison."""

import re

# Specific phrases precede broad labels. Each alias starts with a literal
# stem so the cheap candidate filter can be derived from the same vocabulary.
_DE = r"(?:e[nrsm]?)?"
_RU = r"(?:ый|ой|ая|ое|ые|ого|ому|ом|ую|ыми?|ых)"
_PL = r"(?:y|a|e|ym|ego|ej|ą|ych|ymi)"

# Group shades by the broader query they satisfy. A bare family name
# never proves a requested shade.
_SHADES: dict[str, dict[str, tuple[str, ...]]] = {
    "blue": {
        "sky blue": ("sky[- ]blue", "himmelblau" + _DE, "azul celeste", "небесно[- ]син[а-яё]*"),
        "dark blue": ("dark[- ]blue", "azul oscuro", "ciemnoniebiesk[iaąe]+"),
        "navy": (
            "navy(?: blue)?",
            "т[её]мно[- ]син[а-яё]*",
            "dunkelblau" + _DE,
            "azul marino",
            "granatow" + _PL,
        ),
    },
    "red": {
        "burgundy": ("burgundy", "бордов" + _RU, "weinrot" + _DE, "granate", "bordow" + _PL),
        "scarlet": ("scarlet", "ал" + _RU, "scharlachrot" + _DE, "escarlata", "szkarłatn" + _PL),
        "crimson": ("crimson", "багров" + _RU, "karminrot" + _DE, "carmesí", "karmazynow" + _PL),
    },
    "gray": {
        "light gray": (
            "light[- ]gr[ae]y",
            "светло[- ]сер" + _RU,
            "hellgrau" + _DE,
            "gris clar[oa]",
            "jasnoszar" + _PL,
        ),
        "dark gray": (
            "dark[- ]gr[ae]y",
            "charcoal[- ]gr[ae]y",
            "т[её]мно[- ]сер" + _RU,
            "dunkelgrau" + _DE,
            "anthrazitgrau" + _DE,
            "gris oscur[oa]",
            "ciemnoszar" + _PL,
        ),
    },
    "brown": {
        "light brown": (
            "light[- ]brown",
            "светло[- ]коричнев" + _RU,
            "hellbraun" + _DE,
            "marrón claro",
            "jasnobrązow" + _PL,
        ),
        "dark brown": (
            "dark[- ]brown",
            "т[её]мно[- ]коричнев" + _RU,
            "dunkelbraun" + _DE,
            "marrón oscuro",
            "ciemnobrązow" + _PL,
        ),
    },
    "green": {
        "olive green": (
            "olive[- ]green",
            "оливков" + _RU,
            "olivgrün" + _DE,
            "verde oliva",
            "oliwkow" + _PL,
        ),
        "mint green": (
            "mint[- ]green",
            "мятн" + _RU,
            "mintgrün" + _DE,
            "verde menta",
            "miętow" + _PL,
        ),
    },
    "purple": {
        "lilac": ("lilac", "сиренев" + _RU, "fliederfarben" + _DE, "lila", "liliow" + _PL),
    },
}

_BASE: dict[str, tuple[str, ...]] = {
    "black": (
        "black",
        "noire?s?",
        "чорн(?:ий|а|е|і)",
        "ч[её]рн" + _RU,
        "schwarz" + _DE,
        "graphitschwarz" + _DE,
        "tiefschwarz" + _DE,
        "mattschwarz" + _DE,
        "negr[oa]s?",
        "czarn" + _PL,
        "czerni",
    ),
    "white": ("white", "бел" + _RU, "wei(?:ß|ss)" + _DE, "blanc[oa]s?", "biał" + _PL),
    "red": ("red", "красн" + _RU, "rot" + _DE, "roj[oa]s?", "czerwon" + _PL),
    "blue": (
        "blue",
        "син(?:ий|яя|ее|ие|его|ей|ем|юю|им|ими|их)",
        "blau" + _DE,
        "azul(?:es)?",
        "niebiesk(?:i|a|ie|ą|im|ich|imi)",
    ),
    "green": ("green", "зел[её]н" + _RU, "grün" + _DE, "verdes?", "zielon" + _PL, "zieleni"),
    "brown": (
        "brown",
        "коричнев" + _RU,
        "цвета шоколада",
        "braune[nrsm]?",  # Bare Braun is also a brand.
        "marrón",
        "marrones",
        "brązow" + _PL,
    ),
    "gray": ("gr[ae]y", "сер" + _RU, "графит", "grau" + _DE, "gris(?:es)?", "szar" + _PL),
    "beige": ("beige[nrsm]?", "бежев" + _RU, "beżow" + _PL),
    "yellow": (
        "yellow",
        "ж[её]лт" + _RU,
        "gelb" + _DE,
        "senfgelb" + _DE,
        "amarill[oa]s?",
        "żółt" + _PL,
        "cytrynow" + _PL,
    ),
    "orange": ("оранжев" + _RU, "orange[nrsm]?", "naranjas?", "pomarańczow" + _PL),
    "pink": ("pink" + _DE, "розов" + _RU, "rosa", "różow" + _PL),
    "purple": (
        "purple",
        "violet",
        "фиолетов" + _RU,
        "violett" + _DE,
        "morad[oa]s?",
        "violeta",
        "fioletow" + _PL,
    ),
    "silver": (
        "silver",
        "серебрист" + _RU,
        "silber(?:n" + _DE + ")?",
        "platead[oa]s?",
        "srebrn" + _PL,
    ),
    "gold": ("gold(?:en)?", "золот" + _RU, "golden" + _DE, "dorad[oa]s?", "złot" + _PL),
    "turquoise": ("turquoise", "бирюзов" + _RU, "türkis" + _DE, "turquesa", "turkusow" + _PL),
}

FAMILIES = {shade: family for family, shades in _SHADES.items() for shade in shades}
_ALIASES = {name: forms for shades in _SHADES.values() for name, forms in shades.items()} | _BASE
TERMS = {name: "|".join(forms) for name, forms in _ALIASES.items()}


def _stems() -> set[str]:
    stems = set()
    for forms in _ALIASES.values():
        for form in forms:
            for vowel in ("е", "ё"):
                stem = re.split(r"\W", form.replace("[её]", vowel), maxsplit=1)[0]
                stems.add(stem[:4])
    return stems


HINT = "|".join(sorted(_stems()))
