"""Closed vocabularies for explicit product attributes."""

import re
from collections.abc import Iterator

from ._native import prefilter
from ._spec import Spec, Status

_TERMS = {
    "condition": {
        "open_box": r"open[- ]box|вскрытая упаковка|открытая упаковка|вскрыт(?:ый|ая|ое|ые)",
        "like_new": r"like[- ]new|как нов(?:ый|ая|ое|ые)|wie\s+neu|como\s+nuev[oa]s?|jak\s+now[aye]",
        "refurbished": r"refurbished|renewed|восстановленн\w*|generalüberholt|reacondicionad[oa]|odnowion[ayеe]",
        "used": r"used|pre-owned|б/у|бу|подержанн\w*|gebraucht|usad[oa]|używan[aye]",
        "new": r"new|brand new|нов(?:ый|ая|ое|ые)|neu|nuev[oa]s?|now[aye]",
    },
    "grade": {"A": r"grade[- ]a", "B": r"grade[- ]b", "C": r"grade[- ]c"},
    "color": {
        "black": r"black|ч[её]рн\w*|schwarz|negr[oa]|czarn[aye]",
        "white": r"white|бел(?:ый|ая|ое|ые)|weiß|weiss|blanc[oa]|biał[aye]",
        "red": r"red|красн\w*|rot|roj[oa]|czerwon[aye]",
        "navy": r"navy(?: blue)?|т[её]мно[- ]син\w*|dunkelblau|azul marino|granatow[aye]",
        "blue": r"blue|син(?:ий|яя|ее|ие)|blau|azul|niebiesk(?:i|a|ie)",
        "green": r"green|зел[её]н\w*|grün|verde|zielon[aye]",
        "gray": r"gr[ae]y|сер(?:ый|ая|ое|ые)|grau|gris|szar[aye]",
    },
    "material": {
        "synthetic leather": r"(?:faux|artificial|synthetic|vegan) leather|pu leather|эко[- ]?кожа|искусственная кожа|kunstleder|cuero sint[eé]tico|skóra (?:ekologiczna|syntetyczna)",
        "genuine leather": r"(?:genuine|real) leather|натуральная кожа|echtleder|cuero (?:natural|aut[eé]ntico)|skóra naturalna",
        "cotton": r"cotton|хлопок|baumwolle|algodón|bawełna",
        "polyester": r"polyester|полиэстер|poliéster|poliester",
    },
    "caffeine": {
        "absent": r"decaf(?:feinated)?|caffeine[- ]free|without caffeine|без кофеина|koffeinfrei|sin cafeína|безкофеиновый|bez kofeiny",
        "present": r"caffeinated|with caffeine|с кофеином|mit koffein|con cafeína|z kofeiną",
    },
    "sugar": {
        "absent": r"sugar[- ]free|without sugar|без сахара|zuckerfrei|sin azúcar|bez cukru",
        "present": r"with sugar|с сахаром|mit zucker|con azúcar|z cukrem",
    },
    "accessory": {
        "case": r"чехол|бампер|case|cover|hülle|funda|etui",
        "screen protector": r"защитное стекло|screen protector|schutzglas|protector de pantalla|szkło ochronne",
    },
}
_PATTERNS = {
    attr: re.compile(
        r"\b(?:" + "|".join(f"(?P<t{i}>{rx})" for i, rx in enumerate(terms.values())) + r")\b", re.I
    )
    for attr, terms in _TERMS.items()
}
_DEVICE = re.compile(
    r"\b(iphone|айфон|pixel|(?:samsung\s+)?galaxy\s+s|samsung\s+s)\s*(\d{1,2})(?!\d)(?:\s*(pro\s*max|pro|plus|ultra|mini|max))?\b",
    re.I,
)
_SIZE = re.compile(r"\b(EU|US|UK)\s*(\d{1,2}(?:[.,]5)?)\b", re.I)


_ANY_ATTRIBUTE = re.compile(
    r"\b(?:eu|us|uk|" + "|".join(rx for terms in _TERMS.values() for rx in terms.values()) + ")",
    re.I,
)


_GROUPS = (*_PATTERNS.items(), ("shoe_size", _SIZE))
_candidates = prefilter(["|".join(terms.values()) for terms in _TERMS.values()] + [_SIZE.pattern])


def attributes(text: str, candidates: list[int] | None = None) -> Iterator[Spec]:
    if _candidates is None:
        if not _ANY_ATTRIBUTE.search(text):
            return
        groups = _GROUPS
    else:
        indices = _candidates(text) if candidates is None else candidates
        groups = tuple(_GROUPS[i] for i in indices)
    for attr, pattern in groups:
        if attr == "shoe_size":
            for m in pattern.finditer(text):
                yield Spec("shoe_size", m[2].replace(",", "."), m[1].upper(), m[0])
            continue
        for m in pattern.finditer(text):
            value = tuple(_TERMS[attr])[int(str(m.lastgroup)[1:])]
            if value == "new" and re.match(r"\s+balance\b", text[m.end() :], re.I):
                continue
            if attr in {"condition", "grade", "material", "color"}:
                negated = re.search(
                    r"\b(?:not|не|nicht|no|nie)\s+$", text[max(0, m.start() - 16) : m.start()], re.I
                )
                if negated:
                    yield Spec(attr, value, "", negated[0] + m[0], "ne")
                    continue
            if attr == "accessory" and not _DEVICE.search(text):
                continue
            yield Spec(attr, value, "", m[0])
        if attr == "accessory" and pattern.search(text):
            yield from device_specs(text)


def device_specs(text: str) -> Iterator[Spec]:
    for m in _DEVICE.finditer(text):
        name = m[1].lower().replace("айфон", "iphone")
        if name.endswith("s"):
            name = "galaxy s"
        model = name + m[2] + (m[3] or "").lower().replace(" ", "")
        yield Spec("device", model, "", m[0])


# Adult Nike footwear charts. See ROADMAP.md for sources and coverage.
_US_TO_EU = {
    "men": dict(
        zip(
            "7 7.5 8 8.5 9 9.5 10 10.5 11 11.5 12".split(),
            "40 40.5 41 42 42.5 43 44 44.5 45 45.5 46".split(),
            strict=True,
        )
    ),
    "women": dict(
        zip(
            "6 6.5 7 7.5 8 8.5 9 9.5 10 10.5 11".split(),
            "36.5 37.5 38 38.5 39 40 40.5 41 42 42.5 43".split(),
            strict=True,
        )
    ),
}


def size_status(query: str, title: str, expected: list[Spec], actual: list[Spec]) -> Status:
    if len(expected) != 1 or len(actual) != 1:
        return "unknown"
    a, b = expected[0], actual[0]
    if a.unit == b.unit:
        return "match" if a.value == b.value else "conflict"
    if {a.unit, b.unit} != {"EU", "US"}:
        return "unknown"
    text = query + " " + title
    genders = {
        k
        for k, rx in [
            ("men", r"\b(?:men|mens|male|мужск\w*)\b"),
            ("women", r"\b(?:women|womens|female|женск\w*)\b"),
        ]
        if re.search(rx, text, re.I)
    }
    if len(genders) != 1 or not re.search(r"\b(?:shoes?|sneakers?|кроссовки|обувь)\b", text, re.I):
        return "unknown"
    if not all(re.search(r"\bnike\b", s, re.I) for s in (query, title)):
        return "unknown"
    us, eu = (a, b) if a.unit == "US" else (b, a)
    converted = _US_TO_EU[genders.pop()].get(us.value)
    if not converted:
        return "unknown"
    return "match" if eu.value == converted else "conflict"
