//! Model identifiers are normalized to ASCII before entering this module.
//! Keep prefix comparisons directional. A shorter query can name a whole family.
use super::*;

fn parts(c: &str) -> (&str, String) {
    let n = c.bytes().take_while(u8::is_ascii_lowercase).count();
    if n == 0 {
        ("", c.to_owned())
    } else {
        (
            &c[..n],
            c[n..].chars().filter(char::is_ascii_digit).collect(),
        )
    }
}

fn same_start(a: &str, b: &str, n: usize) -> bool {
    a.len() >= n && b.starts_with(&a[..n])
}

fn letter_digit(c: &str) -> bool {
    c.bytes().any(|b| b.is_ascii_lowercase()) && c.bytes().any(|b| b.is_ascii_digit())
}

fn unit(c: &str) -> bool {
    rx!(r"^\d+(?:gb|tb|mah|hz|mm|cm|kw|w|ml|l)$").is_match(c)
}

fn year(c: &str) -> bool {
    c.len() == 4 && digits(c) && ("1990"..="2035").contains(&c)
}

fn alike(x: &str, y: &str) -> bool {
    x == y || x.replace("c00ker", "c00k") == y.replace("c00ker", "c00k")
}

fn common(q: &Facts, t: &Facts) -> bool {
    q.codes.iter().any(|x| t.codes.iter().any(|y| alike(x, y)))
}

pub fn present(c: &str, t: &Facts) -> bool {
    if t.compact.contains(c) || c.contains('0') && t.compact.contains(&c.replace('0', "o")) {
        return true;
    }
    let transposed = rx!(r"^([a-z]{3,})(\d{4,})$");
    let snow = rx!(r"^([a-z]{1,4}\d{2,4})l[bp]$");
    t.codes.iter().any(|s| {
        if c.len().min(s.len()) >= 2 && (s.contains(c) || c.contains(s)) {
            return true;
        }
        if let (Some(a), Some(b)) = (transposed.captures(c), transposed.captures(s)) {
            if a[2] == b[2] && a[1].len() == b[1].len() {
                let mut p = a[1].as_bytes().to_vec();
                for i in 1..p.len() {
                    p.swap(i - 1, i);
                    if p == b[1].as_bytes() {
                        return true;
                    }
                    p.swap(i - 1, i)
                }
            }
        }
        matches!((first(snow,c),first(snow,s)),(Some(x),Some(y)) if x==y)
    })
}

fn tenda(q: &Facts, t: &Facts) -> bool {
    let r = rx!(r"^tem(\d{4})[a-z]");
    both(q, t, "tenda")
        && q.codes
            .iter()
            .any(|a| first(r, a).is_some_and(|v| t.codes.iter().any(|b| first(r, b) == Some(v))))
}

fn brands_ok(q: &Facts, t: &Facts, d: &Tables) -> bool {
    let (a, b) = (&q.f.brands, &t.f.brands);
    !a.is_empty()
        && !b.is_empty()
        && (!a.is_disjoint(b)
            || d.groups
                .iter()
                .any(|g| !a.is_disjoint(g) && !b.is_disjoint(g)))
}

pub fn brand(q: &Facts, t: &Facts, d: &Tables) -> bool {
    let (a, b) = (&q.f.brands, &t.f.brands);
    if a.is_empty()
        || b.is_empty()
        || brands_ok(q, t, d)
        || a.contains("macbook") && b.contains("apple") && t.any(&["ноутбук", "laptop", "macos"])
        || a.contains("apple")
            && b.contains("macbook")
            && q.any(&["m1", "m2", "m3", "m4", "m5", "ram"])
        || q.f.series.iter().any(|(n, _)| n == "buds")
            && q.f.series.iter().any(|v| t.f.series.contains(v))
    {
        return false;
    }
    !q.codes.is_empty()
        || !t.codes.is_empty()
        || q.text
            .bytes()
            .chain(t.text.bytes())
            .any(|c| c.is_ascii_digit())
}

pub fn generic(q: &Facts, t: &Facts, d: &Tables) -> bool {
    if q.codes.is_empty()
        || t.codes.is_empty()
        || tenda(q, t)
        || playstation(q, t)
        || q.codes.union(&t.codes).any(|s| s.contains('x')) && common_dims(q, t)
        || rx!(r"\d+(?:x\d+(?:[.,]\d+)?){1,3}")
            .find_iter(&q.text)
            .any(|m| t.has(m.as_str()))
    {
        return false;
    }
    let either = |w: &[&str]| q.any(w) || t.any(w);
    if either(&["монитор"]) {
        let sku = |s: &&String| rx!(r"^c\d{2}[a-z0-9]{3,}rg$").is_match(s);
        if q.codes.iter().any(|x| sku(&x))
            && t.codes.iter().any(|x| sku(&x))
            && !q.codes.intersection(&t.codes).any(|x| sku(&x))
        {
            return true;
        }
        if !q.codes.iter().any(|x| present(x, t))
            && q.codes.iter().any(|x| {
                let (a, b) = parts(x);
                t.codes.iter().any(|y| {
                    let (c, e) = parts(y);
                    !b.is_empty() && b == e && a.len() >= 2 && c.len() >= 2 && a != c
                })
            })
        {
            return true;
        }
    }
    let ok = |k: &str| compatible_values(q, t, k, k);
    if common(q, t)
        || either(&["телевизор", "tv"])
            && overlap("diagonal", &q.vals("diagonal"), &t.vals("diagonal"))
        || q.has("аккумулятор для")
        || both(q, t, "ddr") && ok("ram") && ok("frequency") && ok("voltage")
        || q.f.phones.get(1).is_some_and(Option::is_some)
            && q.f.phones.get(1) == t.f.phones.get(1)
            && ok("ram")
            && ok("storage")
        || either(&["картридж"]) && q.codes.iter().any(|x| x.len() >= 5 && present(x, t))
    {
        return false;
    }
    let sig = |s: &str| {
        s.len() >= 4
            && !unit(s)
            && !year(s)
            && !rx!(r"^(?:ddr[345]\w*|gddr\d|cl\d{1,2}|[1-8]x\d{1,3}|\d{1,4}(?:gb|tb)|(?:tv|monitor|laptop|notebook|tablet)?\d+(?:in|inch(?:es)?|zoll|pulgadas|cal[iae]))$")
                .is_match(s)
            && (letter_digit(s) || digits(s))
    };
    if (q.tokens.iter().filter(|s| !d.stop.contains(*s)).count() <= 2
        || q.codes.contains(&q.compact) && sig(&q.compact))
        && q.codes.iter().any(|s| sig(s))
        && t.codes.iter().any(|s| sig(s))
        && !q.codes.iter().any(|s| sig(s) && present(s, t))
    {
        return true;
    }
    for x in &q.codes {
        if present(x, t) {
            continue;
        }
        let (a, b) = parts(x);
        for y in &t.codes {
            if a.is_empty() || b.is_empty() {
                if digits(x)
                    && digits(y)
                    && x.len() >= 5
                    && x.len() == y.len()
                    && same_start(x, y, 3)
                    && x != y
                    && !(x.len() == 8 && &x[4..] <= "2035" && &y[4..] <= "2035")
                {
                    return true;
                }
                continue;
            }
            let (c, e) = parts(y);
            if c.is_empty() || e.is_empty() {
                if b.len() >= 5 && e.len() >= 5 && same_start(&b, &e, 3) {
                    return true;
                }
                continue;
            }
            if a != c && !same_start(a, c, 2) {
                continue;
            }
            if b != e {
                if x.len() <= 5 && q.codes.iter().any(|v| v.len() >= 4 && present(v, t))
                    || matches!(a, "m" | "a" | "s")
                {
                    continue;
                }
                return true;
            }
            if a == c && x != y && x.len() >= 5 && y.len() >= 5 {
                return true;
            }
        }
    }
    false
}

pub fn known(q: &Facts, t: &Facts, d: &Tables) -> bool {
    let shared = |s: &str| d.known.contains(s) && q.token(s) && t.token(s);
    if q.codes.is_empty()
        || t.codes.is_empty()
        || !q.codes.is_disjoint(&t.codes)
        || !q.tokens.iter().any(|s| shared(s))
        || q.codes.iter().any(|x| x.len() >= 3 && present(x, t))
            && !((shared("kugoo") || shared("kugo")) && t.codes.contains("v4"))
    {
        return false;
    }
    let model = |s: &str| (2..=12).contains(&s.len()) && letter_digit(s) && !unit(s);
    q.codes.iter().filter(|x| model(x)).any(|x| {
        let (a, b) = parts(x);
        t.codes.iter().filter(|y| model(y)).any(|y| {
            let (c, e) = parts(y);
            !b.is_empty()
                && !e.is_empty()
                && (same_start(a, c, 1) && b != e
                    || x.len() <= 4 && y.len() <= 5 && (!a.is_empty() && !c.is_empty() || b != e))
        })
    })
}

fn significant(c: &str) -> bool {
    if c.len() < 3
        || matches!(
            c,
            "ddr3" | "ddr4" | "ddr5" | "ram16" | "ram32" | "ssd512" | "ssd500"
        )
        || year(c)
        || rx!(r"^[a-z]+\d{1,2}k$").is_match(c)
        || c.contains('x')
        || ["2024", "2025", "2026"].iter().any(|s| c.ends_with(s))
    {
        return false;
    }
    if rx!(r"^(?:iphone|redmi|poco|honor|vivo|realme|xiaomi|iq00)").is_match(c)
        && matches!(
            rx!(r"\d+")
                .find_iter(c)
                .last()
                .and_then(|m| m.as_str().parse::<u32>().ok()),
            Some(128 | 256 | 512 | 1024 | 2048)
        )
    {
        return false;
    }
    digits(c) || letter_digit(c)
}

fn size_range(x: &str, y: &str) -> Option<bool> {
    let get = |s: &str, r: &Regex| {
        r.captures_iter(s)
            .find(|c| {
                let m = c.get(0).unwrap();
                let digit = |v: char| v.is_ascii_digit();
                !s[..m.start()].ends_with(digit) && !s[m.end()..].starts_with(digit)
            })
            .map(|c| {
                c.iter()
                    .skip(1)
                    .flatten()
                    .map(|m| num(m.as_str()))
                    .collect::<Vec<_>>()
            })
    };
    let a = get(x, rx!(r"(\d{2})\s*[-/]\s*(1\d{2})"))?;
    let b = get(
        y,
        rx!(r"(\d{2})\s*-\s*(\d{2})\s*/\s*(1\d{2})\s*-\s*(1\d{2})"),
    )?;
    Some(!(b[0]..=b[1]).contains(&a[0]) || !(b[2]..=b[3]).contains(&a[1]))
}

pub fn shared(q: &Facts, t: &Facts, d: &Tables) -> bool {
    if q.codes.is_empty()
        || t.codes.is_empty()
        || !q
            .tokens
            .iter()
            .any(|s| s.chars().count() >= 3 && !digits(s) && !d.stop.contains(s) && t.token(s))
    {
        return false;
    }
    let either = |w: &[&str]| q.any(w) || t.any(w);
    let usb = rx!(r"\b\d+\s+в\s+1\b");
    if common(q, t)
        || q.same_phone(t)
        || [q, t]
            .iter()
            .all(|p| p.token("usb") && usb.is_match(&p.text))
        || format!("{} {}", q.text, t.text).contains("mac mini")
            && q.codes.contains("m4")
            && t.codes.contains("m4")
        || either(&["сомат", "somat"]) && either(&["100"])
    {
        return false;
    }
    if t.any(&["куртк", "одежд", "комбинезон", "костюм", "брюк", "жилет"])
    {
        if let Some(v) = size_range(&q.text, &t.text) {
            return v;
        }
    }
    if !q.f.ranges.is_empty()
        && any(&format!("{}{}", q.text, t.text), &["вешал", "плечик"])
        && q.f
            .ranges
            .iter()
            .any(|(a, b)| t.f.ranges.iter().any(|(c, e)| a.max(c) <= b.min(e)))
    {
        return false;
    }
    if q.codes
        .iter()
        .any(|x| x.len() >= 3 && !unit(x) && present(x, t))
        || (q.token("аквафор") || t.token("аквафор"))
            && q.codes.iter().any(|x| {
                t.codes
                    .iter()
                    .any(|y| y.contains(x) || x.ends_with("k3") && y.contains("k3"))
            })
        || common_dims(q, t)
        || overlap("length", &q.vals("length"), &t.vals("length"))
            && q.codes
                .union(&t.codes)
                .any(|x| rx!(r"\d+(?:mm|cm|m)$").is_match(x))
    {
        return false;
    }
    for x in q.codes.iter().filter(|s| significant(s)) {
        let (a, b) = parts(x);
        for y in t.codes.iter().filter(|s| significant(s)) {
            let (c, e) = parts(y);
            if digits(x) && digits(y) && x.len() == y.len() {
                return true;
            }
            if b.is_empty() || e.is_empty() {
                continue;
            }
            if b != e {
                if a.is_empty()
                    && c.is_empty()
                    && b.len() == e.len()
                    && b.len() >= 4
                    && same_start(&b, &e, 2)
                    || b.len() >= 5 && e.len() >= 5 && same_start(&b, &e, 3)
                    || same_start(a, c, 1)
                    || x.len() >= 5
                        && y.len() >= 5
                        && (same_start(x, y, 2) || x.ends_with(&y[y.len() - 2..]))
                {
                    return true;
                }
            } else if !a.is_empty() && !c.is_empty() && a != c && x.len() <= 6 && y.len() <= 8 {
                return true;
            }
        }
    }
    false
}

fn compatible_code(x: &str, y: &str, a4: bool) -> bool {
    if alike(x, y)
        || rx!(r"^[a-z]{1,5}\d{1,4}$").is_match(x)
            && y.strip_prefix(x)
                .is_some_and(|s| s.starts_with(char::is_alphabetic))
    {
        return true;
    }
    let r = rx!(r"^fb(\d+)(?:c|cs)?$");
    if a4 && first(r, x).is_some() && first(r, x) == first(r, y) {
        return true;
    }
    for (a, b) in [(x, y), (y, x)] {
        if a.len() >= 3
            && matches!(
                b.strip_prefix(a),
                Some("pro" | "pr0" | "plus" | "max" | "mini" | "lite" | "ultra")
            )
            || first(rx!(r"^(?:[2-9]\d|1\d{2})([a-z]\w+)$"), a) == Some(b)
        {
            return true;
        }
    }
    if rx!(r"^[a-z]\d+$").is_match(x)
        && first(rx!(r"^(?:[2-9]\d|1\d{2})([a-z]\d[a-z0-9]*)$"), y)
            .and_then(|v| v.strip_prefix(x))
            .is_some_and(|s| s.starts_with(char::is_alphabetic))
    {
        return true;
    }
    for (a, b) in [(x, y), (y, x)] {
        if a.len() >= 5 {
            if let Some(s) = b.strip_prefix(a) {
                return !s.is_empty() && !digits(s);
            }
        }
    }
    for (a, b) in [(x, y), (y, x)] {
        if a.len() >= 5 {
            if let Some(s) = b.strip_suffix(a) {
                return alpha(s);
            }
        }
    }
    false
}

fn prefix_conflict(x: &str, y: &str) -> Option<bool> {
    let suffix = x.strip_prefix(y).or_else(|| y.strip_prefix(x))?;
    Some(!(alpha(suffix) && suffix.len() <= 4))
}

fn years(s: &str) -> Set {
    rx!(r"\d+")
        .find_iter(s)
        .filter(|m| m.len() == 4)
        .map(|m| m.as_str().to_owned())
        .collect()
}

pub fn same_brand(q: &Facts, t: &Facts, d: &Tables) -> bool {
    if !brands_ok(q, t, d) || !q.f.tv_gen.is_empty() && q.f.tv_gen == t.f.tv_gen {
        return false;
    }
    let both_text = format!("{} {}", q.text, t.text);
    let either = |w: &[&str]| any(&both_text, w);
    if either(&[
        "смартфон",
        "phone",
        "iphone",
        "galaxy",
        "freebuds",
        "airpods",
        "buds",
        "redmi note",
        "realme",
        "oneplus",
        "vivo",
        "iqoo",
        "poco",
        "nothing",
    ]) {
        return false;
    }
    let shared = |s: &str| q.f.brands.contains(s) && t.f.brands.contains(s);
    let electronics = [
        "apple",
        "samsung",
        "xiaomi",
        "redmi",
        "redmibook",
        "huawei",
        "honor",
        "realme",
        "oneplus",
        "vivo",
        "iqoo",
        "nothing",
        "cmf",
    ];
    if q.f
        .brands
        .union(&t.f.brands)
        .any(|s| s == "poco" || electronics.contains(&s.as_str()))
        && !either(&[
            "телевизор",
            "tv",
            "планшет",
            "оператив",
            "память",
            "материн",
            "printer",
            "принтер",
        ])
    {
        return false;
    }
    let (a, b) = (&q.f.models, &t.f.models);
    if either(&["наушник"]) && (a.is_empty() || b.is_empty()) {
        return false;
    }
    let tv = either(&["телевизор", "tv"]);
    let gpu = either(&["видеокарта", "rtx", "geforce", "radeon"]);
    for s in q.codes.intersection(&t.codes) {
        if gpu && digits(s) && s.len() == 4
            || s.len() >= 5
                && letter_digit(s)
                && s.bytes().filter(u8::is_ascii_digit).count() >= 2
                && !unit(s)
                && ![q, t]
                    .iter()
                    .all(|p| p.codes.iter().any(|v| v != s && v.starts_with(s)))
        {
            return false;
        }
    }
    for x in &q.codes {
        for y in &t.codes {
            for (l, s, p) in [(x, y, t), (y, x, q)] {
                if s.len() >= 4
                    && l.strip_suffix(s).is_some_and(alpha)
                    && s.bytes().any(|v| v.is_ascii_digit())
                    || tv && first(rx!(r"^(?:[2-9]\d|1\d{2})([a-z]\d[a-z0-9]{1,3})$"), l) == Some(s)
                {
                    return false;
                }
                let (u, v) = parts(l);
                let (w, z) = parts(s);
                if !u.is_empty()
                    && w.is_empty()
                    && v == z
                    && z.len() >= 4
                    && !p.codes.iter().any(|c| {
                        let (m, n) = parts(c);
                        c != s && !m.is_empty() && n == z && m != u
                    })
                {
                    return false;
                }
            }
        }
    }
    let pad = either(&["планшет", "ipad", "pad "]);
    if playstation(q, t)
        || pad
            && compatible_values(q, t, "storage", "memory")
            && compatible_values(q, t, "memory", "memory")
            && compatible_values(q, t, "diagonal", "diagonal")
            && (!q.codes.is_disjoint(&t.codes)
                || q.measures.contains_key("storage")
                || rx!(r"\bipad\s*\d{1,2}\b").is_match(&q.text)
                    && rx!(r"\bipad\b.{0,16}\b\d{1,2}\b").is_match(&t.text))
    {
        return false;
    }
    let strict = [
        "asus",
        "bambu",
        "boneco",
        "бирюса",
        "prology",
        "beurer",
        "a4tech",
        "bosch",
        "haier",
        "indesit",
        "carver",
        "tcl",
        "delonghi",
        "profipower",
        "tefal",
    ]
    .iter()
    .any(|s| shared(s));
    if !a.is_empty() && b.is_empty() && strict {
        return true;
    }
    if !a.is_empty() && !b.is_empty() {
        if (tv || pad) && !a.is_disjoint(b)
            || gpu
                && a.iter().any(|x| {
                    b.iter().any(|y| {
                        (x.contains(y) || y.contains(x))
                            && rx!(r"\d{4}").is_match(&format!("{x}{y}"))
                    })
                })
            || either(&["mac mini"]) && a.contains("m4") && b.contains("m4")
            || a == b
        {
            return false;
        }
        let mut left: Vec<_> = a.difference(b).collect();
        let mut right: Vec<_> = b.difference(a).collect();
        let appliance = [
            "haier",
            "indesit",
            "bosch",
            "gefest",
            "weissgauff",
            "comfee",
            "бирюса",
        ]
        .iter()
        .any(|s| shared(s))
            && either(&[
                "стиральн",
                "холодиль",
                "морозиль",
                "духов",
                "вароч",
                "микровол",
                "свч",
            ]);
        if !left.is_empty() && !right.is_empty() {
            if tenda(q, t)
                || left.iter().any(|x| {
                    right.iter().any(|y| {
                        compatible_code(x, y, shared("a4tech"))
                            || appliance
                                && rx!(r"^[a-z]{1,4}\d{2,4}$").is_match(y)
                                && x.strip_prefix(y.as_str())
                                    .is_some_and(|s| s.starts_with(char::is_alphabetic))
                    })
                })
            {
                return false;
            }
            if strict || shared("kingston") {
                return true;
            }
        }
        for v in [&mut left, &mut right] {
            if v.iter().any(|s| s.len() >= 6) {
                v.retain(|s| s.len() >= 6)
            }
        }
        if left.len() == 1 && right.len() == 1 {
            return prefix_conflict(left[0], right[0])
                .unwrap_or(left[0].len() >= 5 && right[0].len() >= 5);
        }
        for x in left {
            for y in &right {
                let (u, v) = parts(x);
                let (w, z) = parts(y);
                if !v.is_empty()
                    && !z.is_empty()
                    && (v != z && (u == w || same_start(u, w, 1))
                        || v == z && !u.is_empty() && !w.is_empty() && u != w)
                    || prefix_conflict(x, y) == Some(true)
                {
                    return true;
                }
            }
        }
    }
    let a = years(&q.text);
    let b = years(&t.text);
    !electronics.iter().any(|&s| q.f.brands.contains(s)) && a.len() == 1 && b.len() == 1 && a != b
}
