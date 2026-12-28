//! Structured catalog titles. The Python parser supplies its pattern tables.
//! A missing row asks the caller to use the reference grammar for that title.
use super::*;
use pyo3::types::PyTuple;

type Object = Py<PyAny>;
type Names = HashMap<String, String>;

#[pyclass(frozen)]
pub struct ProductParser {
    batch: Py<Batch>,
    classes: (Object, Object),
    brands: Names,
    known: Names,
    categories: Vec<(String, Regex)>,
    category_filter: regex::RegexSet,
    re: HashMap<String, Regex>,
    special: HashMap<String, LazyPattern>,
}

struct Product {
    category: Option<String>,
    brand: Option<String>,
    model: Option<String>,
    series: Option<String>,
    target: Option<String>,
    specs: Vec<Spec>,
    sku: Option<String>,
}

#[pymethods]
impl ProductParser {
    #[new]
    fn new(
        batch: Py<Batch>,
        classes: (Object, Object),
        names: (Names, Names),
        categories: Vec<(String, String)>,
        patterns: Names,
        special: Names,
    ) -> PyResult<Self> {
        let category_filter = regex::RegexSetBuilder::new(categories.iter().map(|(_, p)| p))
            .case_insensitive(true)
            .build()
            .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?;
        Ok(Self {
            batch,
            classes,
            brands: names.0,
            known: names.1,
            category_filter,
            categories: categories
                .into_iter()
                .map(|(key, p)| Ok((key, compile(&format!(r"\b(?:{p})\b"))?)))
                .collect::<PyResult<_>>()?,
            re: patterns
                .into_iter()
                .map(|(k, p)| Ok((k, compile(&p)?)))
                .collect::<PyResult<_>>()?,
            special: special
                .into_iter()
                .map(|(k, p)| (k, LazyPattern::new(p)))
                .collect(),
        })
    }

    fn parse_clean(
        &self,
        py: Python<'_>,
        normalizer: &crate::normalize::Normalizer,
        raw: &str,
        clean: &str,
    ) -> PyResult<Option<Object>> {
        let product = py.detach(|| self.read_clean(normalizer, raw, clean));
        product
            .map(|(title, p)| self.project(py, raw, &title, p, None))
            .transpose()
    }

    fn batch_clean(
        &self,
        py: Python<'_>,
        normalizer: &crate::normalize::Normalizer,
        rows: Vec<String>,
    ) -> PyResult<Vec<Option<Object>>> {
        let products = py.detach(|| {
            map_rows(&rows, |raw| {
                // Supported characters are NFC-stable. Combining marks and
                // zero-width spaces fall back to Python through supported_title.
                if raw.trim().len() != raw.len()
                    || raw.contains("  ")
                    || raw.contains(['\t', '\u{a0}'])
                {
                    let clean = raw.split_whitespace().collect::<Vec<_>>().join(" ");
                    self.read_clean(normalizer, raw, &clean)
                } else {
                    self.read_clean(normalizer, raw, raw)
                }
            })
        });
        // Spec is frozen. Share identical evidence (including the original
        // source and operator) only within this bounded block of titles.
        let mut evidence = HashMap::new();
        rows.iter()
            .zip(products)
            .map(|(raw, p)| {
                p.map(|(title, p)| self.project(py, raw, &title, p, Some(&mut evidence)))
                    .transpose()
            })
            .collect()
    }
}

fn unique<T: Eq>(mut values: impl Iterator<Item = T>) -> Option<T> {
    let first = values.next()?;
    values.all(|v| v == first).then_some(first)
}

impl ProductParser {
    fn read_clean(
        &self,
        normalizer: &crate::normalize::Normalizer,
        raw: &str,
        clean: &str,
    ) -> Option<(String, Product)> {
        let title = normalizer.normalize(clean)?;
        let product = self.read(raw, &title)?;
        Some((title, product))
    }

    fn project(
        &self,
        py: Python<'_>,
        raw: &str,
        title: &str,
        p: Product,
        mut evidence: Option<&mut HashMap<Spec, Object>>,
    ) -> PyResult<Object> {
        let specs = p
            .specs
            .into_iter()
            .map(|s| {
                let Some(cache) = evidence.as_deref_mut() else {
                    return self.classes.0.call1(py, s);
                };
                if let Some(obj) = cache.get(&s) {
                    return Ok(obj.clone_ref(py));
                }
                let obj = self.classes.0.call1(py, &s)?;
                cache.insert(s, obj.clone_ref(py));
                Ok(obj)
            })
            .collect::<PyResult<Vec<_>>>()?;
        self.classes.1.call1(
            py,
            (
                raw,
                title,
                p.category,
                p.brand,
                p.model,
                p.series,
                p.target,
                PyTuple::new(py, specs)?,
                p.sku,
            ),
        )
    }

    fn sku(&self, raw: &str, scope: &str) -> Option<String> {
        let mut labels = self.re["label"]
            .captures_iter(raw)
            .filter_map(|c| c.get(1))
            .map(|m| m.as_str())
            .filter(|s| s.bytes().any(|b| b.is_ascii_digit()))
            .peekable();
        if labels.peek().is_some() {
            return unique(labels).map(str::to_owned);
        }
        if !scope
            .bytes()
            .any(|b| b.is_ascii_uppercase() || !b.is_ascii())
            || scope.bytes().filter(u8::is_ascii_digit).take(2).count() < 2
        {
            return None;
        }
        unique(
            self.re["token"]
                .find_iter(scope)
                .map(|m| m.as_str())
                .filter(|s| {
                    (6..=64).contains(&s.chars().count())
                        && !s.chars().any(char::is_lowercase)
                        && s.chars().filter(|c| c.is_uppercase()).take(2).count() == 2
                        && s.bytes().filter(u8::is_ascii_digit).take(2).count() == 2
                        && !self.re["non_sku"].is_match(s)
                }),
        )
        .map(str::to_owned)
    }

    fn devices(&self, title: &str) -> Option<Vec<String>> {
        let mut devices: Vec<_> = self.re["android"]
            .find_iter(title)
            .filter(|m| !rx!(r"(?i)^\s+(?:GB|TB|W|Hz)\b").is_match(&title[m.end()..]))
            .map(|m| m.as_str().to_owned())
            .collect();
        for m in self.batch.get().patterns["device"].get()?.find_iter(title) {
            let m = m.ok()?;
            let mut name = m.as_str().trim_start_matches("Samsung ").to_owned();
            if name.starts_with('S') && !name.starts_with("Samsung") {
                name.insert_str(0, "Galaxy ");
            }
            let after = &title[m.end()..];
            if name.starts_with("Galaxy") && rx!(r"(?i)^\s*FE\b").is_match(after) {
                name.push_str(" FE");
            } else if after.starts_with('+') {
                name.push_str(" Plus");
            }
            devices.push(name);
        }
        if devices.is_empty() {
            if let Some((_, model, variants)) = signatures::galaxy(&title.to_lowercase()) {
                let mut name = format!("Galaxy {}", model.to_uppercase());
                for v in variants {
                    name.push(' ');
                    name.push_str(match v.as_str() {
                        "fe" => "FE",
                        "plus" => "Plus",
                        "ultra" => "Ultra",
                        _ => return None,
                    });
                }
                devices.push(name);
            }
        }
        Some(devices)
    }

    fn brand(&self, scope: &str, category: Option<&str>, device: Option<&str>) -> Option<String> {
        let accessory = category == Some("accessory");
        let pc = matches!(category, Some("laptop" | "desktop"));
        let mut brands: std::collections::HashSet<&str> = self.re["brand"]
            .find_iter(scope)
            .filter_map(|m| {
                self.brands
                    .get(&m.as_str().to_lowercase())
                    .map(String::as_str)
            })
            .collect();
        let inferred =
            device
                .and_then(|d| d.split_whitespace().next())
                .map(|family| match family {
                    "Galaxy" => "Samsung",
                    "iPhone" => "Apple",
                    "Pixel" => "Google",
                    other => other,
                });
        if accessory {
            if let Some(target) = inferred {
                brands.remove(target);
            }
        }
        if brands.contains("Xiaomi") {
            brands.remove("Redmi");
            brands.remove("POCO");
        }
        if pc {
            brands.retain(|name| !matches!(*name, "AMD" | "Intel" | "NVIDIA"));
        }
        if !accessory && !pc && brands.is_empty() {
            let lower = scope.to_lowercase();
            // On supported titles \w consists of letters, ASCII digits and '_'.
            let separators = |c: char| !(c.is_alphabetic() || c.is_ascii_digit() || c == '_');
            for word in lower.split(separators).filter(|w| !w.is_empty()) {
                if let Some(b) = self.known.get(word) {
                    brands.insert(b);
                }
            }
            if lower.contains("redmi book") {
                brands.insert("Redmibook");
            }
            if lower.contains("bambu lab") {
                brands.insert("Bambu");
            }
            if brands.is_empty() && category == Some("phone") {
                return inferred
                    .filter(|n| matches!(*n, "Samsung" | "Apple" | "Google"))
                    .map(str::to_owned);
            }
        }
        unique(brands.into_iter()).map(str::to_owned)
    }

    fn bundle<'a>(&self, title: &'a str) -> Option<(&'a str, Option<Spec>)> {
        let first = match self.special["extra"].get()?.captures(title).ok()? {
            Some(m) => Some(m),
            None => self.special["included"].get()?.captures(title).ok()?,
        };
        let Some(first) = first else {
            return Some((title, None));
        };
        let start = first.get(0)?.start();
        let base = &title[..start];
        if self.re["accessory"].is_match(base) || self.devices(base)?.is_empty() {
            return Some((title, None));
        }
        let mut items = Vec::new();
        let mut end = start;
        let mut current = Some(first);
        while let Some(c) = current {
            items.push(
                ["case", "charger", "cable", "protector"]
                    .into_iter()
                    .find(|k| c.name(k).is_some())?,
            );
            end += c.get(0)?.as_str().len();
            current = self.special["next_extra"]
                .get()?
                .captures(&title[end..])
                .ok()?;
        }
        // Trailing GTIN, MPN and SKU labels need the Python identifier grammar.
        if !title[end..].trim_matches([' ', '.', ',']).is_empty() {
            return None;
        }
        items.sort_unstable();
        Some((
            base,
            Some(spec(
                "bundle",
                &items.join(" + "),
                "",
                title[start..end].trim(),
            )),
        ))
    }

    fn read(&self, raw: &str, title: &str) -> Option<Product> {
        if raw.len() > 65536 || !supported_title(raw) || !supported_title(title) {
            return None;
        }
        let (title, bundle) = self.bundle(title)?;
        let series = unique(self.re["series"].find_iter(title).map(|m| m.as_str()));
        let devices = self.devices(title)?;
        let has_device = !devices.is_empty();
        let device = if has_device && !self.special["multi"].get()?.is_match(title).ok()? {
            unique(devices.into_iter())
        } else {
            None
        };
        let accessory = self.re["accessory"].is_match(title);
        let categories: Vec<_> = self
            .category_filter
            .matches(title)
            .into_iter()
            .map(|i| &self.categories[i])
            .filter(|(_, r)| r.is_match(title))
            .map(|(k, _)| k.as_str())
            .collect();
        let cpu: Vec<_> = self.re["cpu"]
            .find_iter(title)
            .map(|m| m.as_str())
            .collect();
        let gpu: Vec<_> = self.re["gpu"]
            .find_iter(title)
            .map(|m| m.as_str())
            .collect();
        let category = if accessory {
            Some("accessory")
        } else if series.is_some() || categories.contains(&"laptop") {
            Some("laptop")
        } else if self.re["desktop"].is_match(title) {
            Some("desktop")
        } else if has_device {
            Some("phone")
        } else if categories.is_empty() && cpu.is_empty() != gpu.is_empty() {
            Some(if cpu.is_empty() {
                "graphics_card"
            } else {
                "processor"
            })
        } else {
            unique(categories.into_iter())
        };
        let model = match category {
            Some("phone") => device.as_deref(),
            Some("ssd") => {
                let hits = self.special["ssd"]
                    .get()?
                    .find_iter(title)
                    .map(|m| m.map(|v| v.as_str()))
                    .collect::<Result<Vec<_>, _>>()
                    .ok()?;
                unique(hits.into_iter())
            }
            Some("processor") => unique(cpu.iter().copied()),
            Some("graphics_card") => unique(gpu.iter().copied()),
            _ => None,
        };
        let scope = |s: &'_ str| {
            if accessory {
                self.re["for"].find(s).map_or(s.len(), |m| m.start())
            } else {
                s.len()
            }
        };
        let brand = self.brand(&title[..scope(title)], category, device.as_deref());
        let sku = self.sku(raw, &raw[..scope(raw)]);
        let model_end = model.and_then(|m| title.find(m).map(|i| i + m.len()));
        let mut specs = self.batch.get().explicit(title)?;
        // Python emits device evidence immediately after the accessory group.
        if specs.iter().any(|s| s.0 == "device") && specs.iter().any(|s| s.0 == "shoe_size") {
            specs.sort_by_key(|s| s.0 == "shoe_size");
        }
        memory(title, model_end, &mut specs);
        for (attr, values) in [("cpu", cpu), ("gpu", gpu)] {
            specs.extend(values.into_iter().map(|v| spec(attr, v, "", v)));
        }
        for m in self.re["resolution"].find_iter(title) {
            let v = m.as_str();
            if v.contains('×')
                && !matches!(
                    category,
                    Some("monitor" | "laptop" | "television" | "phone")
                )
            {
                continue;
            }
            specs.push(spec("resolution", &v.to_uppercase(), "", v));
        }
        if category == Some("laptop") && !specs.iter().any(|s| s.0 == "diagonal") {
            for c in self.special["inch"].get()?.captures_iter(title) {
                let c = c.ok()?;
                specs.push(spec("diagonal", &c[1].replace(',', "."), "in", &c[1]));
            }
        }
        if category == Some("phone")
            && !specs
                .iter()
                .any(|s| matches!(s.0.as_str(), "ram" | "storage"))
        {
            for c in
                look!(r"(?<![\w/])(\d{1,2})/(64|128|256|512|1024)(?![\w/])").captures_iter(title)
            {
                let c = c.ok()?;
                if Some(c.get(1)?.end()) != model_end {
                    if !matches!(&c[1], "4" | "6" | "8" | "12" | "16" | "24") {
                        continue;
                    }
                    specs.push(spec("ram", &c[1], "GB", &c[0]));
                }
                specs.push(spec("storage", &c[2], "GB", &c[0]));
            }
        }
        specs.extend(bundle);
        Some(Product {
            category: category.map(str::to_owned),
            brand,
            model: model.map(str::to_owned),
            series: series.map(str::to_owned),
            target: if accessory { device } else { None },
            specs,
            sku,
        })
    }
}

fn spec(attr: &str, value: &str, unit: &str, source: &str) -> Spec {
    (
        attr.into(),
        value.into(),
        unit.into(),
        source.into(),
        "eq".into(),
    )
}

fn memory(text: &str, model_end: Option<usize>, specs: &mut Vec<Spec>) {
    let mut offsets = HashMap::new();
    specs.retain_mut(|s| {
        if !matches!(s.0.as_str(), "ram" | "storage") {
            return true;
        }
        let slash = s.3.find('/');
        let offset = offsets
            .entry((slash.is_some() && s.0 == "ram", s.3.clone()))
            .or_insert(0);
        let mut pos = *offset;
        let start = loop {
            let Some(i) = text[pos..].find(&s.3) else {
                return true;
            };
            let start = pos + i;
            if start == 0 || !text.as_bytes()[start - 1].is_ascii_digit() {
                break start;
            }
            pos = start + text[start..].chars().next().unwrap().len_utf8();
        };
        *offset = start + s.3.len();
        if let Some(i) = slash {
            return s.0 != "ram" || Some(start + i) != model_end;
        }
        let before = tail(&text[..start], 36).trim_end();
        let after = text[*offset..].trim_start();
        let attr = if s.0 != "ram"
            && rx!(r"(?i)\b(?:SSD|HDD|storage|накопитель)\s*:?$").is_match(before)
        {
            "storage"
        } else if rx!(r"(?i)\b(?:VRAM|GDDR[- ]?[3-7]X?)$").is_match(before)
            || rx!(r"(?i)^(?:VRAM|GDDR[- ]?[3-7]X?)\b").is_match(after)
        {
            "vram"
        } else if rx!(r"(?i)^(?:RAM|(?:LP[- ]?)?DDR[- ]?[2-5][XLT]?)\b").is_match(after) {
            "ram"
        } else if rx!(r"(?i)\b(?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:ti|super|xtx?))?$").is_match(before)
        {
            "vram"
        } else if s.0 == "ram"
            || rx!(r"(?i)\b(?:LP[- ]?)?DDR[- ]?[2-5][XLT]?(?:-\d{4,5})?$").is_match(before)
        {
            "ram"
        } else if rx!(r"(?i)^(?:SSD|HDD)\b").is_match(after) {
            "storage"
        } else {
            return true;
        };
        if attr != s.0 {
            s.0 = attr.to_owned();
        }
        true
    });
}
