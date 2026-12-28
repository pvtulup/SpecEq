//! Ordered rule evaluation. Workers only borrow immutable Rust evidence.
macro_rules! rx {
    ($pattern:literal) => {{
        static RE: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
        RE.get_or_init(|| {
            regex::Regex::new(&$pattern.replace(r"\d", "[0-9]")).expect("static pattern")
        })
    }};
}
mod batch;
pub use batch::{Batch, ProductParser, Projection, Title};
mod categories;
mod facts;
mod identifiers;
mod measures;
mod models;
mod semantic;
use crate::{
    compile,
    scan::{Quantities, Reading},
    supported_title, PatternSet,
};
use categories::*;
pub use facts::Facts;
use facts::*;
use identifiers::*;
use measures::*;
use models::*;
use pyo3::prelude::*;
use rayon::{prelude::*, ThreadPool, ThreadPoolBuilder};
use regex::Regex;
use std::sync::OnceLock;

#[pyclass(frozen)]
struct Plan {
    #[pyo3(get)]
    complete: bool,
    #[pyo3(get)]
    hit: Option<usize>,
}

type Row = (String, Plan, Option<Vec<Reading>>, Vec<usize>);

static POOL: OnceLock<Option<(u32, ThreadPool)>> = OnceLock::new();

pub fn map_rows<'a, R: Sync, T: Send, F: Fn(&'a R) -> T + Sync>(rows: &'a [R], f: F) -> Vec<T> {
    let sequential = || rows.iter().map(&f).collect();
    if rows.len() < 32 {
        return sequential();
    }
    let pool = POOL.get_or_init(|| {
        let n = std::env::var("SPECEQ_THREADS")
            .ok()
            .and_then(|v| v.parse::<usize>().ok())
            .filter(|&n| n > 0)
            .unwrap_or(4)
            .min(std::thread::available_parallelism().map_or(1, usize::from));
        if n == 1 {
            return None;
        }
        ThreadPoolBuilder::new()
            .num_threads(n)
            .build()
            .ok()
            .map(|p| (std::process::id(), p))
    });
    match pool {
        Some((pid, p)) if *pid == std::process::id() => {
            // Keep work stealing for small pools. In larger pools avoid paying
            // for a regex scratch buffer per worker on a single short batch.
            let grain = if p.current_num_threads() > 8 {
                (rows.len() / 4).min(64)
            } else {
                1
            };
            p.install(|| rows.par_iter().with_min_len(grain).map(&f).collect())
        }
        _ => sequential(),
    }
}

fn any(text: &str, terms: &[&str]) -> bool {
    terms.iter().any(|w| text.contains(w))
}

#[pyclass(frozen)]
pub struct RuleEngine {
    tables: Tables,
    order: Vec<String>,
    ddr: Regex,
    resolution: Regex,
    ratio: Regex,
    oil: Regex,
    plane: Regex,
    camera: Regex,
    cartridge: Regex,
    semantic: Regex,
    count: Regex,
    wear: Vec<String>,
    month: Regex,
    year: Regex,
    half_year: Regex,
    kit: Regex,
    capacity: Regex,
    size: Regex,
    current: Regex,
}

// Test numeric boundaries without consuming separators shared by two matches.
fn values<'a>(rx: &Regex, text: &'a str, resolution: bool) -> Vec<(&'a str, &'a str)> {
    rx.captures_iter(text)
        .filter_map(|cap| {
            let m = cap.get(0)?;
            if text[..m.start()].ends_with(|c: char| c.is_ascii_digit()) {
                return None;
            }
            if text[m.end()..].starts_with(|c: char| {
                if resolution {
                    matches!(c,'a'..='z'|'а'..='я')
                } else {
                    c.is_ascii_digit()
                }
            }) {
                return None;
            }
            Some((cap.get(1)?.as_str(), cap.get(2).map_or("", |x| x.as_str())))
        })
        .collect()
}

fn pixels(text: &str) -> Vec<(&str, &str)> {
    rx!(r"\b([1-9]\d{3})\s*[xх×]\s*([1-9]\d{2,3})(?:px)?\b")
        .captures_iter(text)
        .filter_map(|c| {
            let tail = &text[c.get(0)?.end()..];
            if rx!(r"^\s*(?:mm|cm|мм|см)\b").is_match(tail) {
                return None;
            }
            Some((c.get(1)?.as_str(), c.get(2)?.as_str()))
        })
        .collect()
}

fn disjoint<T: PartialEq>(a: &[T], b: &[T]) -> bool {
    !a.is_empty() && !b.is_empty() && !a.iter().any(|x| b.contains(x))
}

fn numbers(rx: &Regex, text: &str) -> Vec<u32> {
    rx.captures_iter(text)
        .filter_map(|c| {
            if text[..c.get(0)?.start()].ends_with(|ch: char| ch.is_ascii_digit()) {
                return None;
            }
            c[1].parse().ok()
        })
        .collect()
}

// These guards depend only on the query. Evaluate them once per block,
// keeping the same ordered rule loop for scalar and batched comparisons.
struct PreparedQuery<'a> {
    facts: &'a Facts,
    semantic: bool,
    plane: bool,
    ring: bool,
    camera: bool,
    context_dimension: bool,
    wear: bool,
    thread: bool,
    weight: bool,
    pack_count: bool,
    count: bool,
    identity: bool,
}

impl RuleEngine {
    fn generations(&self, text: &str) -> Vec<u8> {
        self.ddr
            .captures_iter(text)
            .filter_map(|cap| {
                cap.iter()
                    .skip(1)
                    .flatten()
                    .next()
                    .and_then(|m| m.as_str().as_bytes().first().copied())
            })
            .collect()
    }

    fn prepare<'a>(&self, facts: &'a Facts) -> PreparedQuery<'a> {
        let q = facts.text.as_str();
        PreparedQuery {
            facts,
            semantic: !q.is_ascii() || self.semantic.is_match(q),
            plane: self.plane.is_match(q),
            ring: q.contains("кольц") && !any(q, &["попсокет", "ремешок"]),
            camera: self.camera.is_match(q) && !any(q, &["смартфон", "phone"]),
            context_dimension: any(
                q,
                &["коврик", "ковер", "простын", "зеркало", "кофр", "телескоп"],
            ),
            wear: self.wear.iter().any(|s| q.contains(s)),
            thread: any(q, &["кран", "bugatti", "муфтов"]),
            weight: any(
                q,
                &[
                    "киноа",
                    "корм",
                    "рис",
                    "греч",
                    "сахар",
                    "мука",
                    "чипс",
                    "печенье",
                    "воблер",
                ],
            ),
            pack_count: any(q, &["шт", "уп", "порц", "линз", "x", "х"]),
            count: self.count.is_match(q),
            identity: !facts.codes.is_empty()
                || !facts.f.brands.is_empty()
                || !facts.f.phones.is_empty()
                || !facts.f.series.is_empty()
                || !facts.f.suffix.is_empty(),
        }
    }

    fn months(&self, text: &str) -> Vec<u32> {
        let mut vals = numbers(&self.month, text);
        vals.extend(numbers(&self.year, text).into_iter().map(|n| n * 12));
        if self.half_year.is_match(text) {
            vals.push(6);
        }
        vals
    }

    fn sizes<'a>(&self, text: &'a str) -> Vec<&'a str> {
        self.size.find_iter(text).map(|m| m.as_str()).collect()
    }

    fn amps(&self, text: &str) -> Vec<f64> {
        self.current
            .captures_iter(text)
            .filter_map(|c| {
                let before = &text[..c.get(0)?.start()];
                if before.ends_with(['.', ',']) {
                    return None;
                }
                c[1].replace(',', ".").parse().ok()
            })
            .collect()
    }

    fn current_conflict(&self, q: &str, t: &str) -> bool {
        let a = self.amps(q);
        if a.is_empty() {
            return false;
        }
        let b = self.amps(t);
        !b.is_empty()
            && !a
                .iter()
                .any(|&x| b.iter().any(|&y| (x - y).abs() <= 0.05_f64.max(x * 0.02)))
    }

    fn build(&self, query: &PreparedQuery, b: &Facts) -> Plan {
        let a = query.facts;
        let q = a.text.as_str();
        let t = b.text.as_str();
        if !a.hints.supported || !b.hints.supported {
            return Plan {
                complete: false,
                hit: None,
            };
        }
        if (a.hints.snack || b.hints.snack)
            && !a.f.counts.is_empty()
            && a.f.counts.iter().any(|n| b.f.counts.contains(n))
            && overlap("weight", &a.f.weights, &b.f.weights)
        {
            return Plan {
                complete: true,
                hit: None,
            };
        }
        let tv = a.hints.screen || b.hints.screen;
        for (i, key) in self.order.iter().enumerate() {
            let verdict = match key.as_str() {
                "semantic" => {
                    (query.semantic || any(t, &["держатель", "телевизор"]))
                        && semantic::conflict(a, b, &self.tables)
                }
                "sim" => sim(a, b),
                "phone" => a.f.phones.iter().any(Option::is_some) && phone(a, b, &self.tables),
                "series" => series(a, b, &self.tables),
                "ddr" => {
                    q.contains("ddr")
                        && t.contains("ddr")
                        && disjoint(&self.generations(q), &self.generations(t))
                }
                "resolution" => {
                    (tv || q.contains("monitor") || t.contains("monitor"))
                        && (q.contains(['x', 'х', '×']) && disjoint(&pixels(q), &pixels(t))
                            || q.contains('k')
                                && t.contains('k')
                                && disjoint(
                                    &values(&self.resolution, q, true),
                                    &values(&self.resolution, t, true),
                                ))
                }
                "ratio" => {
                    if q.matches(':').count() <= 1 && t.matches(':').count() <= 1 {
                        q.contains(':')
                            && t.contains(':')
                            && disjoint(
                                &values(&self.ratio, q, false),
                                &values(&self.ratio, t, false),
                            )
                    } else {
                        disjoint(&a.f.ratios, &b.f.ratios)
                    }
                }
                "paper" => {
                    (q.contains("туалетн") || (a.hints.paper || b.hints.paper)) && paper(a, b)
                }
                "model_suffix" => q.contains("se") && suffix(a, b),
                "slash_model" => {
                    (q.contains('/') && t.contains('/'))
                        && (!(a.tv_box() && b.tv_box())
                            && a.tokens
                                .iter()
                                .any(|s| s.chars().count() >= 4 && !digits(s) && b.token(s))
                            && disjoint(&a.f.slash, &b.f.slash))
                }
                "tire" => tire(a, b),
                "tire_index" => {
                    !a.tires.is_empty() && !b.tires.is_empty() && disjoint(&indices(q), &indices(t))
                }
                "oil" => {
                    q.contains('w')
                        && t.contains('w')
                        && disjoint(&values(&self.oil, q, false), &values(&self.oil, t, false))
                }
                "diopter" => differing(&a.diopters, &b.diopters, 0.01),
                "dimension" => dimension(a, b),
                "measure" => measure(a, b),
                "context_dimension" => query.context_dimension && context_dimension(a, b),
                "drill_bit" => {
                    (q.contains("сверло") && t.contains("сверло"))
                        && differing(&a.f.drill.0, &b.f.drill.1, 0.05)
                }
                "size" => {
                    query.wear
                        && (disjoint(&a.f.wear.0, &b.f.wear.0)
                            || disjoint(&a.f.wear.1, &b.f.wear.1))
                }
                "thread" => query.thread && thread(q, t),
                "bike_tire" => {
                    (q.contains("покрыш") && q.contains("велосипед"))
                        && matches!((&a.f.bike, &b.f.rim), (Some((x, y)), Some((u, v))) if x != u || (y - v).abs() > 0.03)
                }
                "diameter" => {
                    (q.contains("диаметр") && t.contains("диаметр"))
                        && differing(&diameters(a), &diameters(b), 0.05)
                }
                "wiper" => {
                    (any(q, &["aerotwin", "дворник"]) || t.contains("стеклоочист")) && wiper(a, b)
                }
                "subscription" => {
                    (a.hints.subscription || b.hints.subscription)
                        && disjoint(&self.months(q), &self.months(t))
                }
                "ram_kit" => {
                    q.contains('x') && (a.hints.memory || b.hints.memory) && {
                        let wanted = numbers(&self.kit, q);
                        !wanted.is_empty()
                            && numbers(&self.kit, t).is_empty()
                            && numbers(&self.capacity, t)
                                .iter()
                                .any(|size| wanted.contains(size))
                    }
                }
                "explicit_weight" => query.weight && explicit_weight(a, b),
                "current" => (a.hints.current || b.hints.current) && self.current_conflict(q, t),
                "pack_count" => query.pack_count && pack(a, b),
                "size_token" => {
                    (a.hints.size || b.hints.size) && disjoint(&self.sizes(q), &self.sizes(t))
                }
                "explicit_tv_diagonal" => {
                    (tv) && (!a.tv_box() && !b.tv_box() && disjoint(&a.f.tv, &b.f.tv))
                }
                "furniture_size" => (a.hints.furniture || b.hints.furniture) && furniture(a, b),
                "category_requirement" => {
                    (query.plane && !t.contains("рубанок"))
                        || (query.ring && !any(t, &["попсокет", "ремешок", "кольц", "ring"]))
                        || (query.camera && !any(t, &["камер", "camera", "webcam", "видеонаблюд"]))
                }
                "filter_cartridge" => {
                    (a.hints.filter || b.hints.filter)
                        && any(q, &["кристалл", "crystal", "eco", "h pro"])
                        && self.cartridge.is_match(t)
                }
                "count" => query.count && count(a, b),
                "brand" => brand(a, b, &self.tables),
                "same_brand_model" => same_brand(a, b, &self.tables),
                "generic_code" => generic(a, b, &self.tables),
                "known_brand_code" => known(a, b, &self.tables),
                "shared_context_code" => shared(a, b, &self.tables),
                _ => {
                    return Plan {
                        complete: false,
                        hit: None,
                    }
                }
            };
            if verdict {
                return Plan {
                    complete: true,
                    hit: Some(i),
                };
            }
        }
        Plan {
            complete: true,
            hit: None,
        }
    }
}

#[pymethods]
impl RuleEngine {
    #[new]
    fn new(order: Vec<String>, ddr: &str, wear: Vec<String>, tables: Tables) -> PyResult<Self> {
        Ok(Self {
            order,
            tables,
            wear,
            ddr: compile(ddr)?,
            month: compile(r"(\d{1,2})\s*(?:мес(?:яц(?:ев|а)?)?|month|months)\b")?,
            year: compile(r"(\d{1,2})\s*(?:год|года|лет|year|years)\b")?,
            half_year: compile(r"\bпол\s+года\b")?,
            size: compile(r"\b(?:xs|s|m|l|xl|xxl|xxxl)\b")?,
            kit: compile(r"[2-8]\s*x\s*(\d{1,3})\s*(?:gb|гб)\b")?,
            capacity: compile(r"(\d{1,3})\s*(?:gb|гб)\b")?,
            current: compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:a|а)\b")?,
            resolution: compile(r"([248])\s*k")?,
            ratio: compile(r"(\d{1,2})\s*:\s*(\d{1,3})")?,
            oil: compile(r"\b(\d{1,2})\s*w\s*[- ]\s*(\d{2})\b")?,
            plane: compile(r"\bрубанок\b")?,
            camera: compile(r"\bкамера\b")?,
            cartridge: compile(r"\b[вb]\s*15\b|\bb15\b")?,
            semantic: compile(concat!(
                "play|ps|lady|kids|sber|ryzen|aa|grand|borcam|deko|cybex|",
                "airpods|freebuds|soundcore|liberty|anker|global|freeclip|",
                "earbuds|tv box|silk|macbook|sacd|jbl|watch|amd|edifier|baseus|",
                "tcl",
            ))?,
            count: compile(concat!(
                "в|in|день|дня|дней|day|smartbar|батончик|туалетн|лезви|",
                "ветмедин|дезодорант|акс|axe|чипс|нори|чай|пакет|предм|перс|",
                "капсул|рулон|табл|ящик",
            ))?,
        })
    }

    fn evaluate(&self, query: &Facts, title: &Facts) -> Plan {
        self.build(&self.prepare(query), title)
    }
    fn batch(
        &self,
        py: Python<'_>,
        query: &Facts,
        titles: Vec<String>,
        facts: Vec<Py<Facts>>,
        quantities: &Quantities,
        attributes: &PatternSet,
    ) -> PyResult<Vec<Row>> {
        if titles.len() != facts.len() {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "inconsistent batch lengths",
            ));
        }
        let rows: Vec<_> = titles.iter().zip(facts.iter().map(|p| p.get())).collect();
        Ok(py.detach(|| {
            let prepared = self.prepare(query);
            map_rows(&rows, |(title, data)| {
                (
                    data.raw.clone(),
                    self.build(&prepared, data),
                    quantities.scan(title),
                    attributes.matches(title),
                )
            })
        }))
    }
}
