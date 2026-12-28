use super::*;
type Measures = HashMap<String, Vec<Measure>>;
fn add(m: &mut Measures, k: &str, v: f64, context: &str) {
    m.entry(k.into()).or_default().push(Measure {
        value: v,
        context: context.into(),
    });
}
fn gb(v: f64, unit: &str) -> f64 {
    match unit {
        "tb" | "тб" => v * 1024.,
        "mb" | "мб" => v / 1024.,
        _ => v,
    }
}
pub(super) fn window(s: &str, start: usize, end: usize, n: usize) -> &str {
    &s[start - tail(&s[..start], n).len()..end + head(&s[end..], n).len()]
}
fn context(s: &str, start: usize, end: usize) -> &'static str {
    let left = tail(&s[..start], 16);
    let right = head(&s[end..], 16);
    if rx!(r"^ *(?:ssd|hdd)\b").is_match(right) {
        return "storage";
    }
    if rx!(r"^ *ddr[345l]*\b").is_match(right) {
        return "ram";
    }
    if rx!(r"(?:ssd|hdd|накопител|диск) *$").is_match(left) {
        return "storage";
    }
    if rx!(r"(?:ram|озу|оператив|ddr[345l]*) *$").is_match(left) {
        return "ram";
    }
    if rx!(r"(?:rtx|geforce|radeon|gpu) *\d{3,5} *(?:ti|xt)? *$").is_match(left) {
        return "vram";
    }
    if any(
        window(s, start, end, 24),
        &["ssd", "hdd", "накопител", "диск"],
    ) {
        return "storage";
    }
    if any(
        window(s, start, end, 20),
        &["ram", "озу", "оператив", "память ddr", "ddr"],
    ) {
        return "ram";
    }
    if any(
        window(s, start, end, 34),
        &[
            "rtx",
            "geforce",
            "radeon",
            "видеокарт",
            "gpu",
            "график",
            "ti",
        ],
    ) {
        return "vram";
    }
    ""
}
impl Batch {
    fn pairs(&self, p: &Parsed, m: &mut Measures) -> Option<()> {
        let s = p.text.as_str();
        let device = any(
            s,
            &[
                "смартфон",
                "phone",
                "ноутбук",
                "планшет",
                "macbook",
                "iphone",
                "galaxy",
                "redmi",
                "realme",
                "oneplus",
                "poco",
                "honor",
                "tecno",
                "huawei",
                "matepad",
                "ram",
                "ssd",
                "gb",
                "гб",
                "tb",
                "тб",
            ],
        );
        if !device && any(s, &["шина", "шины", "tyre", "tire"]) {
            return Some(());
        }
        let mut pair = |a: f64, b: f64, reverse: bool| {
            if a <= 128. && b >= 32. {
                add(m, "ram", a, "pair");
                add(m, "storage", b, "pair")
            } else if reverse && device && a >= 32. && b <= 128. {
                add(m, "storage", a, "reversed_pair");
                add(m, "ram", b, "reversed_pair")
            }
        };
        if s.contains(['/', '+']) {
            for key in ["unit_pair", "explicit_pair", "pair"] {
                for cap in self.patterns[key].get()?.captures_iter(s) {
                    let c = cap.ok()?;
                    let j = if key == "unit_pair" { 3 } else { 2 };
                    pair(
                        num(&c[1]),
                        gb(num(&c[j]), c.get(j + 1).map_or("", |v| v.as_str())),
                        key != "explicit_pair",
                    )
                }
            }
            for a in p.tokens.windows(4) {
                if digits(&a[0])
                    && digits(&a[2])
                    && matches!(a[1].as_str(), "gb" | "гб")
                    && matches!(a[3].as_str(), "gb" | "гб")
                {
                    pair(num(&a[0]), num(&a[2]), false)
                }
            }
        }
        if s.contains([',', ';']) {
            for cap in self.patterns["comma_pair"].get()?.captures_iter(s) {
                let c = cap.ok()?;
                pair(num(&c[1]), num(&c[2]), false)
            }
        }
        for (key, enabled) in [
            (
                "spaced",
                any(
                    s,
                    &[
                        "смартфон",
                        "phone",
                        "ноутбук",
                        "планшет",
                        "poco",
                        "iphone",
                        "galaxy",
                        "redmi",
                        "realme",
                        "oneplus",
                    ],
                ),
            ),
            (
                "bare",
                any(
                    s,
                    &[
                        "смартфон",
                        "phone",
                        "iphone",
                        "galaxy",
                        "redmi",
                        "realme",
                        "oneplus",
                        "poco",
                        "honor",
                        "tecno",
                    ],
                ),
            ),
        ] {
            if !enabled {
                continue;
            }
            for cap in self.patterns[key].get()?.captures_iter(s) {
                let c = cap.ok()?;
                if rx!(
                    r"\b(?:iphone|galaxy|redmi|realme|oneplus|honor|poco|pad|ipad|matepad|a|s) *$"
                )
                .is_match(tail(&s[..c.get(0)?.start()], 32))
                {
                    continue;
                }
                let n = c[1].parse::<u32>().ok()?;
                if matches!(
                    n,
                    4 | 6 | 8 | 12 | 16 | 18 | 24 | 32 | 36 | 48 | 64 | 96 | 128
                ) {
                    add(m, "ram", n as f64, "pair");
                    add(
                        m,
                        "storage",
                        gb(num(&c[2]), c.get(3).map_or("", |v| v.as_str())),
                        "pair",
                    )
                }
            }
        }
        if any(
            s,
            &[
                "смартфон",
                "phone",
                "iphone",
                "galaxy",
                "redmi",
                "realme",
                "oneplus",
                "poco",
                "honor",
                "tecno",
                "huawei",
            ],
        ) {
            for cap in self.patterns["phone_storage"].get()?.captures_iter(s) {
                let c = cap.ok()?;
                let span = c.get(0)?;
                if any(
                    tail(&s[..span.start()], 36),
                    &[
                        "iphone",
                        "galaxy",
                        "redmi",
                        "realme",
                        "oneplus",
                        "honor",
                        "poco",
                        "matepad",
                        "смартфон",
                    ],
                ) && !rx!(r"^ *(?:гц|hz|mm|мм|см|cm)").is_match(&s[span.end()..])
                {
                    add(m, "storage", num(&c[1]), "bare_phone_storage")
                }
            }
        }
        Some(())
    }
    pub(super) fn units(&self, p: &mut Parsed, f: &mut Features) -> Option<()> {
        let s = p.text.as_str();
        let mut m = Measures::new();
        if rx!(r"[/+]|(?:gb|гб) *[,;]|128|256|512|1024|1000|2048").is_match(s) {
            self.pairs(p, &mut m)?
        }
        if s.contains('-') {
            for cap in self.patterns["range"].get()?.captures_iter(s) {
                let c = cap.ok()?;
                let (kind, factor) = match &c[3] {
                    "л" | "l" => ("volume", 1000.),
                    "мл" | "ml" => ("volume", 1.),
                    "кг" | "kg" => ("weight", 1000.),
                    "г" | "гр" => ("weight", 1.),
                    "см" | "cm" => ("length", 10.),
                    "мм" | "mm" => ("length", 1.),
                    "вт" | "w" => ("power", 1.),
                    "v" => ("voltage", 1.),
                    "в" => continue,
                    _ => return None,
                };
                for i in [1, 2] {
                    add(&mut m, kind, num(&c[i]) * factor, "")
                }
            }
        }
        if s.contains(['-', '/']) {
            for cap in
                look!(r"(?<![\w.,])(\d+(?:[.,]\d+)?) *([-/]) *(\d+(?:[.,]\d+)?) *(вт|w|в|v)\b")
                    .captures_iter(s)
            {
                let c = cap.ok()?;
                let power = matches!(&c[4], "вт" | "w");
                if power && &c[2] == "/" {
                    continue;
                }
                for i in [1, 3] {
                    add(
                        &mut m,
                        if power { "power" } else { "voltage" },
                        num(&c[i]),
                        "range",
                    )
                }
            }
        }
        for capture in self.patterns["unit"].get()?.captures_iter(s) {
            let c = capture.ok()?;
            let span = c.get(0)?;
            let (a, b) = (span.start(), span.end());
            let v = num(&c[1]);
            let u = &c[2];
            let near = |words: &[&str], n| any(window(s, a, b, n), words);
            let (k, factor) = match u {
                "gb" | "гб" if s[b..].starts_with('/') => continue,
                "g" if !near(&["rtx", "geforce", "видеокарт", "ssd", "hdd"], 28) => {
                    if !span.as_str().contains(' ') {
                        continue;
                    }
                    ("weight", 1.)
                }
                "tb" | "тб" | "gb" | "гб" | "гбайт" | "mb" | "мб" | "g" => {
                    let kind = context(s, a, b);
                    add(
                        &mut m,
                        if kind.is_empty() { "memory" } else { kind },
                        gb(v, u),
                        kind,
                    );
                    continue;
                }
                "мг" | "mg" => ("dose_mg", 1.),
                "кг" | "kg" => ("weight", 1000.),
                "г" if near(&["гб", "гц", "год", "ггц"], 4) => continue,
                "г" | "гр" | "грамм" => ("weight", 1.),
                "л" | "литр" | "литра" | "литров" | "l" => ("volume", 1000.),
                "мл" | "ml" => ("volume", 1.),
                "дюйм" | "дюйма" | "дюймов" | "inch" | "in" | "\"" => (
                    if near(
                        &[
                            "телевизор",
                            "монитор",
                            "ноутбук",
                            "планшет",
                            "смартфон",
                            "экран",
                        ],
                        42,
                    ) {
                        "diagonal"
                    } else {
                        "length"
                    },
                    25.4,
                ),
                "м" | "m" | "метр" | "метра" | "метров" => ("length", 1000.),
                "см" | "cm" => (
                    if v > 40. && near(&["телевизор", "диагонал"], 30) {
                        "diagonal"
                    } else {
                        "length"
                    },
                    10.,
                ),
                "мм" | "mm" => ("length", 1.),
                "квт" | "kw" => ("power", 1000.),
                "вт" | "w" | "ватт" => ("power", 1.),
                "mah" | "мач" | "ма*ч" => ("battery_mah", 1.),
                "ah" | "ач" | "а ч" => ("battery_ah", 1.),
                "в" if !near(
                    &[
                        "аккумулятор",
                        "батаре",
                        "li-ion",
                        "li ion",
                        "usb",
                        "dc",
                        "заряд",
                        "дрел",
                        "шуруп",
                        "редуктор",
                    ],
                    45,
                ) =>
                {
                    continue
                }
                "v" | "в" | "вольт" | "вольта" | "вольтов" => ("voltage", 1.),
                "hz" | "гц" => ("frequency", 1.),
                "mhz" | "мгц" => ("frequency", 1e6),
                "ghz" | "ггц" => ("frequency", 1e9),
                "den" => ("den", 1.),
                "%" => ("percent", 1.),
                _ => return None,
            };
            add(&mut m, k, v * factor, "")
        }
        if any(
            s,
            &[
                "ram",
                "озу",
                "оператив",
                "ddr",
                "ssd",
                "hdd",
                "rtx",
                "geforce",
                "radeon",
                "rx",
            ],
        ) {
            for k in ["ram", "storage", "vram"] {
                for cap in self.patterns[k].get()?.captures_iter(s) {
                    let c = cap.ok()?;
                    if k == "vram"
                        && rx!(r"^ *(?:ssd|hdd)\b").is_match(head(&s[c.get(0)?.end()..], 8))
                    {
                        continue;
                    }
                    add(&mut m, k, num(&c[1]), "context")
                }
            }
            for c in rx!(r"\b(?:ssd|hdd) *(\d) *(?:tb|тб)\b").captures_iter(s) {
                add(&mut m, "storage", num(&c[1]) * 1024., "context")
            }
        }
        contextual(s, &mut m, f)?;
        p.measures = m;
        Some(())
    }
}

fn contextual(s: &str, m: &mut Measures, f: &mut Features) -> Option<()> {
    macro_rules! read {
        ($r:literal,$k:literal,$factor:expr,$ctx:literal) => {
            for cap in look!($r).captures_iter(s) {
                add(m, $k, num(&cap.ok()?[1]) * $factor, $ctx)
            }
        };
    }
    let has = |words: &[&str]| any(s, words);
    if has(&[
        "аккумулятор",
        "батаре",
        "li-ion",
        "li ion",
        "дрел",
        "шуруп",
        "редуктор",
    ]) {
        read!(
            r"(?<![\d.,])(\d{1,2}) *[вv](?=[a-zа-я])",
            "voltage",
            1.,
            "attached"
        );
        read!(
            r"(?<![\d.,])(\d{1,3}) *[аa] *\.? *[чh](?![a-zа-я])",
            "battery_ah",
            1.,
            "spaced"
        );
    }
    if has(&[
        "armat",
        "автомат",
        "выключател",
        "компрессор",
        "предохранител",
        "ток",
    ]) {
        read!(r"(?<![\d.,])(\d{1,3}) *[aа](?![a-zа-я])", "current", 1., "");
    }
    if s.contains("мин") {
        read!(r"(?<![\d.,])(\d{2,5}) *об\.? */? *мин", "rpm", 1., "");
    }
    if s.contains('2') && s.contains(['г', 'g']) && s.contains(['м', 'm']) {
        read!(
            r"(?<![\d.,])(\d{1,3}) *(?:г */? *м *2|гм *2|g */? *m *2)(?![\d.,])",
            "density",
            1.,
            ""
        );
    }
    if s.contains("плотност") {
        read!(
            r"\bплотност\w* *(\d{1,3})(?![\d.,])",
            "density",
            1.,
            "density_word"
        );
    }
    if s.contains("масло") {
        if let Some(c) = look!(r"(?<![\w.,/-])(\d{1,2}) *$").captures(s).ok()? {
            if !rx!(r"[a-zа-я] *[-/] *$").is_match(&s[..c.get(0)?.start()]) {
                add(m, "volume", num(&c[1]) * 1000., "oil_tail")
            }
        }
    }
    if has(&["palmolive", "lipton", "напиток", "гель", "мыло"]) {
        read!(
            r"(?<![\d.,])(\d{3,4})(?![\d.,])",
            "volume",
            1.,
            "bare_liquid"
        );
        read!(
            r"(?<![\d.,])(0[.,]\d)(?![\d.,])",
            "volume",
            1000.,
            "bare_liquid"
        );
    }
    if s.contains('x') {
        read!(
            r"(?<![\d.,])(\d{1,2}[.,]\d) *[лl] *x",
            "volume",
            1000.,
            "pack_volume"
        );
    }
    if s.contains("молоко") {
        read!(
            r"(?<![\d.,])(\d{1,2}[.,]\d)(?![\d.,])",
            "percent",
            1.,
            "bare_milk"
        );
    }
    if has(&["термос", "арктика"]) {
        read!(
            r"(?<![\d.,])([1-9][.,]\d)(?![\d.,])",
            "volume",
            1000.,
            "bare_thermos"
        );
    }
    if s.contains("корм")
        && !s.contains("кормуш")
        && rx!(r"\bкорм\b|сухой корм|корм для").is_match(s)
    {
        for cap in look!(r"(?<![\d.,])(\d{1,2})(?![\d.,])").captures_iter(s) {
            let c = cap.ok()?;
            let x = num(&c[1]);
            if x <= 20. && !rx!(r"^ *(?:лет|год|мес|шт|уп)").is_match(&s[c.get(0)?.end()..])
            {
                add(m, "weight", x * 1000., "bare_food")
            }
        }
    }
    if s.contains("сантиметр") {
        if let Some(c) = look!(r"(?<!\d)(\d+) *метр\w* *(\d+) *сантиметр")
            .captures(s)
            .ok()?
        {
            add(
                m,
                "length",
                (num(&c[1]) * 100. + num(&c[2])) * 10.,
                "composite",
            )
        }
    }
    if has(&["елка", "ель"]) && !m.contains_key("length") {
        read!(r"(?<!\d)([12]\d{2})(?!\d)", "length", 10., "bare_tree");
    }
    if has(&["телевизор", "tv", "монитор"])
        && !has(&["tv box", "mi box", "тв приставка", "тв-приставка"])
    {
        for cap in
            look!(r"(?<![\d.,])([2-9]\d)(?![\d.,]|\s*(?:hz|гц|w|вт|watt|см|cm)\b)").captures_iter(s)
        {
            let x = num(&cap.ok()?[1]);
            if x <= 98. {
                add(m, "diagonal", x * 25.4, "bare_diagonal")
            }
        }
    }
    if s.contains("macbook") {
        read!(
            r"\bm\d +(128|256|512|1024)\b",
            "storage",
            1.,
            "bare_macbook_storage"
        );
        read!(
            r"(?<!\d)(8|16|18|24|32|36|48|64|96|128) +(?=\d+(?:[.,]\d+)? *(?:tb|тб|gb|гб)\b)",
            "ram",
            1.,
            "bare_ram_storage"
        );
        read!(
            r"\bmacbook *(?:air|pro)? *(1[1-8](?:[.,]\d)?)(?! *(?:gb|гб|tb|тб))\b",
            "diagonal",
            25.4,
            "bare_macbook"
        );
        if !m.contains_key("diagonal") {
            if let Some(c) =
                look!(r"\bmacbook\b.{0,32}?\b(1[1-8](?:[.,]\d)?)(?! *(?:gb|гб|tb|тб))\b")
                    .captures(s)
                    .ok()?
            {
                add(m, "diagonal", num(&c[1]) * 25.4, "bare_macbook")
            }
        }
    }
    if has(&[
        "восьмигран",
        "дворник",
        "стеклоочист",
        "зеркало",
        "простын",
        "телескоп",
        "шнек",
        "сверло",
        "катушка",
        "aerotwin",
    ]) {
        for cap in look!(r"(?<![\d.,])(\d{2,4})(?![\d.,])").captures_iter(s) {
            let x = num(&cap.ok()?[1]);
            if (20.0..=3000.).contains(&x) {
                add(
                    m,
                    "length",
                    if x >= 300. { x } else { x * 10. },
                    "bare_context",
                )
            }
        }
    }
    if s.contains("сверло") {
        read!(
            r"(?<![\d.,])(\d{1,2}[.,]\d)(?![\d.,])",
            "length",
            1.,
            "bare_drill"
        );
        for cap in look!(r"(?<![\d.,])(\d{1,2}(?:[.,]\d)?)(?= *(?:мм|mm|[,/]|$))").captures_iter(s)
        {
            let x = num(&cap.ok()?[1]);
            if (1.0..=40.).contains(&x) {
                f.drill.1.push(x)
            }
        }
    }
    if has(&["rtx", "geforce", "5060ti", "5070ti", "5080", "видеокарта"]) {
        read!(
            r"(?<!\d)([468]|1[026]|2[04])(?!\d)",
            "vram",
            1.,
            "bare_vram"
        );
    }
    if m.contains_key("vram") && has(&["видеокарта", "rtx", "geforce", "radeon"]) {
        for r in [
            look!(
                r"(?<!pcie)(?<!pcie )(?<!pci-e)(?<!pci-e )\b(?:rtx|geforce|radeon|rx)? *\d{4} *(?:ti|ти|xt)? +(\d{1,2}) *(?:gb|гб|g)\b"
            ),
            look!(r"\b(\d{1,2}) *(?:gb|гб|g)\b(?=.{0,36}\b(?:видеокарт|rtx|geforce|radeon|gddr))"),
        ] {
            for cap in r.captures_iter(s) {
                f.vram.push(num(&cap.ok()?[1]))
            }
        }
        if f.vram.is_empty() {
            for cap in look!(r"\b(?:rtx|geforce|radeon|rx) *\d{4} *(?:ti|ти|xt)? +(\d{1,2})(?!\d)")
                .captures_iter(s)
            {
                f.vram.push(num(&cap.ok()?[1]))
            }
        }
        f.vram
            .retain(|v| [4., 6., 8., 10., 12., 16., 20., 24., 32., 48.].contains(v))
    }
    if has(&["osram", "лампа", "светодиод"]) {
        read!(r"(?<!\d)([2-9]\d{3}) *k\b", "temperature", 1., "color_temp");
    }
    if has(&["synergetic", "средство для мытья", "для посуды"]) && !m.contains_key("volume")
    {
        for cap in look!(r"(?<![\d.,])(\d+(?:[.,]\d+)?)(?![\d.,])").captures_iter(s) {
            let x = num(&cap.ok()?[1]);
            if (0.1..=10.).contains(&x) {
                add(m, "volume", x * 1000., "bare_liquid")
            }
        }
    }
    if s.contains("телевизор") {
        for v in m.get("length").into_iter().flatten().map(|m| m.value) {
            if (450.0..=2200.).contains(&v) {
                let pos = s.find(&(v / 10.).round_ties_even().to_string());
                let near = pos.map_or_else(|| head(s, 80), |i| window(s, i, i + 1, 80));
                if near.contains("телевизор") {
                    f.extra_diag.push(v)
                }
            }
        }
    }
    Some(())
}
