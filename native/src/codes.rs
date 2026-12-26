use crate::{compile, supported_title};
use pyo3::prelude::*;
use regex::Regex;
use std::collections::{HashMap, HashSet};

#[pyclass(frozen)]
pub struct Codes {
    stop: HashSet<String>,
    prefixes: HashSet<String>,
    letters: HashMap<u32, u32>,
    number: Regex,
    chunk: Regex,
    memory: Regex,
    unit: Regex,
    under: Regex,
    measure: Regex,
    pair: Regex,
    compound: Vec<Regex>,
}

impl Codes {
    pub(crate) fn normalize(&self, raw: &str) -> String {
        // Every caller has already established that a digit is present.
        raw.chars()
            .filter_map(|ch| {
                let lower = match ch {
                    'ё' | 'Ё' => 'е',
                    _ => ch.to_lowercase().next()?,
                };
                let c = self
                    .letters
                    .get(&(lower as u32))
                    .and_then(|&v| char::from_u32(v))
                    .unwrap_or(lower);
                c.is_ascii_alphanumeric()
                    .then_some(if c == 'o' { '0' } else { c })
            })
            .collect()
    }
}

#[pymethods]
impl Codes {
    #[new]
    fn new(
        stop: HashSet<String>,
        prefixes: HashSet<String>,
        letters: HashMap<u32, u32>,
        patterns: HashMap<String, String>,
        compounds: Vec<String>,
    ) -> PyResult<Self> {
        let pattern = |name: &str| {
            patterns.get(name).ok_or_else(|| {
                pyo3::exceptions::PyValueError::new_err(format!("missing {name} pattern"))
            })
        };
        Ok(Self {
            stop,
            prefixes,
            letters,
            number: compile(pattern("number")?)?,
            chunk: compile(pattern("chunk")?)?,
            memory: compile(&format!(r"^(?:{})$", pattern("memory")?))?,
            unit: compile(&format!(r"^(?:{})$", pattern("unit")?))?,
            measure: compile(pattern("measure")?)?,
            under: compile(pattern("under")?)?,
            pair: compile(pattern("pair")?)?,
            compound: compounds
                .iter()
                .map(|p| compile(p))
                .collect::<PyResult<_>>()?,
        })
    }

    pub(crate) fn extract(&self, text: &str) -> Option<HashSet<String>> {
        if !supported_title(text) {
            return None;
        }
        let mut codes = HashSet::new();
        if !text.bytes().any(|b| b.is_ascii_digit()) {
            return Some(codes);
        }
        if text.contains('№') {
            for cap in self.number.captures_iter(text) {
                codes.insert(cap[1].to_owned());
            }
        }
        for m in self.chunk.find_iter(text) {
            let raw = m.as_str();
            if (raw.len() < 4 && raw.bytes().all(|b| b.is_ascii_digit()))
                || !raw.bytes().any(|b| b.is_ascii_digit())
                || self.memory.is_match(raw)
                || self.unit.is_match(raw)
            {
                continue;
            }
            let key = self.normalize(raw);
            if key.len() < 2 || self.stop.contains(&key) {
                continue;
            }
            if key.bytes().all(|b| b.is_ascii_digit()) {
                let left = &text[..m.start()];
                let start = left.char_indices().rev().nth(9).map_or(0, |(i, _)| i);
                if key.len() < 4
                    || self.measure.is_match(&text[m.end()..])
                    || self.under.is_match(&left[start..])
                    || (key.len() == 4 && ("1990"..="2035").contains(&key.as_str()))
                {
                    continue;
                }
            }
            codes.insert(key);
        }
        // A multi-part identifier must contain a whitespace-separated number.
        if !text
            .as_bytes()
            .windows(3)
            .any(|w| w[0].is_ascii_whitespace() && w[1].is_ascii_digit() && w[2].is_ascii_digit())
            && !text.contains('\u{a0}')
        {
            return Some(codes);
        }
        for cap in self.pair.captures_iter(text) {
            if !self.prefixes.contains(&cap[1].to_lowercase()) {
                continue;
            }
            let key = self.normalize(&cap[0]);
            if key.bytes().any(|b| b.is_ascii_alphabetic()) && !self.stop.contains(&key) {
                codes.insert(key);
            }
        }
        for pattern in &self.compound {
            for cap in pattern.captures_iter(text) {
                let raw: String = cap.iter().skip(1).flatten().map(|m| m.as_str()).collect();
                let key = self.normalize(&raw);
                if key.bytes().any(|b| b.is_ascii_alphabetic())
                    && !self.stop.contains(&key)
                    && !self.unit.is_match(&raw)
                {
                    codes.insert(key);
                }
            }
        }
        Some(codes)
    }
}
