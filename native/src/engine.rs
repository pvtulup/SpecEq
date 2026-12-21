//! Evaluate text-only rules without the GIL. The plan retains undecided
//! Python checks in their original order, up to the first proven conflict.
use crate::{
    compile,
    scan::{Quantities, Reading},
    supported_title, PatternSet,
};
use pyo3::{prelude::*, types::PyTuple};
use rayon::{prelude::*, ThreadPool, ThreadPoolBuilder};
use regex::Regex;
use std::sync::OnceLock;

#[pyclass(frozen)]
struct Plan {
    pending: Vec<usize>,
    #[pyo3(get)]
    hit: Option<usize>,
}

#[pymethods]
impl Plan {
    // All Python callbacks stay on the caller's thread, preserving ContextVar
    // state, short-circuiting and exception order. Workers only use Rust data.
    fn resolve(
        &self,
        checks: &Bound<'_, PyTuple>,
        q: &Bound<'_, PyAny>,
        t: &Bound<'_, PyAny>,
    ) -> PyResult<Option<usize>> {
        for &i in &self.pending {
            if checks.get_item(i)?.call1((q, t))?.is_truthy()? {
                return Ok(Some(i));
            }
        }
        Ok(self.hit)
    }
}

type Row = (String, Plan, Option<Vec<Reading>>, Vec<usize>);

static POOL: OnceLock<Option<(u32, ThreadPool)>> = OnceLock::new();

pub fn map_rows<T: Send, F: Fn(&str) -> T + Sync>(rows: &[String], f: F) -> Vec<T> {
    let sequential = || rows.iter().map(|s| f(s)).collect();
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
            p.install(|| rows.par_iter().map(|s| f(s)).collect())
        }
        _ => sequential(),
    }
}

fn any(text: &str, terms: &[&str]) -> bool {
    terms.iter().any(|w| text.contains(w))
}

#[pyclass(frozen)]
pub struct RuleEngine {
    order: Vec<String>,
    ddr: Regex,
    resolution: Regex,
    ratio: Regex,
    oil: Regex,
    plane: Regex,
    camera: Regex,
    cartridge: Regex,
    semantic: Regex,
    phone: Regex,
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

    fn category(&self, q: &str, t: &str) -> bool {
        (self.plane.is_match(q) && !t.contains("рубанок"))
            || (q.contains("кольц")
                && !any(q, &["попсокет", "ремешок"])
                && !any(t, &["попсокет", "ремешок", "кольц", "ring"]))
            || (self.camera.is_match(q)
                && !any(q, &["смартфон", "phone"])
                && !any(t, &["камер", "camera", "webcam", "видеонаблюд"]))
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

    fn build(&self, q: &str, t: &str) -> Plan {
        if !supported_title(q) || !supported_title(t) {
            return Plan {
                pending: (0..self.order.len()).collect(),
                hit: None,
            };
        }
        let either = |words: &[&str]| any(q, words) || any(t, words);
        let mut pending = Vec::with_capacity(16);
        let tv = either(&["телевизор", "монитор", "tv"]);
        for (i, key) in self.order.iter().enumerate() {
            // Some(false) is a definitive negative. None needs parsed evidence.
            let verdict = match key.as_str() {
                "ddr" => Some(
                    q.contains("ddr")
                        && t.contains("ddr")
                        && disjoint(&self.generations(q), &self.generations(t)),
                ),
                "resolution" => Some(
                    tv && q.contains('k')
                        && t.contains('k')
                        && disjoint(
                            &values(&self.resolution, q, true),
                            &values(&self.resolution, t, true),
                        ),
                ),
                "ratio" if q.matches(':').count() <= 1 && t.matches(':').count() <= 1 => Some(
                    q.contains(':')
                        && t.contains(':')
                        && disjoint(
                            &values(&self.ratio, q, false),
                            &values(&self.ratio, t, false),
                        ),
                ),
                "oil" => Some(
                    q.contains('w')
                        && t.contains('w')
                        && disjoint(&values(&self.oil, q, false), &values(&self.oil, t, false)),
                ),
                "subscription" => Some(
                    either(&["подпис", "плюс", "сберпрайм", "premier", "окко"])
                        && disjoint(&self.months(q), &self.months(t)),
                ),
                "size_token" => Some(
                    either(&["салфет", "полотен", "одеж", "перчат", "подгуз"])
                        && disjoint(&self.sizes(q), &self.sizes(t)),
                ),
                "current" => Some(
                    either(&["заряд", "аккумулятор", "volat", "ибп"])
                        && self.current_conflict(q, t),
                ),
                "ram_kit" => Some(
                    q.contains('x')
                        && either(&["оператив", "память", "ram", "ddr", "dimm", "kingston"])
                        && {
                            let wanted = numbers(&self.kit, q);
                            !wanted.is_empty()
                                && numbers(&self.kit, t).is_empty()
                                && numbers(&self.capacity, t)
                                    .iter()
                                    .any(|size| wanted.contains(size))
                        },
                ),
                "category_requirement" => Some(self.category(q, t)),
                "filter_cartridge" => Some(
                    either(&["аквафор"])
                        && any(q, &["кристалл", "crystal", "eco", "h pro"])
                        && self.cartridge.is_match(t),
                ),
                _ => {
                    let needed = match key.as_str() {
                        "semantic" => {
                            !q.is_ascii()
                                || self.semantic.is_match(q)
                                || any(t, &["держатель", "телевизор"])
                        }
                        "phone" => self.phone.is_match(q) && self.phone.is_match(t),
                        "paper" => {
                            q.contains("туалетн")
                                || either(&["бумага", "лист", "принтер", "cartblank"])
                        }
                        "model_suffix" => q.contains("se"),
                        "slash_model" => q.contains('/') && t.contains('/'),
                        "context_dimension" => any(
                            q,
                            &["коврик", "ковер", "простын", "зеркало", "кофр", "телескоп"],
                        ),
                        "drill_bit" => q.contains("сверло") && t.contains("сверло"),
                        "size" => self.wear.iter().any(|s| q.contains(s)),
                        "thread" => any(q, &["кран", "bugatti", "муфтов"]),
                        "bike_tire" => q.contains("покрыш") && q.contains("велосипед"),
                        "diameter" => q.contains("диаметр") && t.contains("диаметр"),
                        "wiper" => any(q, &["aerotwin", "дворник"]) || t.contains("стеклоочист"),
                        "explicit_weight" => any(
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
                        "pack_count" => any(q, &["шт", "уп", "порц", "линз", "x", "х"]),
                        "explicit_tv_diagonal" => tv,
                        "furniture_size" => either(&["тумба", "шкаф", "стол", "полка"]),
                        "count" => self.count.is_match(q),
                        _ => true,
                    };
                    if needed {
                        pending.push(i);
                    }
                    None
                }
            };
            if verdict == Some(true) {
                return Plan {
                    pending,
                    hit: Some(i),
                };
            }
        }
        Plan { pending, hit: None }
    }
}

#[pymethods]
impl RuleEngine {
    #[new]
    fn new(order: Vec<String>, ddr: &str, wear: Vec<String>) -> PyResult<Self> {
        Ok(Self {
            order,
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
            phone: compile(concat!(
                "iphone|galaxy|samsung|sansuang|pixel|iqoo|one|realme|poco|",
                "redmi|honor|vivo|cmf|nothing",
            ))?,
            count: compile(concat!(
                "в|in|день|дня|дней|day|smartbar|батончик|туалетн|лезви|",
                "ветмедин|дезодорант|акс|axe|чипс|нори|чай|пакет|предм|перс|",
                "капсул|рулон|табл|ящик",
            ))?,
        })
    }

    fn plan(&self, query: &str, title: &str) -> Plan {
        self.build(query, title)
    }

    fn batch(
        &self,
        py: Python<'_>,
        query: String,
        titles: Vec<String>,
        quantities: &Quantities,
        attributes: &PatternSet,
    ) -> Vec<Row> {
        py.detach(|| {
            map_rows(&titles, |title| {
                let text = title.trim().to_lowercase().replace('ё', "е");
                let plan = self.build(&query, &text);
                (
                    text,
                    plan,
                    quantities.scan(title),
                    attributes.matches(title),
                )
            })
        })
    }
}
