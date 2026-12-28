use super::*;

fn normalize(raw: &str) -> Option<String> {
    // Supported titles need only single-character folds. Avoid allocating
    // five intermediate strings on every cold title.
    let mut s = if raw.is_ascii() {
        raw.to_ascii_lowercase()
    } else {
        let mut folded = String::with_capacity(raw.len());
        for ch in raw.chars() {
            match ch {
                'ё' | 'Ё' => folded.push('е'),
                '–' | '—' | '‑' => folded.push('-'),
                '×' => folded.push('x'),
                '\u{2063}' | '\u{a0}' => folded.push(' '),
                _ => folded.extend(ch.to_lowercase()),
            }
        }
        folded
    };
    macro_rules! sub {
        ($pattern:literal,$replacement:literal) => {
            if let std::borrow::Cow::Owned(next) =
                look!($pattern).try_replacen(&s, 0, $replacement).ok()?
            {
                s = next
            }
        };
    }
    if any(&s, &["пл", "playstatio"]) {
        sub!(r"\b(?:пл[еэ]йстейшн|playstatio)(?=\s*5\b)", "playstation");
    }
    if s.contains("20") && s.contains([',', ';']) {
        sub!(
            r#"\b(20\d{2})[,;]\s*(\d{2})(?=\s*(?:"|дюйм|inch))"#,
            "$1 $2"
        );
    }
    if rx!(r"\d\s+\d").is_match(&s) {
        if s.contains(['г', 'g']) {
            sub!(r"(?<![\dxх])(\d{1,3})\s+(\d{3})(?=\s*(?:г|гр|g)\b)", "$1$2");
        }
        if s.contains(['л', 'l']) {
            sub!(r"(?<!\d)(\d)\s+(\d{2})(?=\s*(?:л|l)\b)", "$1.$2");
        }
        if s.contains(['v', 'в']) {
            sub!(r"(?<!\d)(\d)\s+(\d)(?=\s*(?:v|в)\b)", "$1.$2");
        }
        if any(&s, &["\"", "дюйм", "inch"]) {
            sub!(r#"(?<!\d)(1[1-8])\s+(\d)(?=\s*(?:"|дюйм|inch))"#, "$1.$2");
        }
    }
    if s.contains(['x', 'х']) {
        sub!(r"(?<=\d)\s*[xх]\s*(?=\d)", "x");
    }
    if s.contains('/') {
        sub!(r"(?<=\d)\s*/\s*(?=\d)", "/");
    }
    if s.contains('+') {
        sub!(r"(?<=\d)\s*\+\s*(?=\d)", "+");
    }
    if s.contains('-') {
        sub!(r"(?<=[a-zа-я])\s*-\s*(?=\d)", "-");
        sub!(r"(?<=\d)\s*-\s*(?=[a-zа-я])", "-");
        sub!(
            r"(?<=[a-zа-я0-9])\s*-\s*(?=(?:версия|version|edition)\b)",
            " "
        );
    }
    if s.contains("масло") {
        sub!(
            r"\b(0|5|10|15|20|25)\s*[wв]\s*-?\s*(8|12|16|20|30|40|50|60)(?!\d)",
            "${1}w-$2"
        );
        sub!(
            r"(\b\d{1,2}w-\d{1,2})[.,](?=\d+(?:[.,]\d+)?\s*(?:л|l)\b)",
            "$1 "
        );
        sub!(r"\b(?:нс|ns)\s*-?\s*(\d)\b", "ns-$1");
    }
    if s.contains("  ") || s.contains('\t') {
        s = s.split_whitespace().collect::<Vec<_>>().join(" ")
    }
    Some(s)
}

fn sim(s: &str) -> &'static str {
    if !any(s, &["sim", "сим", "nano", "виртуаль"]) {
        return "unknown";
    }
    if rx!(r"\be\s*-?\s*sim\s*\+\s*e\s*-?\s*sim\b|без\s+(?:физическ\w+\s+)?sim|только\s+виртуаль")
        .is_match(s)
    {
        return "esim_only";
    }
    if rx!(r"без\s*esim|без\s*e-sim").is_match(s) {
        return "physical_only";
    }
    let esim = rx!(r"\be\s*-?\s*sim\b|есим|еsim").is_match(s);
    let nano = rx!(r"\bnano\s*-?\s*sim\b|наносим|nano sim|\bnano\s*\+").is_match(s);
    if esim {
        if nano
            || rx!(r"sim\s*\+\s*e\s*-?\s*sim|e\s*-?\s*sim\s*\+\s*sim|nano\s*\+\s*e\s*-?\s*sim")
                .is_match(s)
        {
            return "mixed";
        }
        return "esim";
    }
    if rx!(r"\bdual\s*:?\s*(?:sim|nano)\b|\bdual\s+nano\b|\b2\s*nano\s*-?\s*sim\b|2\s*sim|двойн\w*\s+nano|sim\s*\+\s*sim|\bnano\s*\+\s*nano\b").is_match(s){return "physical_dual"}
    if nano {
        "physical"
    } else {
        "unknown"
    }
}

fn dimensions(batch: &Batch, p: &mut Parsed) -> Option<()> {
    let s = p.text.as_str();
    // A model like X200 lacks a left operand. All four grammars need one.
    if rx!(r"\d\s*(?:(?:cm|см|mm|мм)\s*)?(?:[xх*]|на)\s*\d").is_match(s) {
        for (i, key) in ["dim_x", "dim_na", "dim_between", "dim_suffix"]
            .iter()
            .enumerate()
        {
            for m in batch.patterns[*key].get()?.captures_iter(s) {
                let c = m.ok()?;
                let value = |j| c.get(j).map_or("", |m| m.as_str());
                let mut vals = vec![num(value(1)), num(value(if i == 2 { 3 } else { 2 }))];
                if i == 0 && c.get(3).is_some() {
                    vals.push(num(value(3)))
                }
                if i == 1
                    && any_prefix(
                        head(&s[c.get(2)?.end()..], 4).trim(),
                        &["гб", "gb", "мб", "mb"],
                    )
                {
                    continue;
                }
                let unit = value([4, 3, 2, 3][i]);
                for v in &mut vals {
                    match unit {
                        "мм" | "mm" => *v /= 10.0,
                        "м" | "m" => *v *= 100.0,
                        "\"" | "inch" | "дюйм" | "дюйма" | "дюймов" => *v *= 2.54,
                        _ => {}
                    }
                }
                if i == 0
                    && unit.is_empty()
                    && any(s, &["тент", "полог", "баннер"])
                    && vals.iter().all(|&x| x <= 10.)
                {
                    for x in &mut vals {
                        *x *= 100.
                    }
                }
                p.dimensions.push(vals)
            }
        }
    }
    if rx!(r"\d{3}\s*(?:/|\s)\s*\d{2}").is_match(s) {
        for key in ["tire0", "tire1", "tire2", "tire3", "tire4"] {
            for m in batch.patterns[key].get()?.captures_iter(s) {
                let c = m.ok()?;
                let (a, b) = (c[1].parse().ok()?, c[2].parse().ok()?);
                if c.len() == 3 {
                    p.tires.insert((a, b, 0));
                    continue;
                }
                let d = c[3].parse().ok()?;
                let tuple = if a < 100 { (b, d, a) } else { (a, b, d) };
                if tuple.2 <= 30 {
                    p.tires.insert(tuple);
                }
            }
        }
    }
    Some(())
}
fn any_prefix(s: &str, w: &[&str]) -> bool {
    w.iter().any(|v| s.starts_with(v))
}

impl Batch {
    pub(super) fn parse(&self, raw: &str, identity: bool) -> Option<Facts> {
        let text = normalize(raw)?;
        let (tokens, compact) = tokenize(&text)?;
        let mut p = Parsed {
            raw: raw.to_owned(),
            sim: sim(&text).to_owned(),
            tokens,
            compact,
            text,
            ..Default::default()
        };
        let s = p.text.as_str();
        let mut f = Features::default();
        if s.contains(['+', '-'])
            && any(
                s,
                &[
                    "очки",
                    "линз",
                    "диоптр",
                    "vision",
                    "optix",
                    "alcon",
                    "acuvue",
                    "oasys",
                    "зрения",
                    "чтения",
                    "дали",
                ],
            )
        {
            let mut masked = s.to_owned();
            let mut spans = Vec::new();
            for cap in self.patterns["signed"].get()?.captures_iter(s) {
                let c = cap.ok()?;
                let x = num(&c[0].replace(' ', ""));
                if x.abs() <= 40. {
                    p.diopters.push(x);
                    let m = c.get(0)?;
                    spans.push(m.start()..m.end());
                }
            }
            for c in rx!(r"(?:vision|purevision|optix|линз\w*) *\d* *- *(\d+(?:[.,]\d+)?)")
                .captures_iter(s)
            {
                let x = num(&c[1]);
                if x <= 40. {
                    p.diopters.push(-x)
                }
            }
            for span in spans.into_iter().rev() {
                masked.replace_range(span, " ")
            }
            p.codes = self.codes.get().extract(&masked)?;
        } else if identity {
            p.codes = self.codes.get().extract(s)?
        }
        self.sizes(s, &mut f)?;

        if identity {
            f.brands = p
                .tokens
                .iter()
                .filter(|v| self.brands.contains(*v))
                .cloned()
                .collect();
            if rx!(r"\ba4tech\b").is_match(s) {
                f.brands.insert("a4tech".into());
            }
            if s.contains("redmi book") {
                f.brands.insert("redmibook".into());
            }
            if s.contains("bambu lab") {
                f.brands.insert("bambu".into());
            }
            if !f.brands.is_empty() {
                f.models = p
                    .codes
                    .iter()
                    .filter(|c| signatures::modelish(c))
                    .cloned()
                    .collect()
            }
            let phones = [
                signatures::iphone(s)?,
                signatures::galaxy(s),
                phones::simple(s)?,
            ];
            if phones.iter().any(Option::is_some) {
                f.phones = Vec::from(phones);
            }
            f.series = self.signatures(s)?;
        }
        if any(s, &["tv box", "mi box", "тв приставка", "тв-приставка"]) {
            f.tv_gen = first(rx!(r"\b([2-4])(?:st|nd|rd|th)?\s*gen\b"), s)
                .unwrap_or("")
                .into()
        }
        extra(self, s, &mut f)?;
        if s.bytes().any(|c| c.is_ascii_digit()) {
            dimensions(self, &mut p)?;
            self.units(&mut p, &mut f)?;
        }
        Some(Facts::from_parts(p, f))
    }
}

fn extra(batch: &Batch, s: &str, f: &mut Features) -> Option<()> {
    if s.contains("сло") {
        for m in batch.patterns["layers"].get()?.captures_iter(s) {
            f.layers.push(m.ok()?[1].parse().ok()?)
        }
        for m in batch.patterns["layer_words"].get()?.captures_iter(s) {
            f.layers.push(match &m.ok()?[1] {
                "одно" => 1,
                "двух" | "дву" => 2,
                "трех" => 3,
                "четырех" => 4,
                "пяти" => 5,
                "шести" => 6,
                "семи" => 7,
                "восьми" => 8,
                _ => return None,
            })
        }
    }
    if s.contains("se") {
        for m in rx!(r"\b([a-zа-я]*\d{2,5}[a-zа-я]*)\s+se\b").captures_iter(s) {
            f.suffix.push(batch.codes.get().normalize(&m[1]))
        }
    }
    if s.contains(':') {
        for m in batch.patterns["ratio"].get()?.captures_iter(s) {
            let c = m.ok()?;
            f.ratios.push((c[1].into(), c[2].into()))
        }
    }
    if s.contains('/') {
        for m in look!(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)").captures_iter(s) {
            let c = m.ok()?;
            f.slash.push((c[1].into(), c[2].into()))
        }
    }
    if s.contains('-') {
        for m in look!(r"(?<!\d)(\d{2,3})\s*-\s*(\d{2,3})(?!\d)").captures_iter(s) {
            let c = m.ok()?;
            f.ranges.push((c[1].parse().ok()?, c[2].parse().ok()?))
        }
        if let Some(c) = look!(r#"(?<!\d)(\d{2})\s*"?\s*-\s*(\d(?:[.,]\d{1,2})?)(?!\d)"#)
            .captures(s)
            .ok()?
        {
            f.rim = Some((c[1].into(), num(&c[2])))
        }
    }
    if any(s, &["шт", "уп", "порц", "линз"]) {
        f.counts = numbers(
            rx!(r"(\d{1,3})\s*(?:шт|штук|штуки|уп|упак|порц\w*|линз\w*)\b"),
            s,
        )
    }
    if rx!(r"\d\s*(?:[кk]?[гg]|кило)").is_match(s) {
        for m in look!(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(кг|kg|килограмм(?:а|ов)?|г|гр|g)\b")
            .captures_iter(s)
        {
            let c = m.ok()?;
            f.weights.push(
                num(&c[1])
                    * if c[2].starts_with(['к', 'k']) {
                        1000.
                    } else {
                        1.
                    },
            )
        }
    }
    if rx!(r"[aа]\s*[0-6]").is_match(s) {
        for m in look!(r"(?<![a-zа-я0-9])[aа]\s*([0-6])(?![a-zа-я0-9])").captures_iter(s) {
            f.formats.push(m.ok()?[1].into())
        }
    }
    if rx!(r"\d\d\s*л").is_match(s) {
        for m in batch.patterns["sheets"].get()?.captures_iter(s) {
            let c = m.ok()?;
            let packs = c.get(1).map_or("1", |v| v.as_str()).parse::<u32>().ok()?;
            f.sheets.push(packs * c[2].parse::<u32>().ok()?);
        }
    }
    if any(s, &["\"", "дюйм", "телевизор", "tv", "монитор"]) {
        for r in [
            look!(r#"(?<![\d.,])([2-9]\d)\s*(?:"|дюйм)"#),
            look!(
                r"(?:телевизор|tv|монитор).{0,24}?(?<![\d.,])([2-9]\d)(?!\d|[.,]\d|\s*(?:hz|гц|w|вт|watt|см|cm)\b)"
            ),
        ] {
            for m in r.captures_iter(s) {
                let v = m.ok()?[1].parse().ok()?;
                if v <= 98 {
                    f.tv.push(v)
                }
            }
        }
    }
    Some(())
}

impl Batch {
    fn sizes(&self, s: &str, f: &mut Features) -> Option<()> {
        let wear = self.patterns["wear"].get()?.is_match(s).ok()?;
        if !wear && !s.contains(['р', '-', '/']) {
            return Some(());
        }
        let child = self.patterns["child"].get()?.is_match(s).ok()?;
        let plausible = |v: &f64| (15.0..=72.).contains(v) || child && (56.0..=188.).contains(v);
        if s.contains('р') {
            for key in ["marked", "trailing"] {
                for cap in self.patterns[key].get()?.captures_iter(s) {
                    let c = cap.ok()?;
                    if c[1].chars().any(|v| v.is_ascii_alphabetic()) {
                        f.wear.1.push(c[1].to_owned())
                    } else {
                        f.wear.0.push(num(&c[1]))
                    }
                }
            }
        }
        if s.contains(['-', '/']) {
            for cap in self.patterns["between"].get()?.captures_iter(s) {
                let c = cap.ok()?;
                let span = c.get(0)?;
                let (mut a, b) = (num(&c[1]), num(&c[2]));
                if !look!(r"размер|(?:^| )р\.?(?!\w)")
                    .is_match(units::window(s, span.start(), span.end(), 12))
                    .ok()?
                    && !(plausible(&a) && plausible(&b))
                {
                    continue;
                }
                let step = if a.fract() != 0. || b.fract() != 0. {
                    0.5
                } else {
                    1.
                };
                if b - a <= 100. {
                    while a <= b {
                        f.wear.0.push(a);
                        a += step
                    }
                }
            }
        }
        if wear {
            if let Some(c) = self.patterns["terminal"].get()?.captures(s).ok()? {
                let x = num(&c[1]);
                if plausible(&x) {
                    f.wear.0.push(x)
                }
            }
        }
        Some(())
    }
}
