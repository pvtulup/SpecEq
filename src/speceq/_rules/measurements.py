import re
from collections.abc import Iterable

from .categories import _battery_range_compatible, _item_counts
from .codes import _code_present
from .parsing import Measure, Parsed, _dims_close, _near, _to_float
from .phones import _phone_galaxy, _phone_iphone, _simple_phone_sig
from .values import _has_compatible, _values_close, _weight_compatible


def _has_compatible_pack_total(
    kind: str, q_values: Iterable[Measure], t_values: Iterable[Measure], text: str
) -> bool:
    counts = _item_counts(text)
    if not counts:
        return False
    return any(
        _values_close(kind, qv.value, tv.value * count)
        for qv in q_values
        for tv in t_values
        for count in counts
        if count > 1
    )


def _graphics_vram_values(text: str) -> list[float]:
    if not any(w in text for w in ("видеокарта", "rtx", "geforce", "radeon")):
        return []
    vals: list[float] = []
    for m in re.finditer(
        r"(?<!pcie)(?<!pcie\s)(?<!pci-e)(?<!pci-e\s)\b(?:rtx|geforce|radeon|rx)?\s*\d{4}\s*(?:ti|ти|xt)?\s+(\d{1,2})\s*(?:gb|гб|g)\b",
        text,
        re.I,
    ):
        vals.append(float(m.group(1)))
    for m in re.finditer(
        r"\b(\d{1,2})\s*(?:gb|гб|g)\b(?=.{0,36}\b(?:видеокарт|rtx|geforce|radeon|gddr))", text, re.I
    ):
        vals.append(float(m.group(1)))
    if not vals:
        for m in re.finditer(
            r"\b(?:rtx|geforce|radeon|rx)\s*\d{4}\s*(?:ti|ти|xt)?\s+(\d{1,2})(?!\d)", text, re.I
        ):
            vals.append(float(m.group(1)))
    return [v for v in vals if v in {4, 6, 8, 10, 12, 16, 20, 24, 32, 48}]


def _measure_conflict(q: Parsed, t: Parsed) -> bool:
    combined_text = q.text + " " + t.text
    if (
        q.measures.get("battery_mah")
        and t.measures.get("battery_mah")
        and any(
            w in combined_text
            for w in ("аккумулятор", "power bank", "повербанк", "портативное заряд")
        )
        and not _has_compatible(q.measures["battery_mah"], t.measures["battery_mah"])
    ):
        return True
    if (
        q.measures.get("length")
        and t.measures.get("length")
        and ("сантоку" in combined_text or ("нож" in combined_text and "лезви" in combined_text))
        and not _has_compatible(q.measures["length"], t.measures["length"])
    ):
        return True
    strict_kinds = (
        "ram",
        "storage",
        "vram",
        "den",
        "percent",
        "power",
        "battery_ah",
        "voltage",
        "current",
        "dose_mg",
        "rpm",
        "density",
        "temperature",
    )
    for kind in strict_kinds:
        if kind == "battery_ah" and "аккумулятор для" in q.text:
            continue
        if (
            kind == "vram"
            and q.measures.get(kind)
            and any(
                _values_close("vram", qv.value, tv.value)
                for qv in q.measures[kind]
                for tv in t.measures.get("memory", [])
            )
        ):
            continue
        if q.measures.get(kind) and t.measures.get(kind):
            if kind == "vram":
                q_vram = _graphics_vram_values(q.text)
                t_vram = _graphics_vram_values(t.text)
                if (
                    q_vram
                    and t_vram
                    and not any(_values_close("vram", a, b) for a in q_vram for b in t_vram)
                ):
                    return True
            if _battery_range_compatible(q, t, kind):
                continue
            if (
                kind == "vram"
                and any(w in (q.text + " " + t.text) for w in ("playstation", "ps5", "приставка"))
                and t.measures.get("storage")
                and any(
                    _values_close("storage", qv.value, tv.value)
                    for qv in q.measures[kind]
                    for tv in t.measures["storage"]
                )
            ):
                continue
            same_phone = any(
                getter(q.text) and getter(q.text) == getter(t.text)
                for getter in (_phone_iphone, _phone_galaxy, _simple_phone_sig)
            )
            if (
                kind == "ram"
                and same_phone
                and "flip" in (q.text + " " + t.text)
                and _has_compatible(q.measures.get("storage", []), t.measures.get("storage", []))
            ):
                continue
            if (
                kind == "storage"
                and same_phone
                and len(q.measures[kind]) > 1
                and len(t.measures[kind]) > 1
            ):
                q_vals = {round(m.value) for m in q.measures[kind] if m.value >= 128}
                t_vals = {round(m.value) for m in t.measures[kind] if m.value >= 128}
                if q_vals and q_vals.issubset(t_vals | {1024}):
                    continue
            if kind == "storage":
                q_big = [m for m in q.measures[kind] if m.value >= 128]
                t_big = [m for m in t.measures[kind] if m.value >= 128]
                if q_big and t_big and not _has_compatible(q_big, t_big):
                    return True
            if not _has_compatible(q.measures[kind], t.measures[kind]):
                return True

    if q.measures.get("frequency") and t.measures.get("frequency"):
        if any(w in q.text for w in ("монитор", "телевизор")) and not _has_compatible(
            q.measures["frequency"], t.measures["frequency"]
        ):
            return True

    for kind in ("volume", "weight"):
        if q.measures.get(kind) and t.measures.get(kind):
            if _has_compatible_pack_total(kind, q.measures[kind], t.measures[kind], t.text):
                continue
            if kind == "weight" and _weight_compatible(
                q, t, (m.value for m in q.measures[kind]), (m.value for m in t.measures[kind])
            ):
                continue
            if kind == "volume":
                ranges = [
                    (_to_float(a) * 1000.0, _to_float(b) * 1000.0)
                    for a, b in re.findall(
                        r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*(?:л|литр\w*|l)\b",
                        q.text,
                        re.I,
                    )
                ]
                if ranges and any(
                    lo <= tv.value <= hi for lo, hi in ranges for tv in t.measures[kind]
                ):
                    continue
            if (
                kind == "volume"
                and "холодильник" in q.text
                and "от" in q.text
                and any(tv.value >= qv.value for qv in q.measures[kind] for tv in t.measures[kind])
            ):
                continue
            if (
                kind == "volume"
                and "масло" not in q.text
                and q.codes
                and any(_code_present(c, t) for c in q.codes)
                and not any(m.context == "oil_tail" for m in q.measures[kind])
            ):
                continue
            if (
                kind == "volume"
                and re.search(r"\bпечь\b|свч|микроволнов", q.text)
                and any(tv.value >= qv.value for qv in q.measures[kind] for tv in t.measures[kind])
            ):
                continue
            if not _has_compatible(q.measures[kind], t.measures[kind]):
                return True

    if q.measures.get("diagonal"):
        t_diag = t.measures.get("diagonal", [])
        # TV diagonal can be advertised in cm without the word "diagonal".
        if "телевизор" in q.text:
            t_diag = t_diag + [
                m
                for m in t.measures.get("length", [])
                if 450 <= m.value <= 2200
                and _near(
                    t.text,
                    t.text.find(str(int(round(m.value / 10)))),
                    t.text.find(str(int(round(m.value / 10)))) + 1,
                    ("телевизор",),
                    80,
                )
            ]
        same_phone = any(
            getter(q.text) and getter(q.text) == getter(t.text)
            for getter in (_phone_iphone, _phone_galaxy, _simple_phone_sig)
        )
        macbook_title = "macbook" in t.text or (
            "apple" in t.text and any(w in t.text for w in ("ноутбук", "laptop", "macos"))
        )
        if (
            "macbook" in q.text
            and macbook_title
            and t_diag
            and any(
                abs(qv.value - tv.value) <= 18.0 for qv in q.measures["diagonal"] for tv in t_diag
            )
        ):
            t_diag = []
        if t_diag and not same_phone and not _has_compatible(q.measures["diagonal"], t_diag):
            return True

    if q.measures.get("memory") and t.measures.get("storage"):
        same_phone = any(
            getter(q.text) and getter(q.text) == getter(t.text)
            for getter in (_phone_iphone, _phone_galaxy, _simple_phone_sig)
        )
        if (
            same_phone
            and not _has_compatible(q.measures["memory"], t.measures["storage"])
            and not _has_compatible(q.measures["memory"], t.measures.get("memory", []))
            and not _has_compatible(q.measures["memory"], t.measures.get("ram", []))
        ):
            return True

    if q.measures.get("memory") and t.measures.get("ram"):
        if any(w in q.text for w in ("ноутбук", "macbook")):
            q_ram_like = [m for m in q.measures["memory"] if 2 <= m.value <= 128]
            if q_ram_like and not _has_compatible(q_ram_like, t.measures["ram"]):
                return True

    if q.measures.get("memory") and t.measures.get("storage"):
        if any(
            w in q.text
            for w in ("ноутбук", "macbook", "смартфон", "phone", "планшет", "matepad", "iphone")
        ):
            q_storage_like = [m for m in q.measures["memory"] if m.value >= 128]
            t_storage_union = list(t.measures["storage"]) + [
                m for m in t.measures.get("memory", []) if m.value >= 128
            ]
            if q_storage_like and not _has_compatible(q_storage_like, t_storage_union):
                return True

    if q.measures.get("storage") and t.measures.get("memory"):
        if any(
            w in q.text
            for w in (
                "ноутбук",
                "macbook",
                "смартфон",
                "phone",
                "планшет",
                "matepad",
                "iphone",
                "teclast",
            )
        ):
            common_storage = (128, 256, 512, 1000, 1024, 2000, 2048, 4000, 4096)
            t_storage_like = [
                m
                for m in t.measures["memory"]
                if any(_values_close("storage", m.value, v) for v in common_storage)
            ]
            q_storage_like = [m for m in q.measures["storage"] if m.value >= 64]
            if (
                q_storage_like
                and t_storage_like
                and not _has_compatible(q_storage_like, t_storage_like)
            ):
                return True

    if q.measures.get("length") and t.measures.get("length"):
        length_context = (
            "шнур",
            "cable",
            "кабель",
            "сверло",
            "елка",
            "ель",
            "панел",
            "изголов",
            "ключ",
            "кофр",
            "тарел",
            "коврик",
            "ковер",
            "лампа",
            "часы",
            "окно",
            "двер",
            "лежан",
            "ваза",
            "дворник",
            "стеклоочист",
            "шнек",
            "телескоп",
            "катушка",
            "диаметр",
        )
        t_lengths = list(t.measures["length"])
        for dim in t.dimensions:
            for v in dim:
                t_lengths.append(Measure("length", v * 10.0, "mm", "dim"))
        if any(w in q.text for w in length_context):
            q_long = [m for m in q.measures["length"] if m.value >= 1000]
            t_long = [m for m in t_lengths if m.value >= 1000]
            if q_long and t_long and not _has_compatible(q_long, t_long):
                return True
            if not _has_compatible(q.measures["length"], t_lengths):
                return True

    # Bare memory is risky in long cards; compare it for storage/RAM/GPU products only.
    if q.measures.get("memory") and t.measures.get("memory"):
        if any(
            w in q.text
            for w in (
                "ssd",
                "hdd",
                "ram",
                "ddr",
                "microsd",
                "rtx",
                "geforce",
                "macbook",
                "\u0432\u0438\u0434\u0435\u043e\u043a\u0430\u0440\u0442",
                "\u043d\u0430\u043a\u043e\u043f\u0438\u0442\u0435\u043b",
                "\u0434\u0438\u0441\u043a",
                "\u043a\u0430\u0440\u0442\u0430 \u043f\u0430\u043c\u044f\u0442\u0438",
            )
        ):
            q_ram_only = (
                "macbook" in q.text
                and all(2 <= m.value <= 128 for m in q.measures["memory"])
                and t.measures.get("ram")
                and _has_compatible(q.measures["memory"], t.measures["ram"])
            )
            if not q_ram_only and not _has_compatible(q.measures["memory"], t.measures["memory"]):
                return True
        if any(
            w in q.text
            for w in (
                "\u0441\u043c\u0430\u0440\u0442\u0444\u043e\u043d",
                "phone",
                "iphone",
                "galaxy",
                "xiaomi",
                "redmi",
                "realme",
                "honor",
                "huawei",
                "vivo",
                "oneplus",
                "poco",
            )
        ):
            q_storage_like = [m for m in q.measures["memory"] if 64 <= m.value <= 2048]
            phone_storage = (64, 128, 256, 512, 1000, 1024, 2000, 2048)
            t_storage_like = [
                m
                for m in t.measures["memory"]
                if any(_values_close("storage", m.value, v) for v in phone_storage)
            ]
            if (
                q_storage_like
                and t_storage_like
                and not _has_compatible(q_storage_like, t_storage_like)
            ):
                return True
    return False


def _dimension_conflict(q: Parsed, t: Parsed) -> bool:
    if not q.dimensions or not t.dimensions:
        return False
    if any(max(dim) > 1000 for dim in q.dimensions) and "монитор" not in q.text:
        return False
    if "теплица" in (q.text + " " + t.text):
        for q_dim in q.dimensions:
            for t_dim in t.dimensions:
                if len(q_dim) == 2 and len(t_dim) >= 2 and _dims_close(q_dim, t_dim[:2]):
                    return False
    return not any(_dims_close(a, b) for a in q.dimensions for b in t.dimensions)


def _tire_conflict(q: Parsed, t: Parsed) -> bool:
    if not q.tires or not t.tires:
        return False
    exact_t = {x for x in t.tires if x[2] != 0}
    if any(qr != 0 for _, _, qr in q.tires) and exact_t:
        return all((qw, qa, qr) not in exact_t for qw, qa, qr in q.tires if qr != 0)
    for qw, qa, qr in q.tires:
        for tw, ta, tr in t.tires:
            if qw == tw and qa == ta and (qr == tr or qr == 0 or tr == 0):
                return False
    return True


def _oil_conflict(q: Parsed, t: Parsed) -> bool:
    return bool(q.oils and t.oils and q.oils.isdisjoint(t.oils))


def _diopter_conflict(q: Parsed, t: Parsed) -> bool:
    if not q.diopters or not t.diopters:
        return False
    return not any(abs(a - b) <= 0.01 for a in q.diopters for b in t.diopters)
