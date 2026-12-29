mod codes;
mod engine;
mod normalize;
mod quality;
mod scan;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use regex::{RegexSet, RegexSetBuilder};

#[pyclass(frozen)]
struct PatternSet(RegexSet);

#[pymethods]
impl PatternSet {
    #[new]
    fn new(patterns: Vec<String>) -> PyResult<Self> {
        // Below U+0530 only ASCII decimal digits occur. Avoid expanding
        // Unicode digit classes in every repeated model-number expression.
        RegexSetBuilder::new(patterns.iter().map(|p| p.replace(r"\d", "[0-9]")))
            .case_insensitive(true)
            .build()
            .map(Self)
            .map_err(|e| PyValueError::new_err(e.to_string()))
    }

    fn matches(&self, text: &str) -> Vec<usize> {
        // Python re.I treats dotted and dotless I differently from Rust;
        // Python also accepts four additional whitespace controls. Defer
        // rare scripts to Python to avoid Unicode-version differences.
        if text.chars().any(|c| {
            matches!(c, 'İ' | 'ı' | '\u{1c}'..='\u{1f}')
                || (c > '\u{052f}' && !('\u{2000}'..='\u{206f}').contains(&c))
        }) {
            return (0..self.0.len()).collect();
        }
        self.0.matches(text).into_iter().collect()
    }
}

#[pymodule]
fn speceq_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("API_VERSION", 1)?;
    m.add_function(wrap_pyfunction!(quality::quality_summary, m)?)?;
    m.add_class::<engine::Facts>()?;
    m.add_class::<engine::Batch>()?;
    m.add_class::<engine::ProductParser>()?;
    m.add_class::<engine::Title>()?;
    m.add_class::<engine::Projection>()?;
    m.add_class::<engine::RuleEngine>()?;
    m.add_class::<codes::Codes>()?;
    m.add_class::<normalize::Normalizer>()?;
    m.add_function(wrap_pyfunction!(scan::tokenize, m)?)?;
    m.add_class::<scan::Quantities>()?;
    m.add_class::<PatternSet>()
}

// Unicode word boundaries force the regex engine off its DFA on non-ASCII
// titles. Consume delimiters instead, then reuse the right one for the next
// term. The named captures still contain just the original words.
fn compile_terms(pattern: &str) -> PyResult<regex::Regex> {
    let inner = pattern
        .strip_prefix(r"\b")
        .and_then(|p| p.strip_suffix(r"\b"))
        .ok_or_else(|| PyValueError::new_err("expected a bounded term pattern"))?;
    compile(&format!(r"(?:^|\W){inner}(?:$|\W)"))
}

fn term_matches<'a>(
    pattern: &'a regex::Regex,
    text: &'a str,
) -> impl Iterator<Item = (usize, regex::Match<'a>)> {
    let mut start = 0;
    std::iter::from_fn(move || {
        let c = pattern.captures_at(text, start)?;
        let (index, word) = c
            .iter()
            .skip(1)
            .enumerate()
            .find_map(|(i, m)| m.map(|w| (i, w)))?;
        start = word.end();
        Some((index, word))
    })
}

fn compile(pattern: &str) -> PyResult<regex::Regex> {
    regex::RegexBuilder::new(&pattern.replace(r"\d", "[0-9]"))
        .case_insensitive(true)
        .build()
        .map_err(|e| PyValueError::new_err(e.to_string()))
}

// Use the native boundary grammar only where word and decimal classes
// agree with Python. Other scripts take the complete Python path.
fn supported_title(text: &str) -> bool {
    text.chars().all(|c| {
        matches!(c,
            ' '..='~' | '\t' | 'а'..='я' | 'А'..='Я' | 'ё' | 'Ё'
            // Latin-1 letters plus the remaining German and Polish letters.
            // Keep combining marks and special case folds (İ, ı, ſ) on Python.
            | 'À'..='Ö' | 'Ø'..='ö' | 'ø'..='ÿ' | 'ẞ'
            | 'Ą' | 'ą' | 'Ć' | 'ć' | 'Ę' | 'ę' | 'Ł' | 'ł'
            | 'Ń' | 'ń' | 'Ś' | 'ś' | 'Ź' | 'ź' | 'Ż' | 'ż'
            | '⅓' | '⅔' | '×' | '№' | '–' | '‑' | '—' | '″' | '′' | '«' | '»' | '“' | '”'
            | '·' | '°' | '•' | '®' | '…' | '，' | '（' | '）' | '₽' | '™'
            | '’' | '‘' | '【' | '】' | '¡' | '¿' | '´' | '±' | '¨' | '≥' | '≤'
            | '€' | '¢' | '●' | '★' | '☆' | '│' | '─' | '？' | 'º' | 'ª'
            | '\u{2063}' | '\u{a0}'
        )
    })
}
