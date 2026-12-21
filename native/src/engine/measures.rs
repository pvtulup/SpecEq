//! Tolerances are relative to the query. Product comparisons evaluate both
//! directions separately, just like the Python reference.
use super::*;

pub fn close(k: &str, a: f64, b: f64) -> bool {
    let (floor, rate): (f64, f64) = match k {
        "ram" | "memory" | "storage" | "vram" if a.abs().min(b.abs()) < 1.0 => (0.01, 0.0),
        "ram" | "memory" | "storage" | "vram" => (0.75, 0.035),
        "weight" | "volume" => (2.0, 0.025),
        "diagonal" => (1.5, 0.015),
        "length" => (1.5, 0.02),
        "battery_mah" => (25.0, 0.03),
        "frequency" => (1.0, 0.02),
        _ => (0.05, 0.02),
    };
    (a - b).abs() <= floor.max(a * rate)
}

pub fn overlap(k: &str, a: &[f64], b: &[f64]) -> bool {
    a.iter().any(|&x| b.iter().any(|&y| close(k, x, y)))
}

fn mismatch(k: &str, a: &[f64], b: &[f64]) -> bool {
    !a.is_empty() && !b.is_empty() && !overlap(k, a, b)
}

pub fn compatible_values(q: &Facts, t: &Facts, k: &str, j: &str) -> bool {
    !q.measures.contains_key(k)
        || !t.measures.contains_key(j)
        || !mismatch(k, &q.vals(k), &t.vals(j))
}

fn scaled(v: &[f64]) -> Vec<f64> {
    let mut a: Vec<_> = v.iter().map(|x| x.abs()).collect();
    a.sort_by(f64::total_cmp);
    if a.last().is_some_and(|x| *x > 300.0) && a[0] >= 40.0 {
        for x in &mut a {
            *x /= 10.0
        }
    }
    a
}

fn dims(a: &[f64], b: &[f64]) -> bool {
    let (a, b) = (scaled(a), scaled(b));
    if a.len() != b.len() {
        let (s, l) = if a.len() < b.len() { (a, b) } else { (b, a) };
        return s.len() >= 2 && l.windows(s.len()).any(|w| dims(&s, w));
    }
    let pairs = a.iter().copied().zip(b.iter().copied());
    [10.0, 100.0].iter().any(|&f| {
        pairs
            .clone()
            .all(|(x, y)| x.min(y) > 0.0 && (x.max(y) / x.min(y) - f).abs() <= f * 0.005)
    }) || pairs.into_iter().all(|(x, y)| {
        (x - y).abs()
            <= if x.max(y) <= 5.0 {
                0.5
            } else {
                0.15_f64.max(x * 0.015)
            }
    })
}

pub fn common_dims(q: &Facts, t: &Facts) -> bool {
    q.dimensions
        .iter()
        .any(|a| t.dimensions.iter().any(|b| dims(a, b)))
}

pub fn dimension(q: &Facts, t: &Facts) -> bool {
    !q.dimensions.is_empty()
        && !t.dimensions.is_empty()
        && (q.has("монитор") || !q.dimensions.iter().flatten().any(|&v| v > 1000.0))
        && !((q.has("теплица") || t.has("теплица")) && {
            q.dimensions.iter().any(|a| {
                a.len() == 2
                    && t.dimensions
                        .iter()
                        .any(|b| b.len() >= 2 && dims(a, &b[..2]))
            })
        })
        && !common_dims(q, t)
}

pub fn weight_ok(q: &Facts, t: &Facts, a: &[f64], b: &[f64]) -> bool {
    if overlap("weight", a, b)
        || q.has("корм")
            && a.iter().any(|&v| {
                v >= 5000.0 && v % 1000.0 == 0.0 && b.iter().any(|y| (v..v + 1000.0).contains(y))
            })
    {
        return true;
    }
    let Some(c) = rx!(r"(?i)([1-6])\s+(\d{3})\s*(?:гр|г|g)\b")
        .captures_iter(&q.raw)
        .find(|c| !q.raw[..c.get(0).unwrap().start()].ends_with(|v: char| v.is_ascii_digit()))
    else {
        return false;
    };
    &c[2] != "000"
        && rx!(r"\d+").find_iter(&t.text).any(|s| s.as_str() == &c[1])
        && overlap("weight", &[num(&c[2])], b)
}

fn in_range(q: &Facts, b: &[f64], battery: bool) -> bool {
    let (r, f) = if battery {
        (
            rx!(r"(\d+(?:[.,]\d+)?)\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*(?:ah|ач)\b"),
            1.0,
        )
    } else {
        (
            rx!(r"(\d+(?:[.,]\d+)?)\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*(?:л|литр\w*|l)\b"),
            1000.0,
        )
    };
    r.captures_iter(&q.text).any(|c| {
        !q.text[..c.get(0).unwrap().start()]
            .ends_with(|v: char| v.is_ascii_digit() || v == '.' || v == ',')
            && b.iter()
                .any(|y| (num(&c[1]) * f..=num(&c[2]) * f).contains(y))
    })
}

fn select(v: &[f64], pred: impl Fn(f64) -> bool) -> Vec<f64> {
    v.iter().copied().filter(|&x| pred(x)).collect()
}

fn memory(q: &Facts, t: &Facts) -> bool {
    let (a, b) = (q.vals("memory"), t.vals("memory"));
    let (s, r) = (t.vals("storage"), t.vals("ram"));
    let laptop = q.any(&["ноутбук", "macbook"]);
    let device = laptop || q.any(&["смартфон", "phone", "планшет", "matepad", "iphone"]);
    if !a.is_empty() && !s.is_empty() {
        if q.same_phone(t) && ![&s, &b, &r].iter().any(|v| overlap("memory", &a, v)) {
            return true;
        }
        if device {
            let mut all = s;
            all.extend(select(&b, |x| x >= 128.0));
            if mismatch("memory", &select(&a, |x| x >= 128.0), &all) {
                return true;
            }
        }
    }
    if laptop && mismatch("memory", &select(&a, |x| (2.0..=128.0).contains(&x)), &r) {
        return true;
    }
    if b.is_empty() {
        return false;
    }
    let common = |low| {
        select(&b, |x| {
            [
                64., 128., 256., 512., 1000., 1024., 2000., 2048., 4000., 4096.,
            ]
            .iter()
            .any(|&v| (if low { v <= 2048. } else { v >= 128. }) && close("storage", x, v))
        })
    };
    if (device || q.has("teclast"))
        && mismatch(
            "storage",
            &select(&q.vals("storage"), |x| x >= 64.),
            &common(false),
        )
    {
        return true;
    }
    if a.is_empty() {
        return false;
    }
    if q.any(&[
        "ssd",
        "hdd",
        "ram",
        "ddr",
        "microsd",
        "rtx",
        "geforce",
        "macbook",
        "видеокарт",
        "накопител",
        "диск",
        "карта памяти",
    ]) && !overlap("memory", &a, &b)
        && !(q.has("macbook")
            && a.iter().all(|x| (2.0..=128.0).contains(x))
            && overlap("memory", &a, &r))
    {
        return true;
    }
    q.any(&[
        "смартфон",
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
    ]) && mismatch(
        "memory",
        &select(&a, |x| (64.0..=2048.0).contains(&x)),
        &common(true),
    )
}

pub fn measure(q: &Facts, t: &Facts) -> bool {
    if q.measures.is_empty() || t.measures.is_empty() {
        return false;
    }
    let either = |w: &[&str]| q.any(w) || t.any(w);
    for k in q.measures.keys().map(String::as_str) {
        if k == "memory" || !t.measures.contains_key(k) && k != "diagonal" {
            continue;
        }
        let a = q.vals(k);
        let mut b = t.vals(k);
        if a.is_empty() || b.is_empty() && k != "diagonal" {
            continue;
        }
        match k {
            "battery_mah"
                if !either(&[
                    "аккумулятор",
                    "power bank",
                    "повербанк",
                    "портативное заряд",
                ]) =>
            {
                continue
            }
            "length" => {
                if (either(&["сантоку"]) || either(&["нож"]) && either(&["лезви"]))
                    && !overlap(k, &a, &b)
                {
                    return true;
                }
                if !q.any(&[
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
                ]) {
                    continue;
                }
                b.extend(t.dimensions.iter().flatten().map(|x| x * 10.0));
                if mismatch(k, &select(&a, |x| x >= 1000.), &select(&b, |x| x >= 1000.)) {
                    return true;
                }
            }
            "frequency" if !q.any(&["монитор", "телевизор"]) => continue,
            "battery_ah" if q.has("аккумулятор для") || in_range(q, &b, true) => {
                continue
            }
            "vram" => {
                if overlap(k, &a, &t.vals("memory")) {
                    continue;
                }
                if mismatch(k, &q.f.vram, &t.f.vram) {
                    return true;
                }
                if either(&["playstation", "ps5", "приставка"])
                    && overlap(k, &a, &t.vals("storage"))
                {
                    continue;
                }
            }
            "ram"
                if q.same_phone(t)
                    && either(&["flip"])
                    && overlap("storage", &q.vals("storage"), &t.vals("storage")) =>
            {
                continue
            }
            "storage" => {
                let (x, y) = (select(&a, |x| x >= 128.), select(&b, |x| x >= 128.));
                if q.same_phone(t)
                    && a.len() > 1
                    && b.len() > 1
                    && !x.is_empty()
                    && x.iter().all(|v| {
                        v.round_ties_even() == 1024.
                            || y.iter().any(|w| v.round_ties_even() == w.round_ties_even())
                    })
                {
                    continue;
                }
                if mismatch(k, &x, &y) {
                    return true;
                }
            }
            "volume" | "weight" => {
                if overlap(k, &a, &b)
                    || t.f
                        .counts
                        .iter()
                        .any(|&n| n > 1 && b.iter().any(|v| overlap(k, &a, &[v * n as f64])))
                {
                    continue;
                }
                if k == "weight" {
                    if weight_ok(q, t, &a, &b) {
                        continue;
                    }
                } else if in_range(q, &b, false)
                    || ((q.has("холодильник") && q.has("от")
                        || rx!(r"\bпечь\b|свч|микроволнов").is_match(&q.text))
                        && a.iter().any(|x| b.iter().any(|y| y >= x)))
                    || (!q.has("масло")
                        && q.codes.iter().any(|c| present(c, t))
                        && !q.measures[k].iter().any(|m| m.context == "oil_tail"))
                {
                    continue;
                }
            }
            "diagonal" => {
                if q.has("телевизор") {
                    b.extend(&t.f.extra_diag)
                }
                if b.is_empty()
                    || q.same_phone(t)
                    || q.has("macbook") && t.laptop() && !differing(&a, &b, 18.)
                {
                    continue;
                }
            }
            "ram" | "battery_ah" | "battery_mah" | "frequency" | "den" | "percent" | "power"
            | "voltage" | "current" | "dose_mg" | "rpm" | "density" | "temperature" => {}
            _ => continue,
        }
        if !overlap(k, &a, &b) {
            return true;
        }
    }
    (q.measures.contains_key("memory") || t.measures.contains_key("memory")) && memory(q, t)
}
