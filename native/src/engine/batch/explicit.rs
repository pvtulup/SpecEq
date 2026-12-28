use super::*;

// Field patterns and context guards are supplied by the Python vocabulary.
fn domain_specs(out: &mut Vec<Spec>, attr: &str, c: &regex::Captures<'_>) {
    let mut add = |name: &str, value: String, unit: &str| {
        out.push((name.into(), value, unit.into(), c[0].into(), "eq".into()));
    };
    let decimal = |s: &str| {
        let v = s.replace(',', ".");
        if v.contains('.') {
            v.trim_end_matches('0').trim_end_matches('.').to_owned()
        } else {
            v
        }
    };
    match attr {
        "furniture_color" => add("color", "natural".into(), ""),
        "diagonal" if c.name("extent").is_some() => (),
        "diagonal" => {
            if let Some(cm) = c.get(1).or_else(|| c.get(2)).or_else(|| c.name("tv_cm")) {
                let inches = num(cm.as_str()) / 2.54;
                let source = c.name("tv_size").map_or(&c[0], |m| m.as_str());
                out.push((
                    attr.into(),
                    decimal(&format!("{inches:.6}")),
                    "in".into(),
                    source.into(),
                    "eq".into(),
                ));
            } else if let Some(n) = c.get(3).or_else(|| c.get(4)) {
                if let Some(value) = scale(n.as_str(), 1000) {
                    add(attr, value, "in");
                }
            }
        }
        "diameter" | "fan_size" | "hose_length" | "hose_diameter" | "port_count" | "megapixels" => {
            let Some(number) = c.name("value") else {
                return;
            };
            let unit = match attr {
                "port_count" => "ports",
                "megapixels" => "MP",
                _ => "mm",
            };
            let factor = match c
                .name("unit")
                .map_or("", |s| s.as_str())
                .to_lowercase()
                .as_str()
            {
                "m" | "м" => 1000000,
                "cm" | "см" => 10000,
                _ => 1000,
            };
            if let Some(value) = scale(number.as_str(), factor) {
                let op = ["ge", "le", "gt", "lt"]
                    .into_iter()
                    .find(|k| c.name(k).is_some())
                    .unwrap_or("eq");
                out.push((attr.into(), value, unit.into(), c[0].into(), op.into()));
            }
        }
        "focal_length" if c.get(1).is_none() => (),
        "color_temperature" if c.get(2).is_some() => {
            add(attr, c[1].into(), "K");
            add(attr, c[2].into(), "K");
        }
        "memory_type" | "graphics_memory_type" | "cpu_socket" => {
            add(attr, c[1].replace(['-', ' '], "").to_uppercase(), "");
        }
        "memory_speed" | "m2_size" => {
            let unit = if attr == "memory_speed" { "MT/s" } else { "" };
            for value in c.iter().skip(1).flatten() {
                add(attr, value.as_str().into(), unit);
            }
        }
        "waist" => {
            add("waist", c[1].into(), "in");
            add("inseam", c[2].into(), "in");
        }
        "thread" => {
            add(attr, format!("M{}", &c[1]), "");
            if let Some(pitch) = c.get(2).or_else(|| c.get(4)) {
                add("thread_pitch", decimal(pitch.as_str()), "mm");
            }
            if let Some(length) = c.get(3).or_else(|| c.get(5)) {
                add("fastener_length", length.as_str().into(), "mm");
            }
        }
        "lamp_base" | "energy_class" => {
            let symbol = c.get(1).unwrap_or_else(|| c.get(2).unwrap());
            let value = symbol
                .as_str()
                .to_uppercase()
                .chars()
                .filter(|ch| !ch.is_whitespace())
                .map(|ch| match ch {
                    'Е' => 'E',
                    'А' => 'A',
                    'В' => 'B',
                    'С' => 'C',
                    ',' => '.',
                    other => other,
                })
                .collect();
            add(attr, value, "");
        }
        _ => {
            let mut value = decimal(&c[1]);
            if let Some(end) = c.get(2) {
                value.push('-');
                value.push_str(&decimal(end.as_str()));
            }
            let unit = match attr {
                "focal_length" => "mm",
                "color_temperature" => "K",
                _ => "",
            };
            add(attr, value, unit);
        }
    }
}

impl Batch {
    fn resolve(&self, unit: &str) -> Option<&(String, String, u64)> {
        let units = &self.scanner.get().units;
        units.get(unit).or_else(|| units.get(&unit.to_lowercase()))
    }

    fn compound(&self, raw: &str, specs: &mut Vec<Spec>) -> Option<Vec<Reading>> {
        let mut rest = raw.to_owned();
        if self.patterns["constraint_hint"].get()?.is_match(raw).ok()? {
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
        }
        let mut out = Vec::new();
        let mut label_end = 0;
        for key in ["tire", "oil", "size", "memory", "amount", "count"] {
            // Masking replaces consumed spans with '#', never a new separator.
            match key {
                "tire" | "memory" if !rest.contains('/') => continue,
                "oil" if !rest.contains(['w', 'W']) => continue,
                "size" if !rest.contains(['x', 'X', 'х', 'Х', '×', '*']) => continue,
                _ => {}
            }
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
                    "tire" => {
                        out.push((
                            "tire".into(),
                            format!("{}/{} R{}", &c[1], &c[2], &c[3]),
                            String::new(),
                            raw[m.start()..c.get(3)?.end()].into(),
                        ));
                        if let Some(load) = c.get(4) {
                            let label = &raw[load.start()..m.end()];
                            out.push((
                                "tire_load_index".into(),
                                load.as_str().into(),
                                String::new(),
                                label.into(),
                            ));
                            out.push((
                                "tire_speed_rating".into(),
                                c[5].to_uppercase(),
                                String::new(),
                                label.into(),
                            ));
                        }
                    }
                    "oil" => add("viscosity", format!("{}W-{}", &c[1], &c[2]), ""),
                    "size" => {
                        if self.patterns["thread_prefix"]
                            .get()?
                            .is_match(&raw[..m.start()])
                            .ok()?
                        {
                            continue;
                        }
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
                            let left = tail(raw.get(label_end..m.start())?, 24);
                            let label = self.memory_prefix.captures(left).or_else(|| {
                                let suffix = self.memory_suffix.captures(&raw[m.end()..])?;
                                label_end = m.end() + suffix.get(0)?.end();
                                Some(suffix)
                            });
                            if label.is_some_and(|c| c.get(1).is_some()) {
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
            .any(|r| matches!(r.0.as_str(), "mass" | "volume" | "count"))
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
    fn add_term(
        &self,
        out: &mut Vec<Spec>,
        raw: &str,
        attr: &str,
        value: &str,
        m: regex::Match<'_>,
    ) -> Option<()> {
        if matches!(attr, "color" | "condition") {
            let before = tail(&raw[..m.start()], 64);
            let after = head(&raw[m.end()..], 48);
            let matches = |key: &str, text: &str| self.patterns[key].get()?.is_match(text).ok();
            if (value == "new" && matches("new_suffix", &raw[m.end()..])?)
                || (matches!(value, "damaged" | "broken" | "cosmetic_wear")
                    && matches("packaging", &raw[m.end()..])?)
                || (attr == "condition" && matches("no_wear", tail(before, 24))?)
                || (attr == "color"
                    && (matches("light_before", before)?
                        || (matches("light_after", after)? && matches("light_context", before)?)))
                || matches("part_before", before)?
                || (matches("link_before", before)? && matches("part_after", after)?)
            {
                return Some(());
            }
        }
        if matches!(
            attr,
            "condition" | "grade" | "material" | "color" | "finish" | "coating"
        ) {
            if let Some(prefix) =
                rx!(r"(?i)\b(?:not|не|nicht|no|nie)\s+$").find(tail(&raw[..m.start()], 16))
            {
                if value == "cosmetic_wear" {
                    return Some(());
                }
                out.push((
                    attr.into(),
                    value.into(),
                    String::new(),
                    format!("{}{}", prefix.as_str(), m.as_str()),
                    "ne".into(),
                ));
                return Some(());
            }
        }
        out.push((
            attr.into(),
            value.into(),
            String::new(),
            m.as_str().to_owned(),
            "eq".into(),
        ));
        Some(())
    }

    pub(super) fn explicit(&self, raw: &str) -> Option<Vec<Spec>> {
        let clean = self.screen_text(raw);
        let raw = clean.as_ref();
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
        for i in self.attr_filter.matches(&raw.to_lowercase()).into_iter() {
            let (attr, r, terms) = &self.attributes[i];
            if terms.is_empty() {
                if let Some(context) = self.patterns.get(attr) {
                    for c in r.captures_iter(raw) {
                        if !context.get()?.is_match(raw).ok()? {
                            break;
                        }
                        domain_specs(&mut out, attr, &c);
                    }
                    continue;
                }
            }
            if attr == "clothing_size"
                && !self.patterns["apparel_context"].get()?.is_match(raw).ok()?
            {
                continue;
            }
            if matches!(attr.as_str(), "color" | "condition") {
                for (index, m) in crate::term_matches(r, raw) {
                    self.add_term(&mut out, raw, attr, terms.get(index)?, m)?;
                }
                continue;
            }
            for c in r.captures_iter(raw) {
                let m = c.get(0)?;
                if attr == "shoe_size" {
                    out.push((
                        attr.clone(),
                        c[2].split_whitespace()
                            .collect::<String>()
                            .replace(',', ".")
                            .replace("1/3", "⅓")
                            .replace("2/3", "⅔"),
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
                if let Some(context) = self.patterns.get(attr) {
                    if !context.get()?.is_match(raw).ok()? {
                        continue;
                    }
                }
                if matches!(attr.as_str(), "flour_grain" | "pet_food_flavor")
                    && (self.patterns["food_exclusion"]
                        .get()?
                        .is_match(&raw[..m.start()])
                        .ok()?
                        || self.patterns["free_suffix"]
                            .get()?
                            .is_match(&raw[m.end()..])
                            .ok()?)
                {
                    continue;
                }
                if value == "ATX"
                    && ((attr == "motherboard_form_factor"
                        && self.patterns["psu_form_factor"].get()?.is_match(raw).ok()?)
                        || (attr == "psu_form_factor"
                            && self.patterns["atx_version"]
                                .get()?
                                .is_match(&raw[m.end()..])
                                .ok()?))
                {
                    continue;
                }
                if attr == "light_tone"
                    && !self.patterns["light_context"].get()?.is_match(raw).ok()?
                {
                    continue;
                }
                if attr == "caffeine"
                    && m.as_str().eq_ignore_ascii_case("regular")
                    && (!self.patterns["regular_coffee"].get()?.is_match(raw).ok()?
                        || self.patterns["caffeine_free"].get()?.is_match(raw).ok()?)
                {
                    continue;
                }
                if attr == "coffee_form"
                    && !self.patterns["coffee_context"].get()?.is_match(raw).ok()?
                {
                    continue;
                }
                if attr == "tire_season"
                    && !self.patterns["tire_context"].get()?.is_match(raw).ok()?
                {
                    continue;
                }
                if attr == "finish"
                    && matches!(
                        m.as_str().to_lowercase().as_str(),
                        "mat" | "mate" | "brillante" | "satin"
                    )
                    && !self.patterns["surface"].get()?.is_match(raw).ok()?
                {
                    continue;
                }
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
                self.add_term(&mut out, raw, attr, value, m)?;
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
