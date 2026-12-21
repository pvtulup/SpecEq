use super::*;

fn missing(a: &[f64], b: &[f64]) -> bool {
    a.len() >= 2 && b.len() >= 2 && a.iter().any(|&v| !overlap("length", &[v], b))
}

pub fn context_dimension(q: &Facts, t: &Facts) -> bool {
    let lengths = |p: &Facts| {
        let mut a = p.vals("length");
        a.extend(p.dimensions.iter().flatten().map(|x| x * 10.));
        a.retain(|v| (40.0..=5000.).contains(v));
        a
    };
    if q.has("кофр") {
        let (mut a, mut b) = (q.vals("length"), t.vals("length"));
        if a.len() >= 3 && b.len() >= 3 {
            a.sort_by(f64::total_cmp);
            b.sort_by(f64::total_cmp);
            return (0..3).any(|i| !close("length", a[i], b[i]));
        }
    }
    missing(&lengths(q), &lengths(t))
}

pub fn wiper(q: &Facts, t: &Facts) -> bool {
    let vals = |p: &Facts| {
        let mut a = p.vals("length");
        a.retain(|v| (250.0..=900.).contains(v));
        a.sort_by(f64::total_cmp);
        a.dedup();
        a
    };
    missing(&vals(q), &vals(t))
}

pub fn diameters(p: &Facts) -> Vec<f64> {
    p.measures
        .get("length")
        .into_iter()
        .flatten()
        .filter(|m| m.context.is_empty())
        .map(|m| m.value)
        .collect()
}

pub fn furniture(q: &Facts, t: &Facts) -> bool {
    let lengths = |p: &Facts| {
        let mut a = p.vals("length");
        a.retain(|x| (100.0..=4000.).contains(x));
        a
    };
    let a = lengths(q);
    let mut b = lengths(t);
    b.extend(t.dimensions.iter().flatten().map(|v| v * 10.0));
    !a.is_empty() && !b.is_empty() && !overlap("length", &a, &b)
}

pub fn explicit_weight(q: &Facts, t: &Facts) -> bool {
    let (a, b) = (&q.f.weights, &t.f.weights);
    if q.has("воблер") {
        differing(a, b, 0.2)
    } else {
        !a.is_empty() && !b.is_empty() && !weight_ok(q, t, a, b)
    }
}

fn letter(c: char) -> bool {
    matches!(c,'a'..='z'|'а'..='я')
}

fn before(s: &str, c: &regex::Captures) -> bool {
    !s[..c.get(0).unwrap().start()].ends_with(|v: char| v.is_ascii_digit())
}

pub fn thread(q: &str, t: &str) -> bool {
    fn threads<'a>(s: &'a str, r: &Regex) -> Vec<&'a str> {
        r.captures_iter(s)
            .filter(|c| before(s, c))
            .map(|c| c.get(1).unwrap().as_str())
            .collect()
    }
    disjoint(
        &threads(q, rx!(r#"(\d/\d|\d)\s*(?:"|дюйм)?"#)),
        &threads(t, rx!(r#"(\d/\d|\d)\s*(?:"|дюйм)"#)),
    )
}

pub fn pack(q: &Facts, t: &Facts) -> bool {
    let (a, b) = (&q.f.counts, &t.f.counts);
    let either = |w: &[&str]| q.any(w) || t.any(w);
    if !a.is_empty()
        && either(&["салфет"])
        && numbers(
            rx!(r"(\d{1,3})\s*(?:лист(?:ов|а)?|л\b|\+\s*\d{1,3}\s*шт)"),
            &t.text,
        )
        .iter()
        .any(|n| a.contains(n))
    {
        return false;
    }
    if disjoint(a, b)
        && either(&[
            "салфет",
            "полотен",
            "паста",
            "president",
            "таблет",
            "капсул",
            "ванил",
            "струч",
            "линз",
            "acuvue",
            "каша",
            "gipopo",
        ])
    {
        return b.iter().max() < a.iter().max();
    }
    if (disjoint(a, b) || b.is_empty() && a.iter().any(|&x| x > 1))
        && (either(&["жеватель", "резинка", "dirol"])
            || either(&["преобразователь", "конвертер", "dc-dc", "arduino"])
                && !either(&["аквафор", "картридж", "фильтр"]))
    {
        return true;
    }
    if !q.any(&["паста", "president"]) {
        return false;
    }
    let mult: Vec<u32> = rx!(r"[xх]\s*(\d{1,3})\s*(?:шт|штук)?\b")
        .captures_iter(&q.text)
        .filter(|c| !q.text[..c.get(0).unwrap().start()].ends_with(letter))
        .filter_map(|c| c[1].parse().ok())
        .collect();
    disjoint(&mult, if b.is_empty() { &[1] } else { b })
}

fn counts(s: &str, r: &Regex, skip_omega: bool) -> Vec<u32> {
    r.captures_iter(s)
        .filter(|c| {
            let m = c.get(0).unwrap();
            before(s, c)
                && !s[m.end()..].starts_with(letter)
                && !(skip_omega && rx!(r"\b(?:омега|omega)\s*$").is_match(&s[..m.start()]))
        })
        .filter_map(|c| c[1].parse().ok())
        .collect()
}

pub fn count(q: &Facts, t: &Facts) -> bool {
    let (x, y) = (q.text.as_str(), t.text.as_str());
    let diff = |r: &Regex| {
        let a = counts(x, r, false);
        !a.is_empty() && disjoint(&a, &counts(y, r, false))
    };
    let pieces = rx!(r"(\d{1,3})\s*(?:штук|шт)");
    let one = |s: &str| {
        rx!(r"(\d{1,2})\s*-?\s*(?:в|in)\s*-?\s*1")
            .captures_iter(s)
            .filter(|c| {
                before(s, c)
                    && !s[c.get(0).unwrap().end()..].starts_with(|v: char| v.is_ascii_digit())
            })
            .filter_map(|c| c[1].parse::<u32>().ok())
            .collect::<Vec<_>>()
    };
    if disjoint(&one(x), &one(y))
        || diff(rx!(r"(\d{1,3})\s*(?:день|дня|дней|days?)"))
        || q.any(&["smartbar", "батончик"]) && diff(pieces)
        || q.has("туалетн")
            && q.has("бумаг")
            && diff(rx!(r"(\d{1,3})\s*(?:рулон(?:ов|а|ы)?|штук(?:а|и)?|шт)"))
    {
        return true;
    }
    if both(q, t, "лезви") {
        let blades = |s: &str| {
            rx!(r"(\d{1,2})\b(.{0,48}?лезви)")
                .captures_iter(s)
                .filter(|c| before(s, c) && !c[2].contains("шт"))
                .filter_map(|c| c[1].parse::<u32>().ok())
                .collect::<Vec<_>>()
        };
        if disjoint(&blades(x), &blades(y)) {
            return true;
        }
    }
    if q.has("ветмедин") && diff(rx!(r"(\d{1,3})\s*(?:штук|шт|табл\w*|капсул\w*)"))
    {
        return true;
    }
    let ml = rx!(r"\b\d+\s*x\s*\d+\s*мл");
    if q.has("роликовый дезодорант") && ml.is_match(x) && !ml.is_match(y) && !t.has("набор")
    {
        return true;
    }
    if rx!(r"дезодорант|\bакс\b|\baxe\b").is_match(x)
        && rx!(r"\b\d+\s*[x*]\s*\d+\s*(?:мл|ml)?\b").is_match(x)
    {
        let r = rx!(r"\b(\d+)\s*[x*]\s*\d+\b");
        if r.find_iter(x)
            .any(|a| r.find_iter(y).any(|b| a.as_str() == b.as_str()))
        {
            return false;
        }
        if let Some(v) = first(r, x) {
            if !counts(y, pieces, false).contains(&v.parse().unwrap_or(u32::MAX)) {
                return true;
            }
        }
    }
    if q.any(&["чипс", "нори"])
        && q.measures.contains_key("weight")
        && !counts(y, pieces, false).is_empty()
        || q.any(&["чай", "пакет"])
            && t.measures.contains_key("weight")
            && !counts(x, pieces, false).is_empty()
            && counts(y, rx!(r"(\d{1,3})\s*(?:пак\w*|штук|шт)"), false).is_empty()
    {
        return true;
    }
    for (stem, r) in [
        ("предм", rx!(r"(\d{1,3})\s*предм\w*")),
        ("перс", rx!(r"(\d{1,3})\s*перс\w*")),
        ("капсул", rx!(r"(\d{1,3})\s*капсул\w*")),
        ("лезви", rx!(r"(\d{1,3})\s*лезви\w*")),
        ("рулон", rx!(r"(\d{1,3})\s*рулон\w*")),
        ("табл", rx!(r"(\d{1,3})\s*табл\w*")),
        ("ящик", rx!(r"(\d{1,3})\s*ящик\w*")),
    ] {
        if q.has(stem) && disjoint(&counts(x, r, stem == "капсул"), &counts(y, r, false)) {
            return true;
        }
    }
    false
}
