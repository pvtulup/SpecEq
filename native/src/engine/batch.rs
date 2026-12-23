//! Build immutable title evidence and compare it on Rayon workers.
//! A missing outcome means the caller must evaluate that row in Python.
use super::*;
use crate::{
    codes::Codes,
    scan::{scale, tokenize},
};
use fancy_regex::Regex as Pattern;
use std::collections::HashMap;

macro_rules! look {
    ($pattern:literal) => {{
        static R: OnceLock<Pattern> = OnceLock::new();
        R.get_or_init(|| {
            fancy_regex::RegexBuilder::new(&$pattern.replace(r"\d", "[0-9]"))
                .seek(true)
                .build()
                .expect("static pattern")
        })
    }};
}
mod explicit;
mod parse;
mod results;
pub use results::Projection;
mod phones;
mod signatures;
mod units;

struct Evidence {
    title: Facts,
    readings: Vec<Spec>,
}

#[pyclass(frozen)]
pub struct Title {
    raw: String,
    data: OnceLock<Option<Evidence>>,
}
#[pymethods]
impl Title {
    #[new]
    fn new(raw: String) -> Self {
        Self {
            raw,
            data: OnceLock::new(),
        }
    }
}

#[derive(FromPyObject)]
struct Options {
    raw: String,
    ignored: Set,
    tolerance: Set,
    attributes: Set,
    memory: bool,
}

type Vocabulary = Vec<(String, String, Vec<String>)>;
// Attribute, canonical value, unit, original evidence and operator.
type Spec = (String, String, String, String, String);
type Expected = Vec<(String, Vec<Spec>)>;
type Check<'a> = (&'static str, Vec<&'a Spec>);
type Outcome<'a> = (&'static str, Option<String>, Vec<Check<'a>>);

#[pyclass(frozen)]
pub struct Batch {
    codes: Py<Codes>,
    scanner: Py<Quantities>,
    brands: Set,
    attributes: Vec<(String, Regex, Vec<String>)>,
    patterns: HashMap<String, Pattern>,
    series: Vec<(String, Pattern)>,
    filter: Py<PatternSet>,
}
fn pattern(s: &str) -> PyResult<Pattern> {
    fancy_regex::RegexBuilder::new(&format!("(?i){}", s.replace(r"\d", "[0-9]")))
        .seek(true)
        .build()
        .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))
}

#[pymethods]
impl Batch {
    #[new]
    fn new(
        codes: Py<Codes>,
        scanner: Py<Quantities>,
        brands: Set,
        attributes: Vocabulary,
        patterns: HashMap<String, String>,
        series: Vec<(String, String)>,
        filter: Py<PatternSet>,
    ) -> PyResult<Self> {
        Ok(Self {
            codes,
            scanner,
            brands,
            filter,
            attributes: attributes
                .into_iter()
                .map(|(key, s, values)| Ok((key, compile(&s)?, values)))
                .collect::<PyResult<_>>()?,
            patterns: patterns
                .into_iter()
                .map(|(k, s)| Ok((k, pattern(&s)?)))
                .collect::<PyResult<_>>()?,
            series: series
                .into_iter()
                .map(|(k, s)| Ok((k, pattern(&s)?)))
                .collect::<PyResult<_>>()?,
        })
    }
    fn compare(
        &self,
        py: Python<'_>,
        engine: &RuleEngine,
        query: &Facts,
        expected: Expected,
        titles: Vec<Py<Title>>,
        options: Option<Options>,
    ) -> PyResult<Py<PyAny>> {
        let rows = py.detach(|| self.evaluate(engine, query, &expected, &titles, options.as_ref()));
        Ok(rows.into_pyobject(py)?.into_any().unbind())
    }

    /// One byte per title, in input order. 3 requests the Python fallback.
    fn statuses<'py>(
        &self,
        py: Python<'py>,
        engine: &RuleEngine,
        query: &Facts,
        expected: Expected,
        titles: Vec<Py<Title>>,
        options: Options,
    ) -> Bound<'py, pyo3::types::PyBytes> {
        let codes = py.detach(|| {
            map_rows(&titles, |item| {
                match self.evaluate_one::<false>(
                    engine,
                    query,
                    &expected,
                    item.get(),
                    Some(&options),
                ) {
                    Some(("match", _, _)) => 0,
                    Some(("unknown", _, _)) => 1,
                    Some(("conflict", _, _)) => 2,
                    _ => 3,
                }
            })
        });
        pyo3::types::PyBytes::new(py, &codes)
    }
}

impl Batch {
    fn evaluate<'a>(
        &self,
        engine: &RuleEngine,
        query: &Facts,
        expected: &Expected,
        titles: &'a [Py<Title>],
        options: Option<&Options>,
    ) -> Vec<Option<Outcome<'a>>> {
        map_rows(titles, |item| {
            self.evaluate_one::<true>(engine, query, expected, item.get(), options)
        })
    }

    fn evaluate_one<'a, const DETAILS: bool>(
        &self,
        engine: &RuleEngine,
        query: &Facts,
        expected: &Expected,
        item: &'a Title,
        options: Option<&Options>,
    ) -> Option<Outcome<'a>> {
        let evidence = item.data.get_or_init(|| self.prepare(&item.raw)).as_ref()?;
        let mut title = &evidence.title;
        let masked;
        if let Some(policy) = options {
            if policy.memory && item.raw.contains('/') && phone(&item.raw) {
                return None;
            }
            if evidence
                .readings
                .iter()
                .any(|r| policy.ignored.contains(&r.0) && !r.0.starts_with("total_"))
            {
                let mut raw = item.raw.clone();
                for r in &evidence.readings {
                    if policy.ignored.contains(&r.0) && !r.0.starts_with("total_") {
                        // Repeated substrings require the reference boundary matcher.
                        if raw.matches(&r.3).count() != 1 {
                            return None;
                        }
                        raw = raw.replace(&r.3, " ");
                    } else if r.4 != "eq" || r.0 == "shoe_size" {
                        raw = raw.replace(&r.3, " ")
                    }
                }
                masked = self.parse(raw.trim())?;
                title = &masked;
            }
        }
        decide::<DETAILS>(engine, query, expected, evidence, title, &item.raw, options)
    }

    fn prepare(&self, raw: &str) -> Option<Evidence> {
        if !supported_title(raw) || raw.len() > 65536 {
            return None;
        }
        let readings = self.explicit(raw)?;
        let mut context = std::borrow::Cow::Borrowed(raw);
        for r in &readings {
            if r.4 != "eq" || r.0 == "shoe_size" {
                context = std::borrow::Cow::Owned(context.replace(&r.3, " "));
            }
        }
        let title = self.parse(context.trim())?;
        Some(Evidence { title, readings })
    }
}

fn ambiguous(a: &Spec, b: &Spec, x: &str, y: &str) -> bool {
    let drive = rx!(r"(?i)\b(?:ssd|hdd|flash|microsd|накопитель|флешка)\b");
    let (small, large) = if num(&a.1) <= num(&b.1) {
        (a, b)
    } else {
        (b, a)
    };
    num(&small.1) <= 32.0
        && num(&large.1) >= 64.0
        && !small.3.contains('/')
        && !drive.is_match(x)
        && !drive.is_match(y)
}

fn phone(s: &str) -> bool {
    rx!(r"(?i)\b(?:iphone|айфон|pixel|galaxy|samsung\s+s)\s*\d*").is_match(s)
}
fn decide<'a, const DETAILS: bool>(
    engine: &RuleEngine,
    q: &Facts,
    expected: &Expected,
    row: &'a Evidence,
    t: &Facts,
    original: &str,
    options: Option<&Options>,
) -> Option<Outcome<'a>> {
    let raw = options.map_or(q.raw.as_str(), |o| o.raw.as_str());
    let mut checks: Vec<Check> = Vec::with_capacity(if DETAILS { expected.len() } else { 0 });
    let mut conflict = false;
    let mut matched = !expected.is_empty();
    for (attr, left) in expected {
        let mut actual = Vec::new();
        let mut first: Option<&Spec> = None;
        let mut uncertain = false;
        for reading in row.readings.iter().filter(|v| v.0 == *attr) {
            let reference = first.get_or_insert(reading);
            uncertain |= reading.4 != "eq" || reading.1 != reference.1;
            if DETAILS {
                actual.push(reading);
            } else if uncertain {
                break;
            }
        }
        let status = match (left.first(), first) {
            (_, None) => "unknown",
            _ if uncertain => "unknown",
            (None, _) => "match",
            (_, Some(b)) if left.iter().any(|v| v.4 != "eq") => constraint(left, &b.1),
            (Some(a), _) if left.iter().any(|r| r.1 != a.1) => "unknown",
            (Some(a), Some(b)) if attr == "storage" && ambiguous(a, b, raw, original) => "unknown",
            (Some(a), Some(b)) if a.1 == b.1 => "match",
            _ => "conflict",
        };
        // Preserve arbitrary-precision Decimal tolerance and its audit trail.
        if status == "conflict" && options.is_some_and(|o| o.tolerance.contains(attr)) {
            return None;
        }
        conflict |= status == "conflict";
        matched &= status == "match";
        if DETAILS {
            checks.push((status, actual));
        } else if conflict {
            return Some(("conflict", None, checks));
        }
    }
    if DETAILS && checks.iter().all(|(_, v)| v.is_empty()) {
        checks.clear()
    }
    if conflict {
        return Some(("conflict", None, checks));
    }
    let mut rule = None;
    if !q.raw.is_empty() && !t.raw.is_empty() {
        let plan = engine.build(q, t);
        if !plan.complete {
            return None;
        }
        rule = plan.hit.map(|i| engine.order[i].as_str());
    }
    let has = |k: &str| {
        options.map_or_else(
            || expected.iter().any(|(s, v)| s == k && !v.is_empty()),
            |o| o.attributes.contains(k),
        )
    };
    if rule == Some("measure")
        && (has("mass") || has("volume"))
        && look!(r"(?<!\w)[+-]\d|\d+[.,]\d{7,}")
            .is_match(original)
            .ok()?
        || rule == Some("dimension") && (has("total_mass") || has("total_volume"))
    {
        rule = None
    }
    if !has("accessory")
        && row.readings.iter().any(|r| r.0 == "accessory")
        && phone(raw)
        && phone(original)
    {
        rule = Some("accessory")
    }
    let status = if rule.is_some() {
        "conflict"
    } else if matched {
        "match"
    } else {
        "unknown"
    };
    Some((
        status,
        if DETAILS {
            rule.map(str::to_owned)
        } else {
            None
        },
        checks,
    ))
}

fn head(s: &str, n: usize) -> &str {
    &s[..s.char_indices().nth(n).map_or(s.len(), |x| x.0)]
}
fn tail(s: &str, n: usize) -> &str {
    &s[s.char_indices()
        .rev()
        .nth(n)
        .map_or(0, |(i, c)| i + c.len_utf8())..]
}

// Built-in amounts are canonical non-negative decimals, without leading or
// trailing fractional zeroes. Compare lengths first to avoid float rounding.
fn decimal_key(v: &str) -> (usize, &str) {
    (v.find('.').unwrap_or(v.len()), v)
}

fn constraint(left: &[Spec], actual: &str) -> &'static str {
    let status = |ok| if ok { "match" } else { "conflict" };
    if left.iter().any(|s| s.4 == "ne") {
        return if left.len() == 1 {
            status(actual != left[0].1)
        } else {
            "unknown"
        };
    }
    if left.iter().any(|s| s.4 == "any") {
        return if left.len() == 2 && left.iter().all(|s| s.4 == "any") {
            status(left.iter().any(|s| s.1 == actual))
        } else {
            "unknown"
        };
    }
    let lower = left
        .iter()
        .filter(|s| matches!(s.4.as_str(), "ge" | "gt"))
        .map(|s| decimal_key(&s.1))
        .max();
    let upper = left
        .iter()
        .filter(|s| matches!(s.4.as_str(), "le" | "lt"))
        .map(|s| decimal_key(&s.1))
        .min();
    if let (Some(a), Some(b)) = (lower, upper) {
        if a > b
            || a == b
                && left
                    .iter()
                    .any(|s| matches!(s.4.as_str(), "gt" | "lt") && s.1 == a.1)
        {
            return "unknown";
        }
    }
    let value = decimal_key(actual);
    status(left.iter().all(|s| {
        let bound = decimal_key(&s.1);
        match s.4.as_str() {
            "ge" => value >= bound,
            "gt" => value > bound,
            "le" => value <= bound,
            "lt" => value < bound,
            _ => value == bound,
        }
    }))
}
