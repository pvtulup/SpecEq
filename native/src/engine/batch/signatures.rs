use super::*;

// Model codes already exclude stop words and are normalized to ASCII.
pub(super) fn modelish(c: &str) -> bool {
    c.len()<=16&&c.bytes().any(|b|b.is_ascii_lowercase())&&c.bytes().any(|b|b.is_ascii_digit())&&
 !rx!(r"^(?:\d+(?:gb|tb|mah|hz|mm|cm)|3d|[4-6]g|[ir][3579]|m[1-5]|[a-f0-9]{16,}|(?:lp)?ddr[345]\w*|sata\d|nvme|pcie\d|eu\d*|\d{2,3}eu|[1-8]x\d{1,3}|cl\d{1,2}|\d{4,5}m(?:t|ts|hz)?|\d{4,5}[a-z]{1,4}|[a-z]+\d{1,2}k)$").is_match(c)
}

pub(super) fn iphone(s: &str) -> Option<Option<Phone>> {
    if !s.contains("iphone") {
        return Some(None);
    }
    let make = |model: &str, variants| Some(Some(("iphone".into(), model.into(), variants)));
    if rx!(r"\biphone\s+duo\b").is_match(s) {
        return make("duo", vec![]);
    }
    if let Some(model) = first(rx!(r"\biphone\s*(\d{1,2})[eе]\b"), s) {
        return make(model, vec!["e".into()]);
    }
    if let Some(c) = look!(r"\biphone\s*(\d{2})(?=(?:64|128|256|512|1024)\b)")
        .captures(s)
        .ok()?
    {
        return make(&c[1], vec![]);
    }
    let Some(c) = look!(
        r"\biphone\s*(\d{1,2})(?!\d)\s*(e|е|air|plus|pro|про|max|макс|мах)?\s*(max|макс|мах)?"
    )
    .captures(s)
    .ok()?
    else {
        return Some(None);
    };
    let mut variants = Vec::new();
    for m in [c.get(2), c.get(3)].into_iter().flatten() {
        let v = match m.as_str() {
            "e" | "е" if rx!(r"^(?:\s*-?\s*sim\b|u\b)").is_match(head(&s[m.end()..], 6)) => {
                continue
            }
            "е" => "e",
            "про" => "pro",
            "макс" | "мах" => "max",
            other => other,
        };
        variants.push(v.to_owned())
    }
    make(&c[1], variants)
}

pub(super) fn galaxy(s: &str) -> Option<Phone> {
    if !any(s, &["galaxy", "samsung", "sansuang"])
        || s.contains("buds")
        || rx!(r"\btab\b").is_match(s)
    {
        return None;
    }
    let text = rx!(r"\bsansuang\b").replace_all(s, "samsung");
    let s = text.as_ref();
    if !any(s, &["galaxy", "samsung"]) {
        return None;
    }
    if let Some(c) = rx!(r"\bgalaxy\b.{0,20}?\bz\s+f(?:li|il)p\s*(\d+)\s*(fe)?\b").captures(s) {
        return Some((
            "galaxy".into(),
            format!("zflip{}", &c[1]),
            c.get(2)
                .map(|x| x.as_str().to_owned())
                .into_iter()
                .collect(),
        ));
    }
    let c = rx!(r"\bgalaxy\b.{0,18}?\b([asm]\s*-?\s*\d{2})(?:\s*(fe|ultra|plus|\+))?")
        .captures(s)
        .or_else(|| rx!(r"\b([asm]\d{2})(fe|ultra|plus)\b").captures(s))
        .or_else(|| {
            rx!(r"\b(?:galaxy\s*)?([asm]\s*-?\s*\d{2})(?:\s*(fe|ultra|plus|\+))?").captures(s)
        })?;
    Some((
        "galaxy".into(),
        c[1].replace([' ', '-'], ""),
        c.get(2)
            .map(|x| x.as_str().replace('+', "plus"))
            .into_iter()
            .collect(),
    ))
}

impl Batch {
    pub(super) fn signatures(&self, s: &str) -> Option<Series> {
        let mut out = Vec::new();
        for i in self.filter.get().matches(s) {
            let (name, r) = self.series.get(i)?;
            let r = r.get()?;
            let mut key = name.as_str();
            for m in r.captures_iter(s) {
                let c = m.ok()?;
                let mut v: Vec<String> = (1..c.len())
                    .map(|i| c.get(i).map_or("", |x| x.as_str()).to_owned())
                    .collect();
                if !v.iter().any(|s| !s.is_empty()) {
                    continue;
                }
                let tail = &s[c.get(0)?.end()..];
                match key {
                    "bambu_printer" => {
                        v[0] = v[0].replace(' ', "").replace('а', "a");
                        v[1..].sort();
                        v.dedup();
                        v.retain(|s| !s.is_empty())
                    }
                    "cybex_priam" => {
                        v[0] = match v[0].as_str() {
                            "iv" => "4",
                            "v" => "5",
                            s => s,
                        }
                        .to_owned()
                    }
                    "playstation" if v[1] == "про" => v[1] = "pro".into(),
                    "samsung_tab" if v[1] == "+" => v[1] = "plus".into(),
                    "pms" | "jbl_tune" => v[0] = v[0].replace(' ', ""),
                    "watch_reordered" => {
                        key = "watch";
                        v = vec![v[1].clone(), String::new(), v[0].clone()]
                    }
                    "airpods" if v[0] == "pro" && v[1].is_empty() => {
                        if let Some(g) = first(
                            rx!(
                                r"\b([234])(?:st|nd|rd|th|(?:\s*-\s*го))?\s*(?:gen|generation|покол)"
                            ),
                            head(tail, 80),
                        ) {
                            v[1] = g.into()
                        }
                    }
                    _ => {}
                }
                if key == "watch" && v[0] == "se" && v.len() > 2 && v[2].is_empty() {
                    if let Some(g) =
                        first(rx!(r"\b(?:gen(?:eration)?\s*)?([234])\b"), head(tail, 48))
                    {
                        v[2] = g.into()
                    }
                }
                out.push((key.to_owned(), v))
            }
        }
        if out.len() > 1 {
            let mut remove = Vec::new();
            for (i, (k, v)) in out.iter().enumerate() {
                if out.iter().any(|(n, u)| {
                    n == k
                        && match n.as_str() {
                            "matepad" => {
                                v.len() > 1
                                    && u.len() > 1
                                    && v[1].is_empty()
                                    && alpha(&u[1])
                                    && v[0].replace(',', ".") == u[0].replace(',', ".")
                            }
                            "watch" => {
                                v.len() > 2
                                    && u.len() > 2
                                    && v[0].is_empty()
                                    && v[1].is_empty()
                                    && !u[0].is_empty()
                                    && !u[2].is_empty()
                                    && v[2] == u[2]
                            }
                            "playstation" => v[0] == u[0] && v[1].is_empty() && !u[1].is_empty(),
                            _ => false,
                        }
                }) {
                    remove.push(i)
                }
            }
            for i in remove.into_iter().rev() {
                out.remove(i);
            }
        }
        Some(out)
    }
}
