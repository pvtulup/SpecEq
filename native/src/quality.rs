//! Finalize bounded numeric samples and coverage in one call per category.
use pyo3::prelude::*;
use std::collections::BTreeMap;

type Samples = BTreeMap<String, Vec<f64>>;
type Bounds = BTreeMap<String, (f64, f64)>;

fn fences(mut sample: Vec<f64>) -> Option<(f64, f64)> {
    if sample.len() < 2 {
        return None;
    }
    sample.sort_unstable_by(f64::total_cmp);
    let quartile = |k: usize| {
        let rank = (sample.len() - 1) * k;
        let i = rank / 4;
        sample[i] + (sample[i + 1] - sample[i]) * ((rank % 4) as f64 / 4.0)
    };
    let (a, b) = (quartile(1), quartile(3));
    let (lo, hi) = if a > 0.0 {
        // Tukey fences on log scale, expressed as ratios. Allow a factor
        // of two when repeated values collapse the interquartile range.
        let ratio = b / a;
        let factor = if a == b { 2.0 } else { ratio * ratio.sqrt() };
        (a / factor, b * factor)
    } else {
        let margin = 1.5 * (b - a);
        (a - margin, b + margin)
    };
    (lo.is_finite() && hi.is_finite()).then_some((lo, hi))
}

#[pyfunction]
pub fn quality_summary(
    py: Python<'_>,
    fields: Vec<(usize, Samples)>,
    size: usize,
    threshold: f64,
) -> Vec<(bool, Bounds)> {
    py.detach(move || {
        fields
            .into_iter()
            .map(|(count, samples)| {
                let required = count as f64 / size as f64 >= threshold;
                let bounds = samples
                    .into_iter()
                    .filter_map(|(unit, sample)| fences(sample).map(|pair| (unit, pair)))
                    .collect();
                (required, bounds)
            })
            .collect()
    })
}
