"""Closed vocabularies for explicit product attributes."""

import re
from collections.abc import Iterator
from typing import Literal

from . import _colors, _conditions
from ._constraints import _PREFIX
from ._native import prefilter
from ._quantities import _scale
from ._spec import Spec, Status

_EXTERNAL = r"extern(?:al|[eo][rns]?)|portable|внешн(?:ий|его)|переносн(?:ой|ого)|tragbare[rns]?|zewnętrzn[yegao]+|przenośn[yegao]+"
_INTERNAL = r"intern(?:al|[eo][rns]?)|внутренн(?:ий|его)|wewnętrzn[yegao]+"
_DRIVE = r"(?:ssd|hdd)"


def _drive_label(label: str) -> str:
    return rf"(?:{label}) {_DRIVE}|{_DRIVE} (?:{label})"


_TERMS = {
    "condition": _conditions.TERMS,
    "grade": {"A": r"grade[- ]a", "B": r"grade[- ]b", "C": r"grade[- ]c"},
    "color": _colors.TERMS,
    "material": {
        "synthetic leather": r"(?:faux|artificial|synthetic|vegan) leather|pu leather|эко[- ]?кожа|искусственная кожа|kunstleder|cuero sint[eé]tico|skóra (?:ekologiczna|syntetyczna)",
        "genuine leather": r"(?:genuine|real) leather|натуральная кожа|echtleder|cuero (?:natural|aut[eé]ntico)|skóra naturalna",
        "aluminium": r"alumin[i]?um|алюминий|алюминиев\w*|aluminio",
        "cast iron": r"cast[- ]iron|чугун(?:н\w*)?|gusseisen|hierro fundido|żeliwo",
        "stainless steel": r"stainless[- ]steel|нержавейка|нержавеющая сталь|edelstahl|acero inoxidable|stal nierdzewna",
        "wool": r"wool|шерсть|wolle|lana|wełna",
        "jute": r"jute|джут|yute|juta",
        "linen": r"linen|л[её]н|leinen|lino|len",
        "nylon": r"nylon|нейлон|nailon",
        "cotton": r"cotton|хлопок|baumwolle|algodón|bawełna",
        "polyester": r"polyester|полиэстер|poliéster|poliester",
    },
    "flour_grain": {
        "wheat": r"wheat|пшеничн(?:ая|ой)|weizen(?:mehl)?|trigo|pszenna",
        "rice": r"rice|рисов(?:ая|ой)|reis(?:mehl)?|arroz|ryżowa",
        "corn": r"corn|maize|кукурузн(?:ая|ой)|mais(?:mehl)?|ma[ií]z|kukurydziana",
        "rye": r"rye|ржан(?:ая|ой)|roggen(?:mehl)?|centeno|żytnia",
    },
    "pet_food_flavor": {
        "chicken": r"chicken|куриц(?:а|ей)|huhn|hähnchen|pollo|kurczak",
        "beef": r"beef|говядин(?:а|ой)|rind|ternera|vacuno|wołowina",
        "salmon": r"salmon|лосос(?:ь|ем)|lachs|salmón|łosoś",
        "lamb": r"lamb|ягн[её]н(?:ок|ком)|lamm|cordero|jagnięcina",
    },
    "psu_form_factor": {"SFX-L": r"sfx[- ]l", "SFX": r"sfx", "ATX": r"atx", "TFX": r"tfx"},
    "filament_material": {
        "PLA": r"pla",
        "ABS": r"abs",
        "PETG": r"pet[- ]?g",
        "TPU": r"tpu",
    },
    "network_management": {
        "unmanaged": r"unmanaged|неуправляемый|no gestionable|niezarządzalny",
        "managed": r"managed|управляемый|gestionable|zarządzalny",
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
    "card_format": {
        "microSD": r"micro[- ]?sd(?:hc|xc|uc)?",
        "SD": r"sd(?:hc|xc|uc)|sd[- ](?:card|karte)|(?:karta|карта|tarjeta) sd",
    },
    "drive_location": {
        "external": _drive_label(_EXTERNAL),
        "internal": _drive_label(_INTERNAL),
    },
    "carbonation": {
        "still": r"still water|water still|без газа|негазированн\w*|stilles (?:quell)?wasser|sin gas|niegazowan[ay]",
        "sparkling": r"sparkling water|carbonated water|газированн\w*|с газом|sprudelwasser|con gas|gazowan[ay]",
    },
    "coffee_form": {
        "beans": r"beans?|з[её]рна[х]?|зернов\w*|(?:kaffee)?bohnen|granos?|ziarnista|ziarna(?:ch)?",
        "ground": r"ground|молот\w*|gemahlen\w*|molido|mielona",
        "capsules": r"capsules?|капсул\w*|(?:kaffee)?kapseln|cápsulas?|kapsuł\w*",
    },
    "light_tone": {
        "warm": r"warm[- ]white|т[её]плый белый|warmweiß|blanco cálido|ciepła biel",
        "cool": r"(?:cool|cold)[- ]white|холодный белый|kaltweiß|blanco frío|zimna biel",
        "neutral": r"neutral[- ]white|нейтральный белый|neutralweiß|blanco neutro|neutralna biel",
    },
    "caffeine": {
        "absent": r"decaf(?:feinated)?|caffeine[- ]free|without caffeine|без кофеина|koffeinfrei|entkoffeiniert\w*|descafeinad[oa]s?|sin cafeína|бескофеинов\w*|безкофеиновый|bezkofeinow\w*|bez kofeiny",
        "present": r"regular|caffeinated|with caffeine|с кофеином|mit koffein|con cafeína|z kofeiną",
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

# Only bind a nearby noun to a secondary item with an explicit link.
# "new battery for camera" still describes the battery itself.
_PREPOSITION = r"(?:with|mit|con|с|со|z|ze|for|для|para|für|dla|в|во|in|en|w|we)"
_AND = r"(?:and|und|и|y|i)"
# The same link can govern two parts, with the adjective on either side.
_PART_LINK = (
    rf"\b(?:{_PREPOSITION}\s+|"
    # A comma alone may just separate a brand from the product ("Acme, new phone").
    r"(?:лампа|lamp|lampe|tischlampe|leuchte|lámpara|lampka|camera|камера|phone|телефон|ноутбук|laptop|notebook|tablet|планшет|смартфон|watch|часы|рюкзак|backpack)\s*[,;]\s*)"
    rf"(?:[^,;]+ {_AND}\s+)?(?:(?:a|an|the|un|una|einem|einer)\s+)?"
)
_PART = (
    r"(?:(?:keys|keycaps|cups?|ear (?:tips?|pads?|cups?)|earpads?|headband|brush(?:es)?|filters?|shades?|legs?|rims?|soles?|dial|buttons?|wheels?|buckles?|zippers?|"
    r"batter(?:y|ies)|charger|cables?|cord|screen|keyboard|lens|toner|pouch|case|cover|"
    r"straps?|sleeves?|liners?|frames?|inserts?|spokes?|stitching|pockets?|handles?|laces?|lining|logo|trim|visor|housing|phone|iphone)|"
    r"батаре[а-яё]*|аккумулятор[а-яё]*|кабел[а-яё]*|экран[а-яё]*|клавиатур[а-яё]*|объектив[а-яё]*|"
    r"чехл[а-яё]*|чехол|ремн[а-яё]*|молни[а-яё]*|ручк[а-яё]*|шнурк[а-яё]*|подкладк[а-яё]*|полоск[а-яё]*|корпус[а-яё]*|телефон[а-яё]*|"
    r"люльк[а-яё]*|кейс[а-яё]*|щётк[а-яё]*|щетк[а-яё]*|пуговиц[а-яё]*|насадк[а-яё]*|амбушюр[а-яё]*|фильтр[а-яё]*|"
    r"карман[а-яё]*|вставк[а-яё]*|кнопк[а-яё]*|обод[а-яё]*|ножк[а-яё]*|клавиш[а-яё]*|кол[её]с[а-яё]*|подошв[а-яё]*|циферблат[а-яё]*|ноутбук[а-яё]*|"
    r"логотип[а-яё]*|зарядк[а-яё]*|наушник[а-яё]*|диспле[а-яё]*|камер[а-яё]*|camera|laptop|smartphone|"
    r"knöpfen|schnürsenkeln|reißverschluss|sohle|füßen|zifferblatt|armband|ohrpolstern|metallbeinen|beinen|herstellerlogo|sonnenschirm|ladebox|energiesparprogramm|trommel|ersatzdüse|"
    r"akku|batterie|hülle|schutzfolie|kabel|netzteil|tastatur|objektiv|gurt|griff|visier|kragen|gehäuse|"
    r"cordones|forro|patas|teclas|cremallera|cargador|estuche|agujas|correa|suela|funda|sillín|motor|pantalla|botones|ruedas|batería|teclado|objetivo|tirantes|asas|visera|borde|carcasa|teléfono|"
    r"szczotką|pompą|guzikami|podszewką|rączką|ładowarką|baterią|nogami|koszykiem|etui|podeszwą|tarczą|klawiszami|bateri[a-ząę]*|kablem|klawiatur[a-ząę]*|obiektyw[a-z]*|paskiem|uchwytami|sznurówkami|szybką|obudow[ąa])"
)
_PART_BEFORE = re.compile(
    r"[,;]\s*(?:аккумулятор|батарея|battery|akku|batería|bateria)\s*[:=]?\s+$|"
    + _PART_LINK
    + _PART
    + r"(?:\s+(?:in|w kolorze|de color|цвета))?(?:\s*[:=])?\s+$",
    re.I,
)
_MODIFIER = r"[a-zа-яёäöüßáéíóúąęćłńśźż]+"
_LINK_BEFORE = re.compile(_PART_LINK + rf"(?:{_MODIFIER}\s+)?$", re.I)
# Allow "a new black case", but stop before "with" in "in black with case".
_PART_AFTER = re.compile(
    rf"^\s+(?:(?!{_PREPOSITION}\s)(?:{_AND}\s+)?{_MODIFIER}\s+)?" + _PART + r"\b", re.I
)
_LIGHT_BEFORE = re.compile(
    r"(?:[,;]\s*light|\blight\s*[:=]|\b(?:licht|luz|свет|światł(?:o|em))\s*[:=]?)\s+$", re.I
)
_NEW_SUFFIX = re.compile(
    r"\s+(?:balance|generation|series|generación|serie|generationen|поколени[ея]|сери[яи]|generacj[ai]|seri[ai])\b",
    re.I,
)
_LIGHT_AFTER = re.compile(r"^\s+(?:led\s+)?(?:light|licht|свет(?:ом)?|światło|świetle)\b", re.I)


def _secondary(text: str, m: re.Match[str], attr: str) -> bool:
    before = text[max(0, m.start() - 64) : m.start()]
    after = text[m.end() : m.end() + 48]
    if attr == "color" and (
        _LIGHT_BEFORE.search(before)
        or (_LIGHT_AFTER.match(after) and re.search(_LIGHT, before, re.I))
    ):
        return True
    return bool(
        _PART_BEFORE.search(before) or (_LINK_BEFORE.search(before) and _PART_AFTER.match(after))
    )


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
# Restrict the ambiguous label to coffee variants, excluding regular grind/size.
_REGULAR_COFFEE = re.compile(r"\bregular coffee\b|\bcoffee\b.{0,60}\bregular\s*$", re.I)
_CAFFEINE_FREE = re.compile(r"\b(?:" + _TERMS["caffeine"]["absent"] + r")\b", re.I)
_COFFEE = re.compile(
    r"\b(?:coffee|кофе|kaffee\w*|café|kawa|decaf|entkoffeiniert\w*|descafeinad\w*|bezkofeinow\w*)\b",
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
_IP_CAMERA = (
    r"\b(?:ip[- ]?(?:camera|kamera|камера)|(?:c[aá]mara|kamera|camera|камера)[- ]?ip|"
    r"cctv|security camera|network camera|surveillance camera|камера видеонаблюдения|"
    r"netzwerkkamera|überwachungskamera|cámara de vigilancia|kamera sieciowa)\b"
)
_LENS = r"\b(?:lens(?:es)?|объектив\w*|objektiv\w*|objetivo\w*|obiektyw\w*)\b|\bf\s*(?:/\s*\d|\d{1,2}[.,]\d)"
_LIGHT = (
    r"\b(?:lamps?|bulbs?|light(?:ing)?|led|socket|ламп\w*|светильник\w*|цокол\w*|"
    r"leuchte\w*|lampe\w*|fassung|bombilla\w*|lámpara\w*|casquillo|żarówk\w*|lampka|lampa|gwint)\b"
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
_HOSE = r"\b(?:hose|шланг|gartenschlauch|manguera|wąż)\b"
_FAN = r"\b(?:fans?|вентилятор|gehäuselüfter|lüfter|ventilador|wentylator)\b"
_ROUND = (
    r"\b(?:pan|skillet|saucepan|pot|кастрюля|сковорода|bratpfanne|sartén|patelnia|lens filter|светофильтр|"
    r"objektivfilter|filtro fotográfico|filtr fotograficzny|diameter|диаметр|durchmesser|diámetro|średnica)\b|[ø⌀]"
)
_NETWORK = re.compile(
    r"\b(?:switch|router|коммутатор|маршрутизатор|роутер|conmutador|przełącznik)\b", re.I
)
_FILAMENT = re.compile(r"\b(?:filament|3d-druckfilament|filamento|пластик|филамент)\b", re.I)
_TERM_CONTEXT = {
    "flour_grain": re.compile(
        r"\b(?:flour|мук[аи]|(?:weizen|reis|mais|roggen)?mehl|harina|mąka)\b", re.I
    ),
    "pet_food_flavor": re.compile(
        r"\b(?:(?:dog|cat|pet) food|корм|hundefutter|katzenfutter|(?:comida|pienso) para (?:perros|gatos)|karma dla (?:psa|kota))\b",
        re.I,
    ),
    "psu_form_factor": re.compile(
        r"\b(?:psu|power supply|блок питания|бп|netzteil|fuente de alimentación|zasilacz)\b", re.I
    ),
    "filament_material": _FILAMENT,
    "network_management": _NETWORK,
}
_FOOD_EXCLUSION = re.compile(r"\b(?:without|no|без|sin|ohne|bez)\s+$", re.I)
_FREE_SUFFIX = re.compile(r"^(?:[- ]free|frei)\b", re.I)
_ATX_VERSION = re.compile(r"^\s*\d\.\d", re.I)
# Skip whole dimension tuples so their final component cannot become a
# standalone diameter. Share the quantity grammar for one-sided bounds.
_BOUND = "|".join(
    f"(?P<{op}>"
    + "|".join((r"\b" if part[0].isalpha() else "") + part for part in pattern.split("|"))
    + ")"
    for op, pattern in _PREFIX.items()
)
_START_VALUE = rf"(?:(?:{_BOUND})\s*|\b)"
_DISTANCE = r"\d{1,5}(?:[.,]\d{1,3})?"
_LINEAR = (
    rf"\b{_DISTANCE}(?:(?:{_SEP}|{_RANGE_SEP}){_DISTANCE}){{1,2}}\s*(?:mm|мм|cm|см|m|м)\b|"
    rf"(?:{_START_VALUE}(?:[ø⌀]\s*)?|[ø⌀]\s*)(?P<value>{_DISTANCE})\s*"
)
_SIZE_DOMAINS = {
    "megapixels": (
        _IP_CAMERA,
        _START_VALUE
        + r"(?P<value>\d{1,3}(?:[.,]\d{1,2})?)\s*(?:mp|mpx|мп|мпикс|megapixels?|мегапиксел(?:ь|я|ей))\b",
    ),
    "port_count": (
        _NETWORK.pattern,
        r"\b\d+[.,]\d+\s+(?:port|порт|puerto)\b|"
        + _START_VALUE
        + r"(?P<value>[1-9]\d{0,2})(?:[- ]+(?:lan|ethernet|rj45|poe\+?)[- ]+(?:ports?|порт(?:а|ов)?|puertos?|porty|portów)|\s+(?:port|порт|puerto))\b",
    ),
    "diameter": (_ROUND, _LINEAR + r"(?P<unit>mm|мм|cm|см)\b"),
    "fan_size": (_FAN, _LINEAR + r"(?P<unit>mm|мм|cm|см)\b"),
    "pin_count": (_FAN, r"\b([2-6])[- ]?(?:pin|пин)\b"),
    "hose_length": (_HOSE, _LINEAR + r"(?P<unit>m|м|cm|см)\b"),
    "hose_diameter": (_HOSE, _LINEAR + r"(?P<unit>mm|мм)\b"),
}
_DISPLAY_LABEL = r"(?:screen|display|pantalla|diagonale?|bildschirmdiagonale|экран(?:ом)?|дисплей|диагонал[ьи]|przekątna|przekątnej)"
_TV = r"(?:tv|television|televisor|fernseher|telewizor|телевизор)"
# A case's compatibility range and a bundled monitor belong to separate items.
_SCREEN_NUMBER = r"\d{1,3}(?:[.,]\d{1,4})?"
_EXTRA_LINK = (
    r"(?:\b(?:with|plus|including|and|mit|inklusive|und|con|más|и|с|плюс|z|ze|i)\b|\+)\s*"
    r"(?:[a-zа-яёäöüßáéíóúąęćłńśźż]+\s+){0,2}"
)
_EXTRA_CASE = (
    r"(?:sleeve|case|cover|hülle|tasche|funda|чех(?:ол|лом)|обложк(?:а|ой)|etui|pokrowcem)"
)
_EXTRA_MONITOR = r"(?:monitor|монитор(?:ом)?|fernseher|televisor|monitorem)"
_SCREEN_HINT = re.compile(rf"{_EXTRA_CASE}|{_EXTRA_MONITOR}", re.I)
_CASE_LINK = rf"{_EXTRA_CASE}\b(?:\s+[a-zа-яёäöüßáéíóúąęćłńśźż]+){{0,4}}\s+"
_EXTRA_SIZE = (
    rf"{_SCREEN_NUMBER}(?:\s*[-–—]\s*{_SCREEN_NUMBER})?"
    r'(?:in\b|\s*(?:["″”]|-?(?:inch(?:es)?|zoll|дюйм[а-я]*|pulgadas|cal[iae]|calow[ay])\b))'
)
_SCREEN_EXTRA = re.compile(
    rf"(?P<link>{_EXTRA_LINK})(?:(?P<lead>{_CASE_LINK}|{_EXTRA_MONITOR}\b\s*){_EXTRA_SIZE}"
    rf"|{_EXTRA_SIZE}(?P<monitor>\s*{_EXTRA_MONITOR}\b))",
    re.I,
)
_DOMAINS = {
    **_SIZE_DOMAINS,
    # Require a label for centimetres. A monitor's width is not its diagonal.
    "diagonal": (
        rf"\b(?:{_DISPLAY_LABEL}|monitor|монитор|{_TV}|tablet|tableta|laptop|notebook|ноутбук|планшет)\b",
        rf"\b{_DISPLAY_LABEL}\s*(?:de\s+|:\s*)?({_SCREEN_NUMBER})\s*(?:cm|см)\b"
        rf"|\b({_SCREEN_NUMBER})\s*(?:cm|см)\s+(?:(?:по|de)\s+)?{_DISPLAY_LABEL}\b"
        rf"|\b({_SCREEN_NUMBER})(?:in\b|\s+in\s*$)"
        rf'|\b({_SCREEN_NUMBER})\s*/\s*{_SCREEN_NUMBER}\s*(?:inch(?:es)?\b|zoll\b|дюйм[а-я]*\b|["″”])'
        rf"|\b{_TV}\s+(?:(?:led|oled|qled|lcd|smart|uhd|de)\s+){{0,3}}"
        rf"(?P<tv_size>(?P<tv_cm>{_SCREEN_NUMBER})\s*(?:cm|см))\b"
        r"(?P<extent>\s*(?:[xх×*]\s*\d|wide\b|high\b|ширин[аы]\b|breit\b|de ancho\b|szerokości\b))?",
    ),
    "furniture_color": (
        r"\b(?:schreibtisch|tisch|esstisch|stuhl|regal|schrank|bett|kommode|sideboard|hocker|bank|desk|table|chair|shelf)\b",
        r"\b(?:natur|naturfarben(?:e[nrsm]?)?|natural finish)\b",
    ),
    "memory_type": (r"ddr", r"\b((?:lp[- ]?)?ddr[- ]?(?:[345]x?|3l|5t|2))\b"),
    "graphics_memory_type": (r"gddr", r"\b(gddr[- ]?[3-7]x?)\b"),
    "memory_speed": (
        r"ddr|mt/s|мт/с",
        r"\b(?:(?:lp)?ddr[2-5][xl]?-([1-9]\d{3,4})(?:/([1-9]\d{3,4}))?|([1-9]\d{3,4})\s*(?:mt/s|мт/с))\b",
    ),
    "cpu_socket": (r"lga|am", r"\b(lga[- ]?\d{3,4}|am[45])\b"),
    "m2_size": (r"m\.2", r"\bm\.2[- ]+(22(?:30|42|60|80|110))(?:/(22(?:30|42|60|80|110)))?\b"),
    "waist": (r"\bw", r"\bw\s*(\d{2})\s*[-/]?\s*l\s*(\d{2})\b"),
    "aperture": (_LENS + "|" + _IP_CAMERA, rf"\bf\s*/?\s*({_FSTOP})(?:{_RANGE_SEP}({_FSTOP}))?\b"),
    "focal_length": (
        _LENS + "|" + _IP_CAMERA,
        r"\b(?:filter|фильтр\w*|filtro|filtr)\s*\d+\s*(?:mm|мм)\b|"
        rf"\b{_DISTANCE}(?:{_SEP}{_DISTANCE}){{1,2}}\s*(?:mm|мм)\b|"
        rf"\b([1-9]\d{{0,3}}(?:[.,]\d{{1,3}})?)(?:{_RANGE_SEP}([1-9]\d{{0,3}}(?:[.,]\d{{1,3}})?))?\s*(?:mm|мм)\b",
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
    "furniture_color": "natur",
    "diagonal": r"cm|см|[0-9]in\b|in\s*$|/",
    "megapixels": "c[aá]m|kam|кам|ip|cctv|netzwerk|überwach",
    "port_count": _NETWORK.pattern.replace(r"\b", ""),
    "diameter": _ROUND.replace(r"\b", ""),
    "fan_size": _FAN.replace(r"\b", ""),
    "pin_count": "pin|пин",
    "hose_length": _HOSE.replace(r"\b", ""),
    "hose_diameter": _HOSE.replace(r"\b", ""),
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
    if attr in _SIZE_DOMAINS and attr != "pin_count":
        if not m["value"]:
            return
        unit = {"port_count": "ports", "megapixels": "MP"}.get(attr, "mm")
        factor = (
            1
            if unit != "mm"
            else {"mm": 1, "мм": 1, "cm": 10, "см": 10, "m": 1000, "м": 1000}[m["unit"].lower()]
        )
        op: Literal["ge", "le", "gt", "lt", "eq"] = (
            "ge" if m["ge"] else "gt" if m["gt"] else "le" if m["le"] else "lt" if m["lt"] else "eq"
        )
        yield Spec(attr, _scale(m["value"], factor), unit, source, op)
        return
    if attr == "furniture_color":
        yield Spec("color", "natural", "", source)
        return
    if attr == "diagonal":
        if m["extent"]:
            return
        source = m["tv_size"] or source
        if cm := m[1] or m[2] or m["tv_cm"]:
            value = f"{float(cm.replace(',', '.')) / 2.54:.6f}".rstrip("0").rstrip(".")
        else:
            # The regular quantity parser already captures the second option.
            value = _scale(m[3] or m[4], 1)
        yield Spec(attr, value, "in", source)
        return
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
# Candidate filters only need a necessary marker. Full Unicode stems with
# trailing wildcards can exhaust the regex set's DFA cache on mixed catalogs.
_TERM_HINTS = {
    # Only truncate terminal wildcards. A stem in the middle of a phrase
    # (e.g. Polish powder coating) still needs to match its inflection.
    **{
        key: re.sub(r"\\w\*(?=\||$)", "", "|".join(terms.values()))
        for key, terms in _TERMS.items()
        if any(r"\w*" in rx for rx in terms.values())
    },
    # Short stems keep the shared regex set small. Full terms verify each hit.
    "condition": _conditions.HINT,
    "color": _colors.HINT,
    "flour_grain": "flour|мук|weizen|reis|mais|roggen|mehl|harina|mąka",
    "pet_food_flavor": "food|корм|hundefutter|katzenfutter|comida|pienso|karma",
    "drive_location": r"extern|intern|portabl|внешн|внутренн|переносн|tragbar|zewnętrz|wewnętrz|przenoś",
    "light_tone": r"warm|cool|cold|neutral|тёпл|тепл|холодн|нейтральн|kalt|blanco|ciepła|zimna|neutralna",
    "coffee_form": _COFFEE.pattern.replace(r"\w*", "").replace(r"\b", ""),
    "carbonation": "still|sparkl|carbonated|без газа|негаз|газиров|с газом|sprudel|sin gas|con gas|niegaz|gazow",
}
_GUARDS = (
    [
        _APPAREL.pattern
        if key == "clothing_size"
        else _TERM_HINTS.get(key, "|".join(terms.values()))
        for key, terms in _TERMS.items()
    ]
    + [prefix for prefix, _ in _VERSIONS.values()]
    + [_SIZE.pattern.lower()]
)
# In pure Python, reject small groups of unrelated fields before running
# each pattern. Preserve declaration order, including overlapping attributes.
_BUCKET_SIZE = 3
_BUCKETS = tuple(
    (
        re.compile(r"\b(?:" + "|".join(_GUARDS[i : i + _BUCKET_SIZE]) + ")"),
        _GROUPS[i : min(i + _BUCKET_SIZE, len(_GUARDS))],
    )
    for i in range(0, len(_GUARDS), _BUCKET_SIZE)
)
# Broad hints such as "mm" should not run every bound expression. Check
# product words first for the context-specific size and port fields.
_domain_start = len(_GUARDS)
_other_start = _domain_start + len(_SIZE_DOMAINS)
_SIZE_GROUPS = _GROUPS[_domain_start:_other_start]
_SIZE_HINT = re.compile(
    r"\b(?:" + "|".join(_DOMAIN_HINTS[key] for key, _ in _SIZE_GROUPS) + r")|[ø⌀]"
)
_ANY_DOMAIN = re.compile("|".join(_DOMAIN_HINTS[key] for key, _ in _GROUPS[_other_start:]))
_candidates = prefilter([*_GUARDS, *(_DOMAIN_HINTS[key] for key in _DOMAINS)])


def attributes(text: str, candidates: list[int] | None = None) -> Iterator[Spec]:
    if _candidates is None:
        lower = text.lower().strip()
        groups: tuple[tuple[str, re.Pattern[str]], ...] = ()
        if any(c in text for c in "İıſ"):
            groups = _GROUPS
        else:
            for guard, bucket in _BUCKETS:
                if guard.search(lower):
                    groups += bucket
            if _SIZE_HINT.search(lower):
                groups += _SIZE_GROUPS
            if _ANY_DOMAIN.search(lower):
                groups += _GROUPS[_other_start:]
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
            if (context := _TERM_CONTEXT.get(attr)) and not context.search(text):
                continue
            if attr in {"flour_grain", "pet_food_flavor"} and (
                _FOOD_EXCLUSION.search(text[: m.start()]) or _FREE_SUFFIX.match(text[m.end() :])
            ):
                continue
            if value == "ATX" and (
                (
                    attr == "motherboard_form_factor"
                    and _TERM_CONTEXT["psu_form_factor"].search(text)
                )
                or (attr == "psu_form_factor" and _ATX_VERSION.match(text[m.end() :]))
            ):
                continue
            if attr == "light_tone" and not re.search(_LIGHT, text, re.I):
                continue
            if (
                attr == "caffeine"
                and m[0].lower() == "regular"
                and (not _REGULAR_COFFEE.search(text) or _CAFFEINE_FREE.search(text))
            ):
                continue
            if attr == "coffee_form" and not _COFFEE.search(text):
                continue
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
            if value in {"damaged", "broken", "cosmetic_wear"} and _conditions.PACKAGING.match(
                text, m.end()
            ):
                continue
            if attr == "condition" and _conditions.NO_WEAR.search(
                text[max(0, m.start() - 24) : m.start()]
            ):
                continue
            if attr in {"color", "condition"} and _secondary(text, m, attr):
                continue
            if value == "new" and _NEW_SUFFIX.match(text, m.end()):
                continue
            if attr in {"condition", "grade", "material", "color", "finish", "coating"}:
                negated = re.search(
                    r"\b(?:not|не|nicht|no|nie)\s+$", text[max(0, m.start() - 16) : m.start()], re.I
                )
                if negated:
                    if value == "cosmetic_wear":
                        continue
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
