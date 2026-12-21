//! Immutable snapshots of Python parser output. The binding copies values once
//! per cache entry, so worker threads need no Python references.
use super::*;
use std::collections::{HashMap, HashSet};
pub type Set = HashSet<String>;
pub type Phone = (String, String, Vec<String>);
pub type Series = Vec<(String, Vec<String>)>;

#[derive(FromPyObject)]
pub struct Tables {
    pub variants: HashMap<Phone, HashSet<Vec<String>>>,
    pub groups: Vec<Set>,
    pub wear_words: Vec<String>,
    pub known: Set,
    pub stop: Set,
}
#[derive(FromPyObject)]
pub struct Measure {
    pub value: f64,
    pub context: String,
}

#[derive(Default, FromPyObject)]
pub struct Parsed {
    pub text: String,
    pub raw: String,
    pub compact: String,
    pub tokens: Vec<String>,
    pub measures: HashMap<String, Vec<Measure>>,
    pub dimensions: Vec<Vec<f64>>,
    pub tires: HashSet<(u32, u32, u32)>,
    pub diopters: Vec<f64>,
    pub codes: Set,
    pub sim: String,
}
#[derive(Default, FromPyObject)]
#[pyo3(from_item_all)]
pub struct Features {
    pub phones: Vec<Option<Phone>>,
    pub series: Series,
    pub brands: Set,
    pub models: Set,
    pub tv_gen: String,
    pub ratios: Vec<(String, String)>,
    pub layers: Vec<i32>,
    pub suffix: Vec<String>,
    pub vram: Vec<f64>,
    pub wear: (Vec<f64>, Vec<String>),
    pub weights: Vec<f64>,
    pub counts: Vec<u32>,
    pub tv: Vec<u32>,
    pub extra_diag: Vec<f64>,
    pub drill: (Vec<f64>, Vec<f64>),
    pub slash: Vec<(String, String)>,
    pub ranges: Vec<(u32, u32)>,
    pub bike: Option<(String, f64)>,
    pub rim: Option<(String, f64)>,
    pub formats: Vec<String>,
    pub sheets: Vec<u32>,
}
// These substring tests are shared by all comparisons involving this text.
// Keep them beside the parsed evidence to avoid rescanning long titles.
pub(super) struct Hints {
    pub supported: bool,
    pub snack: bool,
    pub screen: bool,
    pub paper: bool,
    pub subscription: bool,
    pub memory: bool,
    pub current: bool,
    pub size: bool,
    pub furniture: bool,
    pub filter: bool,
}

impl Facts {
    pub(super) fn from_parts(base: Parsed, f: Features) -> Self {
        let text = &base.text;
        static TERMS: OnceLock<regex::RegexSet> = OnceLock::new();
        let terms = TERMS.get_or_init(|| {
            regex::RegexSet::new([
                "чипс|палоч|bombbar",                    // snack
                "телевизор|монитор|tv",                  // screen
                "бумага|лист|принтер|cartblank",         // paper
                "подпис|плюс|сберпрайм|premier|окко",    // subscription
                "оператив|память|ram|ddr|dimm|kingston", // memory
                "заряд|аккумулятор|volat|ибп",           // current
                "салфет|полотен|одеж|перчат|подгуз",     // size
                "тумба|шкаф|стол|полка",                 // furniture
                "аквафор",                               // filter
            ])
            .expect("static category patterns")
        });
        let hits = terms.matches(text);
        let hints = Hints {
            supported: supported_title(text),
            snack: hits.matched(0),
            screen: hits.matched(1),
            paper: hits.matched(2),
            subscription: hits.matched(3),
            memory: hits.matched(4),
            current: hits.matched(5),
            size: hits.matched(6),
            furniture: hits.matched(7),
            filter: hits.matched(8),
        };
        Self { base, f, hints }
    }
}

#[pyclass(frozen)]
pub struct Facts {
    pub(super) hints: Hints,
    pub base: Parsed,
    pub f: Features,
}
#[pymethods]
impl Facts {
    #[new]
    fn new(base: Parsed, f: Features) -> PyResult<Self> {
        if f.phones.len() != 3
            || f.series
                .iter()
                .any(|(name, v)| v.is_empty() || name == "playstation" && v.len() != 2)
            || base.codes.iter().chain(&f.models).any(|s| !s.is_ascii())
        {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "invalid model features",
            ));
        }
        Ok(Self::from_parts(base, f))
    }
}
impl std::ops::Deref for Facts {
    type Target = Parsed;
    fn deref(&self) -> &Parsed {
        &self.base
    }
}
impl Facts {
    pub fn has(&self, s: &str) -> bool {
        self.text.contains(s)
    }
    pub fn any(&self, terms: &[&str]) -> bool {
        any(&self.text, terms)
    }
    pub fn token(&self, s: &str) -> bool {
        self.tokens.iter().any(|a| a == s)
    }
    pub fn vals(&self, k: &str) -> Vec<f64> {
        self.measures
            .get(k)
            .into_iter()
            .flatten()
            .map(|m| m.value)
            .collect()
    }
    pub fn same_phone(&self, t: &Self) -> bool {
        self.f
            .phones
            .iter()
            .zip(&t.f.phones)
            .any(|(a, b)| a.is_some() && a == b)
    }
    pub fn laptop(&self) -> bool {
        self.has("macbook") || self.has("apple") && self.any(&["ноутбук", "laptop", "macos"])
    }
    pub fn tv_box(&self) -> bool {
        self.any(&["tv box", "mi box", "тв приставка", "тв-приставка"])
    }
}

pub fn num(s: &str) -> f64 {
    s.replace(',', ".").parse().unwrap_or_default()
}

pub fn digits(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())
}

pub fn alpha(s: &str) -> bool {
    !s.is_empty() && s.chars().all(char::is_alphabetic)
}

pub fn captures<'a>(r: &Regex, s: &'a str) -> Vec<&'a str> {
    r.captures_iter(s)
        .filter_map(|m| Some(m.get(1)?.as_str()))
        .collect()
}

pub fn first<'a>(r: &Regex, s: &'a str) -> Option<&'a str> {
    Some(r.captures(s)?.get(1)?.as_str())
}

pub fn both(a: &Facts, b: &Facts, w: &str) -> bool {
    a.has(w) && b.has(w)
}

pub fn differing(a: &[f64], b: &[f64], tol: f64) -> bool {
    !a.is_empty() && !b.is_empty() && !a.iter().any(|x| b.iter().any(|y| (x - y).abs() <= tol))
}
