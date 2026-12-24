use super::*;

impl Batch {
    fn resolve(&self, unit: &str) -> Option<&(String, String, u64)> {
        let units = &self.scanner.get().units;
        units.get(unit).or_else(|| units.get(&unit.to_lowercase()))
    }

    fn compound(&self, raw: &str, specs: &mut Vec<Spec>) -> Option<Vec<Reading>> {
        let mut rest = raw.to_owned();
        for cap in self.patterns["constraint"].get()?.captures_iter(raw) {
            let c = cap.ok()?;
            let span = c.get(0)?;
            let unit = c.name("unit")?.as_str();
            let (kind, label, factor) = self.resolve(unit)?;
            let first = self.resolve(c.name("first_unit").map_or(unit, |m| m.as_str()))?;
            if first.0 != *kind {
                continue;
            }
            let mut k = kind.as_str();
            let before = &raw[..span.start()];
            if k == "storage"
                && (rx!(r"(?i)\b(?:ram|озу)\s*:?\s*$").is_match(before)
                    || rx!(r"(?i)^\s*(?:ram|озу)\b").is_match(&raw[span.end()..]))
            {
                k = "ram"
            }
            let hi = scale(c.name("upper")?.as_str(), *factor)?;
            let mut add = |v, op: &str| {
                specs.push((k.into(), v, label.clone(), span.as_str().into(), op.into()))
            };
            if let Some(lower) = c.name("lower") {
                let lo = scale(lower.as_str(), first.2)?;
                let either = c.name("any").is_some();
                if matches!(k, "storage" | "ram")
                    && c.name("from").is_none()
                    && c.name("first_unit").is_none()
                    && !either
                    && decimal_key(&lo) > decimal_key(&hi)
                    && !before.trim().is_empty()
                {
                    continue;
                }
                add(lo, if either { "any" } else { "ge" });
                add(hi, if either { "any" } else { "le" });
            } else {
                let op = ["ge", "le", "gt", "lt"]
                    .into_iter()
                    .find(|k| c.name(k).is_some())?;
                add(hi, op)
            }
            rest.replace_range(
                span.start()..span.end(),
                &"#".repeat(span.end() - span.start()),
            );
        }
        let mut out = Vec::new();
        let mut label_end = 0;
        for key in ["tire", "oil", "size", "memory", "amount", "count"] {
            let mut ranges = Vec::new();
            for capture in self.patterns[key].get()?.captures_iter(rest.as_str()) {
                let c = capture.ok()?;
                let m = c.get(0)?;
                ranges.push(m.start()..m.end());
                let source = &raw[m.start()..m.end()];
                let mut add = |name: &str, value: String, unit: &str| {
                    out.push((name.to_owned(), value, unit.to_owned(), source.to_owned()))
                };
                match key {
                    "tire" => add("tire", format!("{}/{} R{}", &c[1], &c[2], &c[3]), ""),
                    "oil" => add("viscosity", format!("{}W-{}", &c[1], &c[2]), ""),
                    "size" => {
                        let factor = match c[4].to_lowercase().as_str() {
                            "mm" | "мм" => 1000,
                            "cm" | "см" => 10000,
                            _ => 1000000,
                        };
                        let mut values = vec![scale(&c[1], factor)?, scale(&c[2], factor)?];
                        if let Some(v) = c.get(3) {
                            values.push(scale(v.as_str(), factor)?)
                        }
                        add("dimensions", values.join("x"), "mm")
                    }
                    "memory" => {
                        add("ram", scale(&c[1], 1000)?, "GB");
                        add(
                            "storage",
                            scale(&c[2], self.scanner.get().units.get(&c[3].to_lowercase())?.2)?,
                            "GB",
                        );
                    }
                    "count" => add("count", scale(&c[1], 1000)?, "pcs"),
                    _ => {
                        let unit = c.name("unit")?.as_str();
                        let (attr, label, factor) = self
                            .scanner
                            .get()
                            .units
                            .get(unit)
                            .or_else(|| self.scanner.get().units.get(&unit.to_lowercase()))?;
                        let number = c.name("num")?.as_str();
                        if attr == "diagonal" {
                            if rx!(r"^(?:19|20)\d{2},").is_match(source) {
                                out.push((
                                    attr.clone(),
                                    scale(number.split_once(',')?.1, 1000)?,
                                    label.clone(),
                                    source.split_once(',')?.1.into(),
                                ));
                                continue;
                            }
                            if number.len() == 1 && rx!(r"\b\d{2}\s+$").is_match(&raw[..m.start()])
                            {
                                continue;
                            }
                        }
                        let mut kind = attr.as_str();
                        if kind == "storage" {
                            // Keep the same single-use label binding as _complex_quantities.
                            let left = tail(&raw[label_end..m.start()], 16);
                            let label = rx!(r"(?i)\b(ram|озу|ssd|hdd|storage|накопитель)\s*:?\s*$")
                                .captures(left)
                                .or_else(|| {
                                    let suffix =
                                        rx!(r"(?i)^\s*(ram|озу|ssd|hdd|storage|накопитель)\b")
                                            .captures(&raw[m.end()..])?;
                                    label_end = m.end() + suffix.get(0)?.end();
                                    Some(suffix)
                                });
                            if label.is_some_and(|c| {
                                matches!(c[1].to_lowercase().as_str(), "ram" | "озу")
                            }) {
                                kind = "ram"
                            }
                        }
                        add(kind, scale(number, *factor)?, label);
                        if let Some(n) = c.name("count").or_else(|| c.name("after")) {
                            add("count", scale(n.as_str(), 1000)?, "pcs")
                        }
                    }
                }
            }
            // Keep byte offsets stable for the source slices above.
            for span in ranges {
                rest.replace_range(span.clone(), &"#".repeat(span.len()))
            }
        }
        if specs
            .iter()
            .any(|r| matches!(r.0.as_str(), "mass" | "volume"))
        {
            return Some(out);
        }
        let mut counts = out.iter().filter(|v| v.0 == "count");
        let mut amounts = out.iter().filter(|v| v.0 == "mass" || v.0 == "volume");
        if let (Some(n), Some(v), None, None) =
            (counts.next(), amounts.next(), counts.next(), amounts.next())
        {
            let source = if n.3 == v.3 { &v.3 } else { raw };
            out.push((
                format!("total_{}", v.0),
                scale(&v.1, n.1.parse::<u64>().ok()?.checked_mul(1000)?)?,
                v.2.clone(),
                source.to_owned(),
            ))
        }
        Some(out)
    }
    pub(super) fn explicit(&self, raw: &str) -> Option<Vec<Spec>> {
        let mut out = Vec::new();
        let readings = match self.scanner.get().scan(raw) {
            Some(r) => r,
            None => self.compound(raw, &mut out)?,
        };
        out.extend(
            readings
                .into_iter()
                .map(|(k, v, u, s)| (k, v, u, s, "eq".into())),
        );
        if out
            .iter()
            .any(|r| r.0 == "power" && ["mW", "MW", "мВт", "МВт"].iter().any(|w| r.3.ends_with(w)))
        {
            return None;
        }
        for i in self.attr_filter.matches(raw).into_iter() {
            let (attr, r, terms) = &self.attributes[i];
            if attr == "clothing_size"
                && !self.patterns["apparel_context"].get()?.is_match(raw).ok()?
            {
                continue;
            }
            for c in r.captures_iter(raw) {
                let m = c.get(0)?;
                if attr == "shoe_size" {
                    out.push((
                        attr.clone(),
                        c[2].replace(',', "."),
                        c[1].to_uppercase(),
                        m.as_str().into(),
                        "eq".into(),
                    ));
                    continue;
                }
                if attr == "accessory" && !self.patterns["device"].get()?.is_match(raw).ok()? {
                    continue;
                }
                // Version fields capture their value directly instead of indexing a vocabulary.
                if terms.is_empty() {
                    if !self.patterns["version_suffix"]
                        .get()?
                        .is_match(&raw[m.end()..])
                        .ok()?
                    {
                        for part in c.iter().skip(1).flatten() {
                            out.push((
                                attr.clone(),
                                part.as_str().to_uppercase(),
                                String::new(),
                                m.as_str().into(),
                                "eq".into(),
                            ));
                        }
                    }
                    continue;
                }
                let value = terms.get(c.iter().skip(1).position(|v| v.is_some())?)?;
                if attr == "clothing_size"
                    && self.patterns["size_prefix"]
                        .get()?
                        .is_match(&raw[..m.start()])
                        .ok()?
                {
                    continue;
                }
                if matches!(value.as_str(), "VA" | "TN")
                    && !self.patterns["screen_context"].get()?.is_match(raw).ok()?
                {
                    continue;
                }
                if value == "new" && rx!(r"(?i)^\s+balance\b").is_match(&raw[m.end()..]) {
                    continue;
                }
                if matches!(attr.as_str(), "condition" | "grade" | "material" | "color") {
                    if let Some(prefix) =
                        rx!(r"(?i)\b(?:not|не|nicht|no|nie)\s+$").find(tail(&raw[..m.start()], 16))
                    {
                        out.push((
                            attr.clone(),
                            value.clone(),
                            String::new(),
                            format!("{}{}", prefix.as_str(), m.as_str()),
                            "ne".into(),
                        ));
                        continue;
                    }
                }
                out.push((
                    attr.clone(),
                    value.clone(),
                    String::new(),
                    m.as_str().to_owned(),
                    "eq".into(),
                ));
                if attr == "usb_connector" {
                    if let Some(other) = rx!(r"(?i)^\s*/\s*([abc])\b").captures(&raw[m.end()..]) {
                        out.push((
                            attr.clone(),
                            format!("USB-{}", other[1].to_uppercase()),
                            String::new(),
                            format!("{}{}", m.as_str(), &other[0]),
                            "eq".into(),
                        ));
                    }
                }
            }
        }
        if out.iter().any(|r| r.0 == "accessory") {
            for cap in self.patterns["device"].get()?.captures_iter(raw) {
                let c = cap.ok()?;
                let mut name = c[1].to_lowercase().replace("айфон", "iphone");
                if name.ends_with('s') {
                    name = "galaxy s".into()
                }
                let variant = c
                    .get(3)
                    .map_or("", |x| x.as_str())
                    .to_lowercase()
                    .replace(' ', "");
                out.push((
                    "device".into(),
                    format!("{name}{}{variant}", &c[2]),
                    String::new(),
                    c[0].into(),
                    "eq".into(),
                ))
            }
        }
        Some(out)
    }
}
