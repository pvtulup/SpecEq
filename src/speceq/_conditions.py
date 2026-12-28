"""Condition evidence shared by the Python and native parsers."""

import re
from itertools import combinations

from ._spec import Spec, Status

# Keep longer descriptions before words they contain. Every expression
# starts with a literal stem for the candidate filter.
_FORMS = {
    "open_box": (
        "open[- ]box",
        "box opened",
        "вскрытая упаковка",
        "открытая упаковка",
        "вскрыт(?:ый|ая|ое|ые)",
        "geöffnete verpackung",
        "caja abierta",
        "otwarte opakowanie",
    ),
    "like_new": (
        r"like[- ]new(?:[, ]+used (?:once|twice|\d+ times))?",
        "neuwertig(?:e[nrsm]?)?",
        "в состоянии новых",
        "в идеальном состоянии",
        "mint condition",
        "estado impecable",
        "как нов(?:ый|ая|ое|ые)",
        r"wie\s+neu",
        r"como\s+nuev[oa]s?(?:[, ]+usad[oa]s? (?:una vez|dos veces|\d+ veces))?",
        r"jak\s+now[aye]",
    ),
    "refurbished": (
        "refurbished",
        "renewed",
        "reconditioned",
        "после (?:заводского )?восстановления",
        "восстановленн[а-яё]*",
        "generalüberholt(?:e[nrsm]?)?",
        "reacondicionad[oa]s?",
        "odnowion[ayeą]",
    ),
    "display": (
        "ex[- ]display",
        "display (?:unit|model)",
        "floor model",
        "витринн[а-яё]+ образец",
        "с витрины",
        "ausstellungsstück",
        "vorführgerät",
        "de exposici[oó]n",
        "powystawow[aye]",
    ),
    "for_parts": (
        "for (?:parts|spares)",
        "на запчасти",
        "als ersatzteilspender",
        "para piezas",
        "na części",
    ),
    "damaged": (
        "damaged",
        "с повреждениями",
        "с трещинами на корпусе",
        "cracked (?:screen|display|housing)",
        "broken (?:screen|display|housing)",
        "треснул[аи]? (?:экран|дисплей|корпус)",
        "разбит[а-яё]* (?:экран|дисплей)[а-яё]*",
        "трещин[а-яё]* на (?:экране|корпусе|дисплее)",
        "не работает (?:экран|дисплей)",
        "crack(?:s)? (?:on|in) (?:the )?(?:screen|display|housing)",
        "поврежд[её]н[а-яё]* (?:корпус|диспле|экран)[а-яё]*",
        "beschädigt(?:e[nrsm]?)?",
        "displaybruch",
        "pantalla (?:rota|agrietada)",
        "carcasa rota",
        "pęknięt[ayąe] (?:ekran|obudow[ęaą])",
    ),
    "broken": (
        "broken",
        "non[- ]working",
        "out of order",
        "not working",
        "defective",
        "faulty",
        "won['’]t (?:turn on|power on|start)",
        "does not (?:turn on|power on|work)",
        "нерабоч[а-яё]+",
        "не в рабочем состоянии",
        "неисправ[а-яё]*",
        "сломан[а-яё]*",
        "не (?:включа(?:ется|ются)|работа(?:ет|ют)|запуска(?:ется|ются))",
        "defekt(?:e[nrsm]?)?",
        "startet nicht mehr",
        "funktioniert nicht",
        "geht nicht an",
        "averiad[oa]",
        "no (?:enciende|funciona)",
        "sin imagen",
        "uszkodzon[aye]",
        "nie (?:włącza się|działa|uruchamia się)",
    ),
    "working": (
        "fully functional",
        "in working order",
        "works (?:perfectly|well|properly)",
        "tested and working",
        "вс[её] работает",
        "fully working",
        "working (?:phone|laptop|camera|tablet|printer|console|monitor|tv)",
        "working$",
        "works$",
        "в рабочем состоянии",
        "работает без (?:нареканий|проблем)",
        "работает$",
        "работают$",
        "полностью исправ[а-яё]*",
        "исправ(?:ен|на|но|ны|ный|ная|ное|ные)",
        "работает исправно",
        "voll funktionsfähig",
        "funktioniert einwandfrei",
        "funciona perfectamente",
        "w pełni sprawn[aye]",
        "działa bez zarzutu",
    ),
    "no_wear": (
        "no (?:visible )?wear",
        "no (?:visible )?signs of (?:use|wear)",
        "without (?:visible )?signs of (?:use|wear)",
        "без (?:видимых )?следов (?:использования|износа|эксплуатации|носки)",
        "ohne gebrauchsspuren",
        "sin (?:marcas|señales) de uso",
        "bez śladów użytkowania",
    ),
    "cosmetic_wear": (
        "cosmetic (?:wear|damage)",
        "minor (?:wear|scratches|scuffs)",
        "light scratches",
        "scratched",
        "scratches",
        "scuffed",
        "scuffs",
        "small dent",
        "царапин[аы]",
        "поцарапан[а-яё]*",
        "пот[её]рт(?:ый|ая|ое|ые|а|о)? корпус[а-яё]*",
        "царапинами",
        "пот[её]ртост(?:ь|и|ями)",
        "вмятин[аы]",
        "kratzern?",
        "leichte gebrauchsspuren",
        "arañazos",
        "rayones",
        "drobne rysy",
    ),
    "worn": (
        "worn out",
        "сильно изношен[а-яё]*",
        "сильные следы износа",
        "heavily worn",
        "worn$",
        "изношен(?:а|ы|о|ный|ная|ные|ное)?",
        "well[- ]worn",
        "heavy (?:wear|signs of use)",
        "heavily scratched",
        "сильн[а-яё]+ (?:износ[а-яё]*|пот[её]ртост[а-яё]*)",
        "сильно поцарапан[а-яё]*",
        "значительн[а-яё]* износ[а-яё]*",
        "stark(?:e[nrsm]?)? (?:gebrauchsspuren|abgenutzt)",
        "desgaste (?:visible|intenso)",
        "muy desgastad[oa]",
        "licznymi rysami",
        "liczne rysy",
        "mocno zużyt[aye]",
    ),
    "used": (
        "second[- ]hand",
        "used",
        "pre[- ]owned",
        "signs of (?:use|wear)",
        "played (?:twice|several times)",
        "worn (?:once|twice)",
        "носили (?:один раз|дважды)",
        "был[аои]? в использовании",
        "после эксплуатации",
        "б/у",
        r"б\.у",
        "бу",
        "подержанн[а-яё]*",
        "бывш(?:ий|ая|ее|ие) в употреблении",
        r"с пробегом [1-9]\d*(?:[ .]\d{3})? (?:кадров|км)",
        "после (?:года|месяца|сезона) (?:работы|использования|эксплуатации)",
        "использовал(?:ся|ась|ось|ись) (?:один раз|дважды|год|месяц)",
        r"после \d+ (?:лет|месяцев|сезонов) (?:работы|использования|эксплуатации)",
        "со следами (?:использования|эксплуатации|носки)",
        "gebraucht(?:e[nrsm]?)?",
        "aus zweiter hand",
        "mit gebrauchsspuren",
        "zwei (?:sommer|jahre|saisons) gefahren",
        "usad[oa]s?",
        "de segunda mano",
        "con marcas de uso",
        "używan[ayeą]",
        "z drugiej ręki",
        "ze śladami użytkowania",
        "po (?:jednym sezonie|dwóch sezonach|kilku sezonach) (?:jazdy|użytkowania)",
    ),
    "new": (
        "never (?:used|worn)",
        "unused",
        "unbenutzt(?:e[nrsm]?)?",
        "sin usar",
        "nieużywan[aye]",
        "не использовал(?:ся|ась|ось|ись)",
        "никогда не использовал[а-яё]*",
        "brand new",
        "new",
        "factory[- ]sealed",
        "unopened",
        "нов(?:ый|ая|ое|ые)",
        "не вскрывал(?:ся|ась|ось|ись)",
        "не распаковывал[аи]?",
        "заводск[а-яё]+ пломб[а-яё]+ цел[аы]",
        "запечатан(?:ный|ная|ные|ное|а|ы|о)?",
        "fabrikneu(?:e[nrsm]?)?",
        "neu(?:e[nrsm]?)?",
        "originalversiegelt",
        "ungeöffnet",
        "a estrenar",
        "sin abrir",
        "nuev[oa]s?",
        "now[aye]",
    ),
}

TERMS = {name: "|".join(forms) for name, forms in _FORMS.items()}
HINT = "|".join(
    sorted(
        {
            re.split(r"[^\w /-]", form, maxsplit=1)[0][:4]
            for forms in _FORMS.values()
            for form in forms
        }
    )
)
# A negated observation is not a positive one. Preserve the normal
# "not new" / "no usado" exclusion grammar for sale grades.
NO_WEAR = re.compile(r"\b(?:without|без|нет|ohne|keine[nrms]?|sin|bez)\s+$", re.I)
PACKAGING = re.compile(
    r"\s+(?:box|packaging|protector|упаковк[а-яё]*|коробк[а-яё]*|verpackung|caja|opakowanie)\b",
    re.I,
)

# Functionality, visible damage and sale grade can coexist. Only explicit
# incompatibilities should turn into a conflict.
_GRADES = {"new", "used", "like_new", "refurbished", "open_box", "display"}
_CONFLICTS = {
    frozenset(("working", "broken")),
    frozenset(("no_wear", "worn")),
    frozenset(("no_wear", "cosmetic_wear")),
    *(
        frozenset((a, b))
        for a in ("new", "like_new")
        for b in ("cosmetic_wear", "worn", "damaged", "broken", "for_parts")
    ),
}


def _status(want: str, found: str) -> Status:
    if want == found or (want == "used" and found == "worn"):
        return "match"
    if (want in _GRADES and found in _GRADES) or frozenset((want, found)) in _CONFLICTS:
        return "conflict"
    return "unknown"


STATUS = {a: {b: _status(a, b) for b in TERMS} for a in TERMS}


def ambiguous(values: set[str]) -> bool:
    return any(STATUS[a][b] == "conflict" for a, b in combinations(values, 2))


def compare_conditions(expected: list[Spec], actual: list[Spec]) -> Status:
    if not actual or any(s.operator != "eq" for s in actual):
        return "unknown"
    found = {s.value for s in actual}
    if ambiguous(found) or ambiguous({s.value for s in expected if s.operator == "eq"}):
        return "unknown"
    result: Status = "match"
    for spec in expected:
        evidence = {STATUS[spec.value][v] for v in found}
        if "match" in evidence:
            if spec.operator == "ne":
                return "conflict"
        elif "conflict" in evidence:
            if spec.operator != "ne":
                return "conflict"
        else:
            result = "unknown"
    return result
