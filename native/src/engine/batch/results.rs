//! Project borrowed worker evidence directly into the public frozen dataclasses.
//! Only the final Python allocations require the GIL.
use super::*;
use pyo3::types::{PyDict, PyTuple};
use std::collections::hash_map::Entry;

type Object = Py<PyAny>;
type Classes = (Object, Object, Object);

#[pyclass(frozen)]
pub struct Projection {
    spec: Object,
    check: Object,
    result: Object,
    kwargs: Py<PyDict>,
    missing: Vec<Object>,
    unknown: Object,
    fields: Vec<(String, Py<PyTuple>)>,
    expected: Expected,
    options: Options,
}

#[pymethods]
impl Projection {
    #[new]
    fn new(
        py: Python<'_>,
        classes: Classes,
        fields: Vec<(String, Py<PyTuple>)>,
        applied: Py<PyTuple>,
        options: Options,
    ) -> PyResult<Self> {
        let (spec, check, result) = classes;
        let kwargs = PyDict::new(py);
        kwargs.set_item("_rules", applied)?;
        let mut missing = Vec::new();
        let mut expected = Vec::new();
        for (attr, group) in &fields {
            let mut values = Vec::new();
            for s in group.bind(py).iter() {
                values.push((
                    attr.clone(),
                    s.getattr("value")?.extract()?,
                    s.getattr("unit")?.extract()?,
                    s.getattr("source")?.extract()?,
                    s.getattr("operator")?.extract()?,
                ));
            }
            expected.push((attr.clone(), values));
            missing.push(check.call1(py, (attr, "unknown", group, PyTuple::empty(py)))?);
        }
        let unknown = result.call(py, ("unknown", PyTuple::new(py, &missing)?), Some(&kwargs))?;
        Ok(Self {
            spec,
            check,
            result,
            kwargs: kwargs.unbind(),
            missing,
            unknown,
            fields,
            expected,
            options,
        })
    }

    fn run(
        &self,
        py: Python<'_>,
        batch: &Batch,
        engine: &RuleEngine,
        query: &Facts,
        titles: Vec<Py<Title>>,
    ) -> PyResult<(Vec<Object>, Vec<usize>)> {
        let rows = py
            .detach(|| batch.evaluate(engine, query, &self.expected, &titles, Some(&self.options)));
        let mut results = Vec::with_capacity(rows.len());
        let mut fallback = Vec::new();
        // Bound reuse to a block. Context conflicts always include the original title.
        let mut shared: HashMap<_, Object> = HashMap::new();
        let mut rule_queries = HashMap::new();
        let mut attributes: HashMap<_, Object> = HashMap::new();
        for (i, row) in rows.iter().enumerate() {
            let Some((status, rule, values)) = row else {
                fallback.push(i);
                results.push(py.None());
                continue;
            };
            let vacant = if rule.is_some() {
                None
            } else if values.is_empty() {
                results.push(self.unknown.clone_ref(py));
                continue;
            } else {
                match shared.entry(values) {
                    Entry::Occupied(e) => {
                        results.push(e.get().clone_ref(py));
                        continue;
                    }
                    Entry::Vacant(e) => Some(e),
                }
            };
            let mut checks = Vec::with_capacity(self.fields.len() + 1);
            for (j, (attr, group)) in self.fields.iter().enumerate() {
                if let Some((verdict, readings)) = values.get(j).filter(|(_, r)| !r.is_empty()) {
                    // A shared colour may accompany a different capacity on every row.
                    let slot = if self.fields.len() > 1 {
                        match attributes.entry((j, verdict, readings)) {
                            Entry::Occupied(e) => {
                                checks.push(e.get().clone_ref(py));
                                continue;
                            }
                            Entry::Vacant(e) => Some(e),
                        }
                    } else {
                        None
                    };
                    let actual = readings
                        .iter()
                        .map(|s| self.spec.call1(py, *s))
                        .collect::<PyResult<Vec<_>>>()?;
                    let check = self
                        .check
                        .call1(py, (attr, verdict, group, PyTuple::new(py, actual)?))?;
                    if let Some(e) = slot {
                        e.insert(check.clone_ref(py));
                    }
                    checks.push(check);
                } else {
                    checks.push(self.missing[j].clone_ref(py));
                }
            }
            if let Some(key) = rule {
                let left = match rule_queries.entry(key) {
                    Entry::Occupied(e) => e.into_mut(),
                    Entry::Vacant(e) => {
                        let q = &self.options.raw;
                        e.insert(self.spec.call1(py, (key, q, "", q))?)
                    }
                };
                let t = &titles[i].get().raw;
                let right = self.spec.call1(py, (key, t, "", t))?;
                checks.push(
                    self.check
                        .call1(py, (key, "conflict", (&*left,), (right,)))?,
                );
            }
            let result = self.result.call(
                py,
                (status, PyTuple::new(py, checks)?),
                Some(self.kwargs.bind(py)),
            )?;
            if let Some(e) = vacant {
                e.insert(result.clone_ref(py));
            }
            results.push(result);
        }
        Ok((results, fallback))
    }
}
