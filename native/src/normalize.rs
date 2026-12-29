use crate::{compile, scan::scale, supported_title};
use pyo3::prelude::*;
use regex::{Captures, Regex};
use std::collections::HashMap;

type Names = HashMap<String, String>;

#[pyclass(frozen)]
pub struct Normalizer {
    words: Names,
    keyboard: HashMap<u32, u32>,
    lookalikes: HashMap<u32, u32>,
    variants: Names,
    units: Names,
    colors: Vec<String>,
    phone: Regex,
    gpu: Regex,
    color: Regex,
    amount: Regex,
    multiplier: Regex,
    dimensions: fancy_regex::Regex,
    separator: Regex,
    black: Regex,
    slash: fancy_regex::Regex,
}

fn translate(text: &str, table: &HashMap<u32, u32>) -> String {
    text.chars()
        .map(|c| {
            table
                .get(&(c as u32))
                .and_then(|&v| char::from_u32(v))
                .unwrap_or(c)
        })
        .collect()
}

impl Normalizer {
    fn word<'a>(&'a self, raw: &'a str) -> &'a str {
        if raw.is_empty()
            || !raw
                .chars()
                .all(|c| matches!(c, 'a'..='z' | 'A'..='Z' | 'а'..='я' | 'А'..='Я' | 'ё' | 'Ё'))
        {
            return raw;
        }
        // Keep short ASCII words on the stack, including capitalized catalog words.
        if raw.len() <= 32 && raw.is_ascii() {
            let mut buf = [0u8; 32];
            let key = &mut buf[..raw.len()];
            key.copy_from_slice(raw.as_bytes());
            key.make_ascii_lowercase();
            return self
                .words
                .get(std::str::from_utf8(key).unwrap())
                .map_or(raw, String::as_str);
        }
        let key = raw.to_lowercase();
        if let Some(name) = self.words.get(&key) {
            return name;
        }
        if key.is_ascii() {
            return raw;
        }
        let alt = if key.len() >= 8 && key.chars().all(|c| matches!(c, 'а'..='я')) {
            translate(&key, &self.keyboard)
        } else if key.bytes().any(|b| b.is_ascii_lowercase()) {
            translate(&key, &self.lookalikes)
        } else {
            return raw;
        };
        self.words.get(&alt).map_or(raw, String::as_str)
    }

    fn amount(&self, text: &str) -> Option<String> {
        let mut out = String::new();
        let mut last = 0;
        for caps in self.amount.captures_iter(text) {
            let m = caps.get(0)?;
            if text[..m.start()]
                .chars()
                .next_back()
                .is_some_and(|c| c.is_alphanumeric() || "_.,-".contains(c))
            {
                continue;
            }
            let tail = &text[m.end()..];
            // All shorter unit prefixes also end inside the word (e.g. "9 white").
            if tail
                .chars()
                .next()
                .is_some_and(|c| c.is_alphanumeric() || c == '_')
            {
                continue;
            }
            let unit = self.units.get(&caps[2].to_lowercase())?;
            if matches!(unit.as_str(), " W" | " kW")
                && tail
                    .trim_start()
                    .strip_prefix(['-', '–'])
                    .unwrap_or(tail)
                    .trim_start()
                    .starts_with(|c: char| c.is_ascii_digit())
            {
                continue;
            }
            out.push_str(&text[last..m.start()]);
            out.push_str(&scale(&caps[1], 1000)?);
            out.push_str(unit);
            last = m.end();
        }
        if last == 0 {
            return Some(text.to_owned());
        }
        out.push_str(&text[last..]);
        Some(out)
    }
}

#[pymethods]
impl Normalizer {
    #[new]
    fn new(
        words: Names,
        translations: (HashMap<u32, u32>, HashMap<u32, u32>),
        variants: Names,
        units: Names,
        colors: Vec<String>,
        patterns: (String, String, String, String),
    ) -> PyResult<Self> {
        let pattern = |p: &str| {
            fancy_regex::Regex::new(&format!(r"(?i){}", p.replace(r"\d", "[0-9]")))
                .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))
        };
        Ok(Self {
            words,
            keyboard: translations.0,
            lookalikes: translations.1,
            variants,
            units,
            colors,
            phone: compile(&patterns.0)?,
            color: crate::compile_terms(&patterns.1)?,
            amount: compile(&patterns.2)?,
            gpu: compile(r"\b(rtx|gtx)\s*([0-9]{4})\b")?,
            dimensions: pattern(&patterns.3)?,
            separator: compile(r" *[хx×*] *")?,
            black: compile(r"\bчерн\.( |$)")?,
            slash: pattern(r"(?<=\d) */ *(?=\d)")?,
            multiplier: compile(r"[0-9] *[xх×*] *[0-9]")?,
        })
    }

    fn batch(&self, py: Python<'_>, titles: Vec<String>) -> Vec<Option<String>> {
        py.detach(|| crate::engine::map_rows(&titles, |title| self.normalize(title)))
    }

    pub(crate) fn normalize(&self, text: &str) -> Option<String> {
        if !supported_title(text) {
            return None;
        }
        let mut words = String::with_capacity(text.len());
        let mut start = 0;
        for (i, c) in text.char_indices() {
            if !c.is_alphanumeric() && c != '_' {
                words.push_str(self.word(&text[start..i]));
                words.push(c);
                start = i + c.len_utf8();
            }
        }
        words.push_str(self.word(&text[start..]));
        let phones = self.phone.replace_all(&words, |cap: &Captures| {
            let family = cap["family"].to_lowercase();
            let mut out = self
                .words
                .get(&family)
                .map_or_else(|| "Galaxy S".to_owned(), |name| format!("{name} "));
            out.push_str(&cap["number"]);
            if let Some(m) = cap.name("variant") {
                let key = m.as_str().replace(' ', "").to_lowercase();
                out.push(' ');
                if let Some(name) = self.variants.get(&key) {
                    out.push_str(name);
                } else {
                    let mut chars = key.chars();
                    if let Some(c) = chars.next() {
                        out.extend(c.to_uppercase());
                    }
                    out.push_str(chars.as_str());
                }
            }
            out
        });
        let gpu = self.gpu.replace_all(&phones, |cap: &Captures| {
            format!("{} {}", cap[1].to_uppercase(), &cap[2])
        });
        let expanded = if gpu.contains('.') {
            self.black.replace_all(&gpu, "Black$1")
        } else {
            std::borrow::Cow::Borrowed(gpu.as_ref())
        };
        let mut text = std::borrow::Cow::Borrowed(expanded.as_ref());
        let mut last = 0;
        let mut out = String::new();
        for (index, word) in crate::term_matches(&self.color, &expanded) {
            out.push_str(&expanded[last..word.start()]);
            out.push_str(self.colors.get(index)?);
            last = word.end();
        }
        if last > 0 {
            out.push_str(&expanded[last..]);
            text = std::borrow::Cow::Owned(out);
        }
        if self.multiplier.is_match(&text) {
            let mut out = String::with_capacity(text.len());
            let mut last = 0;
            for m in self.dimensions.find_iter(text.as_ref()) {
                let m = m.ok()?;
                out.push_str(&text[last..m.start()]);
                out.push_str(&self.separator.replace_all(m.as_str(), " × "));
                last = m.end();
            }
            out.push_str(&text[last..]);
            text = std::borrow::Cow::Owned(out);
        }
        if text.contains(" /") || text.contains("/ ") {
            return self.amount(&self.slash.try_replacen(text.as_ref(), 0, "/").ok()?);
        }
        self.amount(&text)
    }
}
