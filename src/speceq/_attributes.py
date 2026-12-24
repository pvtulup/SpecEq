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
    "tire_season": {
        "winter": r"winter(?:reifen)?|зимн\w*|зима|invierno|zimow\w*",
        "summer": r"summer|sommer(?:reifen)?|летн\w*|лето|verano|letni\w*",
        "all-season": r"all[- ]season|всесезонн\w*|ganzjahresreifen|todo tiempo|wielosezonow\w*|całoroczn\w*",
    },
    "finish": {
        "semi-gloss": r"semi[- ]?gloss(?:y)?|полуглянцев\w*|semibrillante|półpołysk",
        "matte": r"matte?|матов\w*|mat|mate|matow\w*",
        "glossy": r"gloss(?:y)?|глянцев\w*|glänzend\w*|brillante|połysk\w*",
        "satin": r"satin(?: finish)?|сатинов\w*|seidenmatt|satinad[oa]|satynow\w*",
    },
    "coating": {
        "zinc": r"zinc[- ]plated|оцинкован\w*|verzinkt\w*|zincad[oa]|ocynkowan\w*",
        "chrome": r"chrome[- ]plated|хромирован\w*|verchromt\w*|cromad[oa]|chromowan\w*",
        "powder": r"powder[- ]coated|порошков\w* покрытие|pulverbeschichtet\w*|pintura en polvo|malowan\w* proszkowo",
    },
    "memory_form_factor": {
        "SO-DIMM": r"so[- ]?dimm",
        "DIMM": r"(?:u|r|lr)?dimm",
    },
    "memory_buffering": {
        "unbuffered": r"udimm|unbuffered",
        "registered": r"rdimm|registered dimm",
        "load-reduced": r"lrdimm|load[- ]reduced dimm",
    },
    "memory_ecc": {"non-ECC": r"non[- ]?ecc|без ecc", "ECC": r"ecc"},
    "motherboard_form_factor": {
        "microATX": r"(?:micro|m)[- ]?atx",
        "Mini-ITX": r"mini[- ]?itx",
        "E-ATX": r"(?:e|extended)[- ]?atx",
        "ATX": r"atx",
    },
    "drive_form_factor": {
        "M.2": r"m\.2",
        "U.2": r"u\.2",
        "U.3": r"u\.3",
        "mSATA": r"msata",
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
_SIZE = re.compile(r"\b(EU|US|UK)\s*(\d{1,2}(?:\s*[⅓⅔]|(?:[.,]\d{1,2}|\s+[12]/3)?\b))", re.I)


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
_TIRE_CONTEXT = re.compile(
    r"\b(?:tires?|tyres?|(?:авто)?шин[аы]|резина|reifen|neumáticos?|opon[ay]|(?:winter|sommer|ganzjahres)reifen)\b"
    r"|\b\d{3}\s*/\s*\d{2}\s*z?[rр]\d{2}\b",
    re.I,
)
_SURFACE = re.compile(
    r"\b(?:paint|finish|varnish|lacquer|краск\w*|лак|покрытие|farbe|lack|pintura|acabado|barniz|farba|lakier)\b",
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
# Context gates keep model numbers (M8, E14, 4000K) out of unrelated products.
_LENS = r"\b(?:lens(?:es)?|объектив\w*|objektiv\w*|objetivo\w*|obiektyw\w*)\b|\bf\s*(?:/\s*\d|\d{1,2}[.,]\d)"
_LIGHT = (
    r"\b(?:lamps?|bulbs?|light(?:ing)?|led|socket|ламп\w*|светильник\w*|цокол\w*|"
    r"leuchte\w*|lampe\w*|fassung|bombilla\w*|lámpara\w*|casquillo|żarówk\w*|lampa|gwint)\b"
)
_APPLIANCE = (
    r"\b(?:fridge|refrigerator|freezer|washer|washing machine|dishwasher|dryer|oven|"
    r"холодильник\w*|морозильник\w*|стиральн\w*|посудомоечн\w*|духовк\w*|"
    r"kühlschrank|waschmaschine|geschirrspüler|nevera|frigorífico|lavadora|lavavajillas|"
    r"lodówka|pralka|zmywarka|energy|энерг\w*|energie\w*|energética|energetyczna)\b"
)
_FASTENER = (
    r"\b(?:bolts?|screws?|nuts?|studs?|thread|болт\w*|винт\w*|гайк\w*|шпильк\w*|резьб\w*|"
    r"schraube\w*|mutter|gewinde|tornillo\w*|tuerca\w*|rosca|śrub\w*|nakrętk\w*|gwint)\b"
    r"|\b[mм]\d{1,2}\s*[xх×*]\s*\d"
)
_SEP = r"\s*[xх×*]\s*"
_RANGE_SEP = r"\s*[-–—]\s*"
_FSTOP = r"[0-9]{1,2}(?:[.,][0-9]{1,2})?"
# Each pattern captures the advertised value(s), preserving the full source.
_DOMAINS = {
    "memory_type": (r"ddr", r"\b((?:lp[- ]?)?ddr[- ]?(?:[345]x?|3l|5t|2))\b"),
    "graphics_memory_type": (r"gddr", r"\b(gddr[- ]?[3-7]x?)\b"),
    "memory_speed": (
        r"ddr|mt/s|мт/с",
        r"\b(?:(?:lp)?ddr[2-5][xl]?-([1-9]\d{3,4})(?:/([1-9]\d{3,4}))?|([1-9]\d{3,4})\s*(?:mt/s|мт/с))\b",
    ),
    "cpu_socket": (r"lga|am", r"\b(lga[- ]?\d{3,4}|am[45])\b"),
    "m2_size": (r"m\.2", r"\bm\.2[- ]+(22(?:30|42|60|80|110))(?:/(22(?:30|42|60|80|110)))?\b"),
    "waist": (r"\bw", r"\bw\s*(\d{2})\s*[-/]?\s*l\s*(\d{2})\b"),
    "aperture": (_LENS, rf"\bf\s*/?\s*({_FSTOP})(?:{_RANGE_SEP}({_FSTOP}))?\b"),
    "focal_length": (
        _LENS,
        r"\b(?:filter|фильтр\w*|filtro|filtr)\s*\d+\s*(?:mm|мм)\b|"
        rf"\b([1-9]\d{{0,3}})(?:{_RANGE_SEP}([1-9]\d{{0,3}}))?\s*(?:mm|мм)\b",
    ),
    "lamp_base": (_LIGHT, r"\b([eе]\s*(?:10|12|14|17|26|27|40)|gu10|gu5[.,]3|g4|g9|gx53|b22)\b"),
    "color_temperature": (_LIGHT, rf"\b([1-9]\d{{3,4}})(?:{_RANGE_SEP}([1-9]\d{{3,4}}))?\s*[kк]\b"),
    "energy_class": (
        _APPLIANCE,
        r"\b(?:class\b|класс|klasse|energieeffizienzklasse|clase|klasa)"
        r"(?:\s+(?:энергопотребления|энергоэффективности|energética|energetyczna))?\s*[:=-]?\s*([a-gавс]\b\+{0,3})|\b([aа]\+{1,3})",
    ),
    "thread": (
        _FASTENER,
        rf"\b[mм]\s*([1-9]\d{{0,2}})(?:{_SEP}"
        rf"(?:([0-9](?:[.,]\d{{1,3}})?){_SEP}(\d{{1,4}})|([0-9][.,]\d{{1,3}})|(\d{{1,4}})))?(?:\s*(?:mm|мм))?\b",
    ),
}
_DOMAIN_CONTEXT = {k: re.compile(v[0], re.I) for k, v in _DOMAINS.items()}
# Cheap literal hints for both native regex sets. Full patterns verify every hit.
_DOMAIN_HINTS = {
    "memory_type": "ddr",
    "graphics_memory_type": "gddr",
    "memory_speed": "ddr|mt/s|мт/с",
    "cpu_socket": r"lga|am[45]",
    "m2_size": r"m\.2",
    "waist": r"w\s*\d\d",
    "aperture": r"f\s*[/0-9]",
    "focal_length": "mm|мм",
    "lamp_base": r"[eе]\s*(?:1[0247]|2[67]|40)|gu[15]|g[49]|gx53|b22",
    "color_temperature": r"[0-9]{3}\s*[kк]",
    "energy_class": r"class|класс|klasse|clase|klasa|[aа]\+",
    "thread": r"(?:^|[^a-zа-я0-9])[mм]\s*[0-9]",
}
_DOMAIN_UNITS = {"focal_length": "mm", "color_temperature": "K"}
_SYMBOLS = str.maketrans("ЕАВС,", "EABC.")


def _domain_specs(attr: str, m: re.Match[str]) -> Iterator[Spec]:
    source = m[0]
    if attr == "focal_length" and not m[1]:
        return  # A labelled filter diameter is not a focal length.
    if attr in {"memory_type", "graphics_memory_type", "cpu_socket"}:
        yield Spec(attr, m[1].replace("-", "").replace(" ", "").upper(), "", source)
    elif attr in {"memory_speed", "m2_size"}:
        for value in m.groups():
            if value:
                yield Spec(attr, value, "MT/s" if attr == "memory_speed" else "", source)
    elif attr == "waist":
        yield Spec("waist", m[1], "in", source)
        yield Spec("inseam", m[2], "in", source)
    elif attr == "thread":
        yield Spec(attr, "M" + m[1], "", source)
        if pitch := m[2] or m[4]:
            yield Spec("thread_pitch", _decimal(pitch), "mm", source)
        if length := m[3] or m[5]:
            yield Spec("fastener_length", length, "mm", source)
    elif attr in {"energy_class", "lamp_base"}:
        value = "".join((m[1] or m[2]).split()).upper().translate(_SYMBOLS)
        yield Spec(attr, value, "", source)
    elif attr == "color_temperature" and m[2]:
        for endpoint in m.groups():
            yield Spec(attr, endpoint, "K", source)
    else:
        value = "-".join(_decimal(v) for v in m.groups() if v)
        yield Spec(attr, value, _DOMAIN_UNITS.get(attr, ""), source)


def _decimal(value: str) -> str:
    value = value.replace(",", ".")
    return value.rstrip("0").rstrip(".") if "." in value else value


_GROUPS = (
    *_PATTERNS.items(),
    *(
        (name, re.compile(rf"\b(?:{prefix})\s*{version}(?:\s*/\s*{version})?\b", re.I))
        for name, (prefix, version) in _VERSIONS.items()
    ),
    ("shoe_size", _SIZE),
    *((name, re.compile(pattern, re.I)) for name, (_, pattern) in _DOMAINS.items()),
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
_ANY_DOMAIN = re.compile("|".join(_DOMAIN_HINTS.values()))
_candidates = prefilter([*_GUARDS, *(_DOMAIN_HINTS[key] for key in _DOMAINS)])


def attributes(text: str, candidates: list[int] | None = None) -> Iterator[Spec]:
    if _candidates is None:
        common = _ANY_ATTRIBUTE.search(text.strip())
        domain = _ANY_DOMAIN.search(text.lower())
        if not common and not domain:
            return
        groups = _GROUPS[0 if common else len(_GUARDS) : None if domain else len(_GUARDS)]
    else:
        indices = _candidates(text) if candidates is None else candidates
        groups = tuple(_GROUPS[i] for i in indices)
    for attr, pattern in groups:
        if attr == "clothing_size" and not _APPAREL.search(text):
            continue
        if attr in _DOMAINS:
            for m in pattern.finditer(text):
                if not _DOMAIN_CONTEXT[attr].search(text):
                    break
                yield from _domain_specs(attr, m)
            continue
        if attr == "shoe_size":
            for m in pattern.finditer(text):
                value = (
                    "".join(m[2].split()).replace(",", ".").replace("1/3", "⅓").replace("2/3", "⅔")
                )
                yield Spec("shoe_size", value, m[1].upper(), m[0])
            continue
        for m in pattern.finditer(text):
            if attr in _VERSIONS:
                if not _VERSION_SUFFIX.match(text[m.end() :]):
                    for part in m.groups():
                        if part:
                            yield Spec(attr, part.upper(), "", m[0])
                continue
            value = tuple(_TERMS[attr])[int(str(m.lastgroup)[1:])]
            if attr == "tire_season" and not _TIRE_CONTEXT.search(text):
                continue
            if (
                attr == "finish"
                and m[0].lower() in {"mat", "mate", "brillante", "satin"}
                and not _SURFACE.search(text)
            ):
                continue
            if attr == "clothing_size" and _SIZE_PREFIX.search(text[: m.start()]):
                continue
            if value in {"VA", "TN"} and not _SCREEN.search(text):
                continue
            if value == "new" and re.match(r"\s+balance\b", text[m.end() :], re.I):
                continue
            if attr in {"condition", "grade", "material", "color", "finish", "coating"}:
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


# Each row represents one manufacturer size. Keep mixed fractions exact.
# The same rows and context expressions are passed to Rust once at startup.
_SHOE_CONTEXT = {
    "nike": r"\bnike\b",
    "adidas": r"\badidas\b",
    "men": r"\b(?:men|mens|male|мужск\w*|herren|hombre|męsk\w*)\b",
    "women": r"\b(?:women|womens|female|женск\w*|damen|mujer|damsk\w*)\b",
    "kids": r"\b(?:kids?|junior|youth|children|детск\w*|kinder\w*|niñ[oa]s?|dzieci\w*)\b",
    "shoes": r"\b(?:shoes?|sneakers?|кроссовк\w*|обувь|кеды|schuhe|zapatillas|zapatos|buty)\b",
}


def _chart(us: str, uk: str, eu: str) -> dict[str, int]:
    chart = {}
    for i, row in enumerate(zip(us.split(), uk.split(), eu.split(), strict=True)):
        for region, value in zip(("US", "UK", "EU"), row, strict=True):
            if value != "-":
                chart[region + value] = i
    return chart


# Nike men's UK 6 spans two rows. Leave it out rather than guessing.
_SHOE_CHARTS = {
    "nike_men": _chart(
        "7 7.5 8 8.5 9 9.5 10 10.5 11 11.5 12",
        "- 6.5 7 7.5 8 8.5 9 9.5 10 10.5 11",
        "40 40.5 41 42 42.5 43 44 44.5 45 45.5 46",
    ),
    "nike_women": _chart(
        "6 6.5 7 7.5 8 8.5 9 9.5 10 10.5 11",
        "3.5 4 4.5 5 5.5 6 6.5 7 7.5 8 8.5",
        "36.5 37.5 38 38.5 39 40 40.5 41 42 42.5 43",
    ),
    "adidas_men": _chart(
        "7 7.5 8 8.5 9 9.5 10 10.5 11 11.5 12",
        "6.5 7 7.5 8 8.5 9 9.5 10 10.5 11 11.5",
        "40 40⅔ 41⅓ 42 42⅔ 43⅓ 44 44⅔ 45⅓ 46 46⅔",
    ),
    "adidas_women": _chart(
        "6 6.5 7 7.5 8 8.5 9 9.5 10 10.5 11",
        "4.5 5 5.5 6 6.5 7 7.5 8 8.5 9 9.5",
        "37⅓ 38 38⅔ 39⅓ 40 40⅔ 41⅓ 42 42⅔ 43⅓ 44",
    ),
}


def size_status(query: str, title: str, expected: list[Spec], actual: list[Spec]) -> Status:
    if len(expected) != 1 or len(actual) != 1:
        return "unknown"
    a, b = expected[0], actual[0]
    if a.unit == b.unit:
        return "match" if a.value == b.value else "conflict"

    def hits(text: str) -> set[str]:
        return {key for key, rx in _SHOE_CONTEXT.items() if re.search(rx, text, re.I)}

    left, right = hits(query), hits(title)
    both = left | right
    brands = both & {"nike", "adidas"}
    genders = both & {"men", "women"}
    if (
        len(brands) != 1
        or len(genders) != 1
        or not brands <= left & right
        or "shoes" not in both
        or "kids" in both
    ):
        return "unknown"
    chart = _SHOE_CHARTS[brands.pop() + "_" + genders.pop()]
    x, y = chart.get(a.unit + a.value), chart.get(b.unit + b.value)
    if x is None or y is None:
        return "unknown"
    return "match" if x == y else "conflict"
