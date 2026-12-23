use super::*;

pub fn sim(q: &Facts, t: &Facts) -> bool {
    if q.sim == "unknown" || t.sim == "unknown" || q.sim == t.sim {
        return false;
    }
    if let Some((_, n, v)) = q.f.phones.first().and_then(Option::as_ref) {
        if q.f.phones.first() == t.f.phones.first()
            && ((n == "14" && v == &["plus"]) || (n == "16" && v == &["e"]))
        {
            return false;
        }
    }
    q.sim == "esim_only" && t.sim == "mixed" || matches!(q.sim.as_str(), "mixed" | "physical_dual")
}

fn implicit(tables: &Tables, key: &Phone, v: &[String]) -> bool {
    tables.variants.get(key).is_some_and(|s| s.contains(v))
}

pub fn phone(q: &Facts, t: &Facts, tables: &Tables) -> bool {
    for (i, (a, b)) in q.f.phones.iter().zip(&t.f.phones).enumerate() {
        if i == 0 && q.any(&["заряд", "блок"]) && q.has("для iphone") {
            continue;
        }
        let (Some(key @ (name, x, u)), Some((other, y, v))) = (a, b) else {
            continue;
        };
        if name != other {
            continue;
        }
        if x != y {
            if name == "poco" && digits(x) && y.strip_prefix(['f', 'm', 'x']) == Some(x) && u == v {
                continue;
            }
            return true;
        }
        if u == v || implicit(tables, key, v) {
            continue;
        }
        if name == "iphone"
            && q.sim == "esim_only"
            && matches!(t.sim.as_str(), "esim" | "esim_only")
            && v.iter().any(|s| s == "max")
            && v.iter().all(|s| s == "max" || u.contains(s))
            && u.iter().all(|s| v.contains(s))
        {
            continue;
        }
        if matches!(
            name.as_str(),
            "poco"
                | "redmi"
                | "realme"
                | "realme_gt"
                | "oneplus"
                | "honor"
                | "honor_magic"
                | "vivo"
                | "iqoo"
                | "nothing"
                | "cmf"
                | "iphone"
                | "galaxy"
                | "pixel"
        ) {
            return true;
        }
    }
    false
}

fn matepad(v: &[String]) -> (String, &str) {
    let mut main = v[0].replace(',', ".");
    if let Some(x) = v.get(1).filter(|s| *s != "x") {
        if digits(x) && !main.contains('.') {
            main.push('.');
            main.push_str(x)
        } else if alpha(x) {
            return (main, x);
        }
    }
    (main, "")
}

fn compatible(name: &str, a: &[String], b: &[String], tables: &Tables) -> bool {
    let (x, y) = (&a[0], &b[0]);
    let rest = |s: &[String]| {
        s.iter()
            .skip(1)
            .filter(|x| !x.is_empty())
            .cloned()
            .collect::<Vec<_>>()
    };
    if x == y && implicit(tables, &(name.to_owned(), x.clone(), rest(a)), &rest(b)) {
        return true;
    }
    let get = |v: &[String], i: usize| v.get(i).cloned().unwrap_or_default();
    let (u, v) = (get(a, 1), get(b, 1));
    match name {
        "ryzen" => digits(x) && x.starts_with('9') && y.strip_suffix('x') == Some(x),
        "radeon" => x == y && (u.is_empty() || u == v),
        "playstation" => x == y && u.is_empty() && v == "slim",
        "lg_ga" => x == y && u.is_empty(),
        "watch" => {
            x == "se"
                && x == y
                && [a, b]
                    .iter()
                    .all(|s| matches!(get(s, 2).as_str(), "" | "2" | "2024"))
        }
        "macbook" => {
            (x == y || x.is_empty() || y.is_empty())
                && (u.is_empty() || v.is_empty() || (num(&u) - num(&v)).abs() <= 0.75)
        }
        _ => false,
    }
}

pub fn series(q: &Facts, t: &Facts, tables: &Tables) -> bool {
    q.f.series.iter().any(|(name, a)| {
        let same = t.f.series.iter().filter(|(n, _)| n == name).map(|(_, b)| b);
        if name == "matepad" {
            return same.clone().next().is_some()
                && !same.clone().any(|b| matepad(a) == matepad(b));
        }
        !same.clone().any(|b| a == b) && same.into_iter().any(|b| !compatible(name, a, b, tables))
    })
}

pub fn playstation(q: &Facts, t: &Facts) -> bool {
    let r = rx!(r"\b(?:play\s*station|playstation|ps|пс)\s*-?\s*\d");
    r.is_match(&q.text)
        && r.is_match(&t.text)
        && q.f.series.iter().any(|(name, a)| {
            name == "playstation"
                && t.f.series.iter().any(|(n, b)| {
                    n == name && a[0] == b[0] && (a[1] == b[1] || a[1].is_empty() && b[1] == "slim")
                })
        })
}

pub fn paper(q: &Facts, t: &Facts) -> bool {
    q.has("туалетн")
        && q.has("бумаг")
        && !q.f.layers.is_empty()
        && !q.f.layers.iter().any(|n| t.f.layers.contains(n))
        || [q, t]
            .iter()
            .any(|p| p.any(&["бумага", "лист", "принтер", "cartblank"]))
            && (disjoint(&q.f.formats, &t.f.formats) || disjoint(&q.f.sheets, &t.f.sheets))
}

pub fn suffix(q: &Facts, t: &Facts) -> bool {
    q.f.suffix.iter().any(|c| {
        let full = format!("{c}se");
        !t.f.suffix.contains(c)
            && !q.codes.union(&t.codes).any(|s| s.ends_with(&full))
            && !t.compact.contains(&full)
            && (t.codes.contains(c) || t.compact.contains(c))
    })
}

pub fn indices(s: &str) -> Vec<&str> {
    rx!(r"\d{2,3}[a-z]\b")
        .find_iter(s)
        .filter(|m| !s[..m.start()].ends_with(|c: char| c.is_ascii_digit()))
        .map(|m| m.as_str())
        .collect()
}

pub fn tire(q: &Facts, t: &Facts) -> bool {
    let exact = [q, t].iter().all(|p| p.tires.iter().any(|v| v.2 != 0));
    !q.tires.is_empty()
        && !t.tires.is_empty()
        && !q.tires.iter().any(|(w, h, r)| {
            t.tires.iter().any(|(a, b, c)| {
                w == a
                    && h == b
                    && if exact {
                        r == c && *r != 0
                    } else {
                        r == c || *r == 0 || *c == 0
                    }
            })
        })
}
