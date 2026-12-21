use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use regex::{Regex, RegexBuilder};
use std::collections::HashMap;

fn supported(c: char) -> bool {
    // Combining marks and case variants differ between Python's \w and Rust.
    !matches!(c, '\u{0300}'..='\u{036f}' | 'İ' | 'ı' | 'ſ' | '\u{1c}'..='\u{1f}')
        && (matches!(c, '№' | '₽' | '™' | '，' | '（' | '）')
            || c <= '\u{052f}'
            || ('\u{2000}'..='\u{206f}').contains(&c))
}

// Both outputs refer to the same normalized title. Keep one decimal
// separator between digits in a token, but drop it from the compact form.
#[pyfunction]
pub fn tokenize(text: &str) -> Option<(Vec<String>, String)> {
    let mut tokens = Vec::new();
    let mut compact = String::with_capacity(text.len());
    let mut chars = text.char_indices().peekable();
    while let Some((start, c)) = chars.next() {
        if !supported(c) {
            return None;
        }
        let letter = |ch: char| matches!(ch, 'a'..='z' | 'а'..='я' | 'ё');
        let numeric = c.is_ascii_digit();
        if !numeric && !letter(c) {
            if c.is_uppercase() {
                return None;
            }
            continue;
        }
        let mut decimal = false;
        while let Some(&(_, next)) = chars.peek() {
            if (numeric && next.is_ascii_digit()) || (!numeric && letter(next)) {
                chars.next();
            } else if numeric
                && !decimal
                && matches!(next, '.' | ',')
                && chars
                    .clone()
                    .nth(1)
                    .is_some_and(|(_, x)| x.is_ascii_digit())
            {
                chars.next();
                decimal = true;
            } else {
                break;
            }
        }
        let end = chars.peek().map_or(text.len(), |&(i, _)| i);
        let token = &text[start..end];
        compact.extend(token.chars().filter(|ch| !matches!(ch, '.' | ',' | 'ё')));
        tokens.push(if decimal {
            token.replace(',', ".")
        } else {
            token.to_owned()
        });
    }
    Some((tokens, compact))
}

type Unit = (String, String, u64);
pub(super) type Reading = (String, String, String, String);

#[pyclass(frozen)]
pub struct Quantities {
    complex: Regex,
    amount: Regex,
    pub(crate) units: HashMap<String, Unit>,
}

// The built-in table uses factors in thousandths. At most 15 significant
// digits enter from Python's number grammar. Never round through a float.
pub(super) fn scale(raw: &str, milli: u64) -> Option<String> {
    let (whole, fraction) = raw.split_once(['.', ',']).unwrap_or((raw, ""));
    let divisor = 10u128.checked_pow(fraction.len() as u32)?;
    let value = whole
        .parse::<u128>()
        .ok()?
        .checked_mul(divisor)?
        .checked_add(if fraction.is_empty() {
            0
        } else {
            fraction.parse().ok()?
        })?
        .checked_mul(milli as u128)?;
    let base = divisor.checked_mul(1000)?;
    let rest = value % base;
    if rest == 0 {
        return Some((value / base).to_string());
    }
    let width = fraction.len() + 3;
    Some(
        format!("{}.{rest:0width$}", value / base)
            .trim_end_matches('0')
            .to_owned(),
    )
}

#[pymethods]
impl Quantities {
    #[new]
    fn new(complex: &str, amount: &str, units: HashMap<String, Unit>) -> PyResult<Self> {
        let compile = |pattern: &str| {
            RegexBuilder::new(pattern)
                .case_insensitive(true)
                .build()
                .map_err(|e| PyValueError::new_err(e.to_string()))
        };
        Ok(Self {
            complex: compile(complex)?,
            amount: compile(amount)?,
            units,
        })
    }

    pub(super) fn scan(&self, text: &str) -> Option<Vec<Reading>> {
        if !text.chars().all(supported) {
            return None;
        }
        if !text.bytes().any(|b| b.is_ascii_digit()) {
            return Some(vec![]);
        }
        if self.complex.is_match(text) {
            return None;
        }
        let mut out = Vec::new();
        let word = |c: char| c == '_' || c.is_alphanumeric();
        for caps in self.amount.captures_iter(text) {
            let m = caps.get(0)?;
            if text[..m.start()]
                .chars()
                .next_back()
                .is_some_and(|c| word(c) || ".,+-".contains(c))
                || text[m.end()..].chars().next().is_some_and(word)
            {
                continue;
            }
            let symbol = &caps["unit"];
            let (attr, unit, milli) = self
                .units
                .get(symbol)
                .or_else(|| self.units.get(&symbol.to_lowercase()))?;
            let num = &caps["num"];
            // The Python parser resolves year/diagonal ambiguities.
            if attr == "diagonal" && (num.len() == 1 || num.contains(',')) {
                return None;
            }
            out.push((
                attr.clone(),
                scale(num, *milli)?,
                unit.clone(),
                m.as_str().to_owned(),
            ));
        }
        Some(out)
    }
}
