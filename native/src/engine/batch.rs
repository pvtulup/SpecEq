//! Build immutable title evidence and compare it on Rayon workers.
//! A missing outcome means the caller must evaluate that row in Python.
use super::*;
use crate::{
    codes::Codes,
    scan::{scale, tokenize},
};
use fancy_regex::Regex as Pattern;
use std::collections::HashMap;
use std::sync::atomic::{AtomicU64, Ordering};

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
mod product;
pub use product::ProductParser;
mod results;
pub use results::Projection;
mod phones;
mod signatures;
mod units;

#[pyclass(frozen)]
pub struct Title {
    reusable: bool,
    absent_types: AtomicU64,
    raw: String,
    readings: OnceLock<Option<Box<[Spec]>>>,
    context: OnceLock<Option<Box<Facts>>>,
}
#[pymethods]
impl Title {
    #[new]
    #[pyo3(signature=(raw, reusable=false))]
    fn new(raw: String, reusable: bool) -> Self {
        Self {
            reusable,
            absent_types: AtomicU64::new(0),
            raw,
            readings: OnceLock::new(),
            context: OnceLock::new(),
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
    incompatible: Vec<(usize, Option<usize>)>,
}

type ShoeCharts = HashMap<String, HashMap<String, usize>>;
type Conditions = HashMap<String, HashMap<String, String>>;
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
    mobile_family: Regex,
    screen_hint: Regex,
    screen_extra: Regex,
    memory_prefix: Regex,
    memory_suffix: Regex,
    shoe_charts: ShoeCharts,
    color_families: HashMap<String, String>,
    conditions: Conditions,
    attr_filter: regex::RegexSet,
    attributes: Vec<(String, Regex, Vec<String>)>,
    types: Vec<LazyPattern>,
    patterns: HashMap<String, LazyPattern>,
    series: Vec<(String, LazyPattern)>,
    filter: Py<PatternSet>,
}
// A single product rarely needs the comparison grammar. Compile each shared
// pattern once on first use, including when several Rayon workers need it.
struct LazyPattern {
    source: String,
    compiled: OnceLock<Option<Pattern>>,
}

impl LazyPattern {
    fn new(source: String) -> Self {
        Self {
            source,
            compiled: OnceLock::new(),
        }
    }

    fn get(&self) -> Option<&Pattern> {
        self.compiled
            .get_or_init(|| {
                fancy_regex::RegexBuilder::new(&format!(
                    "(?i){}",
                    self.source.replace(r"\d", "[0-9]")
                ))
                .seek(true)
                .build()
                .ok()
            })
            .as_ref()
    }
}

#[pymethods]
impl Batch {
    #[new]
    fn new(
        codes: Py<Codes>,
        scanner: Py<Quantities>,
        brands: Set,
        vocabulary: (
            Vocabulary,
            ShoeCharts,
            HashMap<String, String>,
            Conditions,
            Vec<String>,
        ),
        patterns: HashMap<String, String>,
        series: Vec<(String, String)>,
        filter: Py<PatternSet>,
    ) -> PyResult<Self> {
        let (attributes, shoe_charts, color_families, conditions, types) = vocabulary;
        Ok(Self {
            codes,
            scanner,
            brands,
            filter,
            shoe_charts,
            color_families,
            conditions,
            screen_hint: compile(&patterns["screen_hint"])?,
            screen_extra: compile(&patterns["screen_extra"])?,
            memory_prefix: compile(&patterns["memory_prefix"])?,
            memory_suffix: compile(&patterns["memory_suffix"])?,
            mobile_family: compile(&patterns["mobile_family"])?,
            // Match lowercase hints against one folded title. The original
            // case-insensitive patterns still verify boundaries and capture source text.
            attr_filter: regex::RegexSetBuilder::new(attributes.iter().map(|(key, s, _)| {
                let guard = if key == "clothing_size" {
                    &patterns["apparel_context"]
                } else {
                    patterns.get(&format!("hint_{key}")).unwrap_or(s)
                };
                guard.replace(r"\b", "").replace(r"\d", "[0-9]")
            }))
            // Keep the multilingual prefilter from repeatedly rebuilding DFA states.
            .dfa_size_limit(4 * 1024 * 1024)
            .build()
            .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?,
            attributes: attributes
                .into_iter()
                .map(|(key, s, values)| {
                    let pattern = if matches!(key.as_str(), "color" | "condition") {
                        crate::compile_terms(&s)?
                    } else {
                        compile(&s)?
                    };
                    Ok((key, pattern, values))
                })
                .collect::<PyResult<_>>()?,
            types: types.into_iter().map(LazyPattern::new).collect(),
            patterns: patterns
                .into_iter()
                .map(|(k, s)| (k, LazyPattern::new(s)))
                .collect(),
            series: series
                .into_iter()
                .map(|(k, s)| (k, LazyPattern::new(s)))
                .collect(),
        })
    }
    fn query_specs(&self, text: &str) -> Option<Vec<Spec>> {
        if text.len() > 65536 || !supported_title(text) {
            return None;
        }
        let specs = self.explicit(text)?;
        // The reference parser places device evidence immediately after
        // the accessory, before any subsequent domain fields.
        (!specs.iter().any(|s| s.0 == "device")).then_some(specs)
    }

    // The query arrives after policy masking, just like a title in parse_context.
    fn query_facts(&self, text: &str) -> Option<Facts> {
        if text.len() > 65536 || !supported_title(text) {
            return None;
        }
        self.parse(text, true)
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
            let query = &engine.prepare(query);
            map_rows(&titles, |item| {
                self.rank(engine, query, &expected, item.get(), &options)
            })
        });
        pyo3::types::PyBytes::new(py, &codes)
    }

    /// Outside the LRU, keep transient evidence on its worker. No Python
    /// handle or serial destruction of parsed title data is needed.
    fn uncached_statuses<'py>(
        &self,
        py: Python<'py>,
        engine: &RuleEngine,
        query: &Facts,
        expected: Expected,
        titles: Vec<String>,
        options: Options,
    ) -> Bound<'py, pyo3::types::PyBytes> {
        let codes = py.detach(|| {
            let query = &engine.prepare(query);
            map_rows(&titles, |raw| {
                self.rank(
                    engine,
                    query,
                    &expected,
                    &Title::new(raw.clone(), false),
                    &options,
                )
            })
        });
        pyo3::types::PyBytes::new(py, &codes)
    }
}

impl Batch {
    fn rank(
        &self,
        engine: &RuleEngine,
        query: &PreparedQuery,
        expected: &Expected,
        item: &Title,
        options: &Options,
    ) -> u8 {
        match self.evaluate_one::<false>(engine, query, expected, item, Some(options)) {
            Some(("match", _, _)) => 0,
            Some(("unknown", _, _)) => 1,
            Some(("conflict", _, _)) => 2,
            _ => 3,
        }
    }

    fn evaluate<'a>(
        &self,
        engine: &RuleEngine,
        query: &Facts,
        expected: &Expected,
        titles: &'a [Py<Title>],
        options: Option<&Options>,
    ) -> Vec<Option<Outcome<'a>>> {
        let query = &engine.prepare(query);
        map_rows(titles, |item| {
            self.evaluate_one::<true>(engine, query, expected, item.get(), options)
        })
    }

    // A cached title can be shared by workers. Races only repeat a regex check.
    fn type_marker(&self, item: &Title, index: usize) -> Option<bool> {
        let bit = 1u64.checked_shl(index as u32).unwrap_or(0);
        if item.absent_types.load(Ordering::Relaxed) & bit != 0 {
            return Some(false);
        }
        let found = self.types.get(index)?.get()?.is_match(&item.raw).ok()?;
        if !found && bit != 0 {
            item.absent_types.fetch_or(bit, Ordering::Relaxed);
        }
        Some(found)
    }

    fn evaluate_one<'a, const DETAILS: bool>(
        &self,
        engine: &RuleEngine,
        query: &PreparedQuery,
        expected: &Expected,
        item: &'a Title,
        options: Option<&Options>,
    ) -> Option<Outcome<'a>> {
        let readings = item
            .readings
            .get_or_init(|| {
                if item.raw.len() > 65536 || !supported_title(&item.raw) {
                    return None;
                }
                self.explicit(&item.raw).map(Vec::into_boxed_slice)
            })
            .as_deref()?;
        let original = item.raw.as_str();
        if options.is_some_and(|o| o.memory) && original.contains('/') && phone(original) {
            return None;
        }
        let raw = options.map_or(query.facts.raw.as_str(), |o| o.raw.as_str());
        let (status, checks) =
            explicit_status::<DETAILS>(expected, readings, raw, original, options, self)?;
        if status == "conflict" {
            return Some((status, None, checks));
        }

        // Only rule evaluation needs codes, dimensions and model families.
        // Policy-specific text must never populate the shared title cache.
        let temporary;
        let policy = options.filter(|o| {
            !o.ignored.is_empty()
                && readings
                    .iter()
                    .any(|r| o.ignored.contains(&r.0) && !r.0.starts_with("total_"))
        });
        let t = if item.reusable && policy.is_none() {
            item.context
                .get_or_init(|| {
                    self.parse_context(original, readings, None, true)
                        .map(Box::new)
                })
                .as_deref()?
        } else {
            // Codes, model families and brands can only contradict a
            // corresponding query signal. Never cache a partial context.
            let identity = query.identity;
            temporary =
                self.parse_context(original, readings, policy.map(|o| &o.ignored), identity)?;
            &temporary
        };
        let mut rule = None;
        if !query.facts.raw.is_empty() && !t.raw.is_empty() {
            let plan = engine.build(query, t);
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
            && readings.iter().any(|r| r.0 == "accessory")
            && phone(raw)
            && phone(original)
        {
            rule = Some("accessory")
        }
        if rule.is_none() {
            if let Some(policy) = options {
                for &(hit, veto) in &policy.incompatible {
                    if self.type_marker(item, hit)?
                        && match veto {
                            Some(v) => !self.type_marker(item, v)?,
                            None => true,
                        }
                    {
                        if !self.patterns["bundle"].get()?.is_match(original).ok()? {
                            rule = Some("product_type");
                        }
                        break;
                    }
                }
            }
        }
        let status = if rule.is_some() { "conflict" } else { status };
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

    fn screen_text<'a>(&self, raw: &'a str) -> std::borrow::Cow<'a, str> {
        if self.screen_hint.is_match(raw) {
            return self.screen_extra.replace_all(raw, "$link$lead $monitor");
        }
        std::borrow::Cow::Borrowed(raw)
    }

    fn parse_context(
        &self,
        raw: &str,
        readings: &[Spec],
        ignored: Option<&Set>,
        identity: bool,
    ) -> Option<Facts> {
        let memory = readings.iter().any(|r| r.0 == "ram")
            && (!readings.iter().any(|r| r.0 == "storage") || drive(raw));
        let mut context = self.screen_text(raw);
        for r in readings {
            let mask = memory && matches!(r.0.as_str(), "ram" | "storage")
                || ignored.is_some_and(|keys| keys.contains(&r.0) && !r.0.starts_with("total_"));
            // Repeated substrings require the reference boundary matcher.
            if mask && context.matches(&r.3).count() != 1 {
                return None;
            }
            if mask
                || r.4 != "eq"
                || matches!(
                    r.0.as_str(),
                    "shoe_size"
                        | "diameter"
                        | "fan_size"
                        | "hose_length"
                        | "hose_diameter"
                        | "port_count"
                        | "link_speed"
                )
            {
                context = std::borrow::Cow::Owned(context.replace(&r.3, " "));
            }
        }
        self.parse(context.trim(), identity)
    }
}

fn shoe_status(batch: &Batch, a: &Spec, b: &Spec, raw: &str, title: &str) -> Option<&'static str> {
    if a.2 == b.2 {
        return Some(if a.1 == b.1 { "match" } else { "conflict" });
    }
    let has = |key: &str, text: &str| batch.patterns[key].get()?.is_match(text).ok();
    let either = |key: &str| Some(has(key, raw)? || has(key, title)?);
    let brand = match (either("nike")?, either("adidas")?) {
        (true, false) => "nike",
        (false, true) => "adidas",
        _ => return Some("unknown"),
    };
    if !has(brand, raw)? || !has(brand, title)? || !either("shoes")? || either("kids")? {
        return Some("unknown");
    }
    let gender = match (either("men")?, either("women")?) {
        (true, false) => "men",
        (false, true) => "women",
        _ => return Some("unknown"),
    };
    let chart = batch.shoe_charts.get(&format!("{brand}_{gender}"))?;
    let row = |s: &Spec| chart.get(&format!("{}{}", s.2, s.1));
    Some(match (row(a), row(b)) {
        (Some(x), Some(y)) if x == y => "match",
        (Some(_), Some(_)) => "conflict",
        _ => "unknown",
    })
}

impl Batch {
    // Distinct observations can describe different aspects of one item.
    // Keep this path off the common single-label comparison.
    fn mixed_conditions(&self, expected: &[Spec], readings: &[Spec]) -> Option<&'static str> {
        let distinct = |items: &[Spec]| -> Option<Vec<String>> {
            let mut values: Vec<String> = Vec::new();
            for s in items.iter().filter(|s| s.0 == "condition" && s.4 == "eq") {
                if !values.contains(&s.1) {
                    let row = self.conditions.get(&s.1)?;
                    if values.iter().any(|v| row[v] == "conflict") {
                        return None;
                    }
                    values.push(s.1.clone());
                }
            }
            Some(values)
        };
        if readings.iter().any(|s| s.0 == "condition" && s.4 != "eq")
            || distinct(expected).is_none()
        {
            return Some("unknown");
        }
        let Some(found) = distinct(readings) else {
            return Some("unknown");
        };
        let mut result = "match";
        for spec in expected {
            let row = self.conditions.get(&spec.1)?;
            let positive = found.iter().any(|v| row[v] == "match");
            if !positive && !found.iter().any(|v| row[v] == "conflict") {
                result = "unknown";
            } else if positive == (spec.4 == "ne") {
                return Some("conflict");
            }
        }
        Some(result)
    }

    fn color_status(&self, want: &str, found: &str, exclude: bool) -> &'static str {
        let family = |name: &str| self.color_families.get(name).map(String::as_str);
        if want == found || family(found) == Some(want) {
            if exclude {
                "conflict"
            } else {
                "match"
            }
        } else if family(want) == Some(found)
            || matches!((want, found), ("navy", "dark blue") | ("dark blue", "navy"))
        {
            "unknown"
        } else if exclude {
            "match"
        } else {
            "conflict"
        }
    }
}

fn explicit_status<'a, const DETAILS: bool>(
    expected: &Expected,
    readings: &'a [Spec],
    raw: &str,
    original: &str,
    options: Option<&Options>,
    batch: &Batch,
) -> Option<(&'static str, Vec<Check<'a>>)> {
    let mut checks: Vec<Check> = Vec::with_capacity(if DETAILS { expected.len() } else { 0 });
    let mut conflict = false;
    let mut matched = !expected.is_empty();
    for (attr, left) in expected {
        let mut actual = Vec::new();
        let mut first: Option<&Spec> = None;
        let mut uncertain = false;
        for reading in readings.iter().filter(|v| v.0 == *attr) {
            uncertain |= attr == "shoe_size" && !left.is_empty() && first.is_some();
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
            (_, Some(_)) if attr == "condition" && (uncertain || left.len() > 1) => {
                batch.mixed_conditions(left, readings)?
            }
            _ if uncertain => "unknown",
            (Some(a), Some(b)) if attr == "condition" => {
                match (
                    batch.conditions.get(&a.1)?.get(&b.1)?.as_str(),
                    a.4.as_str(),
                ) {
                    ("match", "eq") | ("conflict", "ne") => "match",
                    ("conflict", "eq") | ("match", "ne") => "conflict",
                    _ => "unknown",
                }
            }
            (None, _) => "match",
            (Some(a), Some(b)) if attr == "color" && left.len() == 1 => {
                batch.color_status(&a.1, &b.1, a.4 == "ne")
            }
            (_, Some(b)) if left.iter().any(|v| v.4 != "eq") => constraint(left, &b.1),
            (Some(a), _) if left.iter().any(|r| r.1 != a.1) => "unknown",
            (Some(a), Some(b))
                if attr == "storage" && ambiguous(a, b, raw, original, &batch.mobile_family) =>
            {
                "unknown"
            }
            (Some(a), Some(b)) if attr == "shoe_size" => {
                if left.len() == 1 {
                    shoe_status(batch, a, b, raw, original)?
                } else {
                    "unknown"
                }
            }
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
            return Some(("conflict", checks));
        }
    }
    if DETAILS && checks.iter().all(|(_, v)| v.is_empty()) {
        checks.clear()
    }
    let status = if conflict {
        "conflict"
    } else if matched {
        "match"
    } else {
        "unknown"
    };
    Some((status, checks))
}

fn drive(text: &str) -> bool {
    rx!(r"(?i)\b(?:ssd|hdd|storage|flash|microsd|накопитель|флешка)\b").is_match(text)
}

// Group positions and uncaptured blockers come from the Python pattern.
fn mobile_family(pattern: &Regex, text: &str) -> Option<usize> {
    let mut family = None;
    for hit in pattern.captures_iter(text) {
        let index = hit.iter().skip(1).position(|m| m.is_some())?;
        if family.is_some_and(|previous| previous != index) {
            return None;
        }
        family = Some(index);
    }
    family
}

fn ambiguous(a: &Spec, b: &Spec, x: &str, y: &str, mobile: &Regex) -> bool {
    let (small, large) = if num(&a.1) <= num(&b.1) {
        (a, b)
    } else {
        (b, a)
    };
    num(&small.1) <= 32.0
        && num(&large.1) >= 64.0
        && !small.3.contains('/')
        && !drive(x)
        && !drive(y)
        && !(small.1 == "32"
            && mobile_family(mobile, x).is_some_and(|f| Some(f) == mobile_family(mobile, y)))
}

fn phone(s: &str) -> bool {
    rx!(r"(?i)\b(?:iphone|айфон|pixel|galaxy|samsung\s+s)\s*\d*").is_match(s)
}
fn head(s: &str, n: usize) -> &str {
    if s.len() <= n {
        return s;
    }
    &s[..s.char_indices().nth(n).map_or(s.len(), |x| x.0)]
}
fn tail(s: &str, n: usize) -> &str {
    if s.len() <= n {
        return s;
    }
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
