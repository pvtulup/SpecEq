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
    "storage_interface": {
        "NVMe": r"nvme",
        "SATA": r"(?:sata[123]?|serial[- ]ata)",
        "SAS": r"sas",
    },
    "sata_version": {
        "1": r"sata(?:1|[- ](?:i|1\.0))",
        "2": r"sata(?:2|[- ](?:ii|2\.0))",
        "3": r"sata(?:3|[- ](?:iii|3\.0))",
    },
    "panel_type": {
        "IPS": r"ips",
        "VA": r"(?:mva|pva|va)",
        "TN": r"tn",
        "OLED": r"(?:qd[- ]?)?oled|woled",
        "AMOLED": r"amoled",
        "QLED": r"qled",
    },
    "clothing_size": {
        "XXS": r"xxs|2xs",
        "XS": r"xs|x[- ]?small",
        "S": r"s|small",
        "M": r"m|medium|median[oa]",
        "L": r"l|large",
        "XL": r"xl|x[- ]?large",
        "XXL": r"xxl|2xl",
        "XXXL": r"xxxl|3xl",
        "4XL": r"xxxxl|4xl",
        "5XL": r"xxxxxl|5xl",
    },
    "video_connector": {
        "HDMI": r"hdmi(?:[12]\.\d)?",
        "DisplayPort": r"(?:display[- ]?port|dp)(?:[12]\.\d)?",
        "DVI": r"dvi(?:-[aid])?",
        "VGA": r"vga",
    },
    "usb_connector": {
        "USB-C": r"(?:usb[- ]?)?type[- ]?c|usb[- ]?c",
        "USB-A": r"usb[- ]?(?:type[- ]?)?a",
        "USB-B": r"usb[- ]?(?:type[- ]?)?b",
        "Micro-USB": r"micro[- ]?usb",
        "Mini-USB": r"mini[- ]?usb",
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


# Version patterns capture the advertised value. A connector does not imply a version.
_VERSIONS = {
    "pcie_version": (r"pci[- ]?e\s*(?:gen\s*)?", r"([1-7])(?:\.0)?"),
    "usb_version": (r"usb(?:[- ](?:type[- ]?)?[abc])?", r"([123]\.[0-2]|4)(?:\.0)?"),
    "hdmi_version": (r"hdmi", r"([12]\.\d)"),
    "displayport_version": (r"display[- ]?port|dp", r"([12]\.\d)"),
    "wifi_generation": (r"wi[- ‑]?fi", r"(6e|[4-7])"),
    "bluetooth_version": (r"bluetooth|bt", r"([2-6]\.\d)"),
    "thunderbolt_version": (r"thunderbolt", r"([1-5])"),
}
_APPAREL = re.compile(
    r"\b(?:size|размер\w*|größe|groesse|talla|rozmiar|shirts?|tshirts?|tees?|hoodies?|jackets?|"
    r"trousers|jeans|pants|sweaters?|gloves?|helmets?|skirts?|dress|shorts|vest|"
    r"футболк\w*|шлем\w*|худи|куртк\w*|рубашк\w*|свитер\w*|брюк\w*|платье|перчатк\w*|"
    r"helm|hemd|jacke|hose|kleid|pullover|casco|camiseta|camisa|chaqueta|pantalones|vestido|"
    r"kask|koszulka|koszula|kurtka|bluza|spodnie|sukienka)\b|^\s*(?:[sml]|xx?s|x{1,5}l|[2-5]xl)\s*$",
    re.I,
)
_SCREEN = re.compile(
    r"\b(?:monitor\w*|монитор\w*|экран\w*|матриц\w*|диспле\w*|телевизор\w*|tv|panel|"
    r'display|screen|laptop|ноутбук\w*|notebook|bildschirm|pantalla|ekran|\d+\s*(?:hz|гц))\b|["″]|^\s*(?:va|tn)\s*$',
    re.I,
)
# These short tokens also occur in measurements, possessives and model names.
_USB_ALTERNATIVE = re.compile(r"^\s*/\s*([abc])\b", re.I)
_SIZE_PREFIX = re.compile(r"(?:\d\s*|['’])$")
_VERSION_SUFFIX = re.compile(r"^(?:\.\d|\s*(?:ghz|ггц|m|м|cm|см|ft)\b)", re.I)
_GROUPS = (
    *_PATTERNS.items(),
    *(
        (name, re.compile(rf"\b(?:{prefix})\s*{version}(?:\s*/\s*{version})?\b", re.I))
        for name, (prefix, version) in _VERSIONS.items()
    ),
    ("shoe_size", _SIZE),
)
_GUARDS = (
    [
        _APPAREL.pattern if key == "clothing_size" else "|".join(terms.values())
        for key, terms in _TERMS.items()
    ]
    + [prefix for prefix, _ in _VERSIONS.values()]
    + [_SIZE.pattern]
)
_ANY_ATTRIBUTE = re.compile(r"\b(?:" + "|".join(_GUARDS) + ")", re.I)
_candidates = prefilter(_GUARDS)


def attributes(text: str, candidates: list[int] | None = None) -> Iterator[Spec]:
    if _candidates is None:
        if not _ANY_ATTRIBUTE.search(text.strip()):
            return
        groups = _GROUPS
    else:
        indices = _candidates(text) if candidates is None else candidates
        groups = tuple(_GROUPS[i] for i in indices)
    for attr, pattern in groups:
        if attr == "clothing_size" and not _APPAREL.search(text):
            continue
        if attr == "shoe_size":
            for m in pattern.finditer(text):
                yield Spec("shoe_size", m[2].replace(",", "."), m[1].upper(), m[0])
            continue
        for m in pattern.finditer(text):
            if attr in _VERSIONS:
                if not _VERSION_SUFFIX.match(text[m.end() :]):
                    for part in m.groups():
                        if part:
                            yield Spec(attr, part.upper(), "", m[0])
                continue
            value = tuple(_TERMS[attr])[int(str(m.lastgroup)[1:])]
            if attr == "clothing_size" and _SIZE_PREFIX.search(text[: m.start()]):
                continue
            if value in {"VA", "TN"} and not _SCREEN.search(text):
                continue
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
            if attr == "usb_connector" and (other := _USB_ALTERNATIVE.match(text[m.end() :])):
                yield Spec(attr, "USB-" + other[1].upper(), "", m[0] + other[0])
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
