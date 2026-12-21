//! Phone signatures for title rows. The order follows _simple_phone_sig.
use super::*;

fn push(v: &mut Vec<String>, name: &str) {
    if !v.iter().any(|s| s == name) {
        v.push(name.into())
    }
}
fn variants(s: &str) -> Vec<String> {
    if s.is_empty() {
        vec![]
    } else {
        vec![s.replace('+', "plus")]
    }
}
fn signature(name: &str, model: &str, variants: Vec<String>) -> Phone {
    (name.into(), model.into(), variants)
}
fn group<'a>(c: &regex::Captures<'a>, n: usize) -> &'a str {
    c.get(n).map_or("", |x| x.as_str())
}
fn basic(name: &str, c: &regex::Captures) -> Phone {
    signature(name, &c[1], variants(group(c, 2)))
}

pub(super) fn simple(text: &str) -> Option<Option<Phone>> {
    if !rx!(r"pixel|iqoo|oneplus|one +plus|realme|poco|redmi|honor|vivo|cmf|nothing").is_match(text)
    {
        return Some(None);
    }
    let joined = look!(r"\bone +plus(?= *\d)")
        .try_replacen(text, 0, "oneplus")
        .ok()?;
    let text = rx!(r"\b(poco|redmi) +(\d{1,2})([fmx])\b").replace_all(&joined, "$1 $3$2");
    let s = text.as_ref();
    if rx!(r"\bredmi *book\b").is_match(s)
        || (any(
            s,
            &[
                "watch",
                "часы",
                "монитор",
                "display",
                "телевизор",
                "tv",
                "планшет",
                "pad",
            ],
        ) && !any(s, &["смартфон", "phone"]))
    {
        return Some(None);
    }
    if let Some(c) = rx!(r"\bpixel +(\d{1,2})(?: *(pro|xl|fold|a))?(?: *(xl))?\b").captures(s) {
        let mut p = basic("pixel", &c);
        if c.get(3).is_some() {
            p.2.push("xl".into())
        }
        return Some(Some(p));
    }
    if s.contains("iqoo") {
        if let Some(c) =
            rx!(r"\biqoo\b.{0,32}?\b(z\d+[a-z]?)(?: *(turbo|pro|plus|\+|lite|ultra|mini))?")
                .captures(s)
        {
            return Some(Some(basic("iqoo", &c)));
        }
        if let Some(c) =
            rx!(r"\biqoo\b.{0,32}?\b(neo +)?(\d+[a-z]?)(?: *(turbo|pro|plus|\+|lite|ultra|mini))?")
                .captures(s)
        {
            let tail = head(&s[c.get(2)?.end()..], 6).trim();
            if num(c[2].trim_end_matches(|v: char| v.is_ascii_alphabetic())) >= 128.
                || tail.starts_with("gb")
                || tail.starts_with("гб")
            {
                return Some(None);
            }
            return Some(Some(signature(
                "iqoo",
                &format!("{}{}", group(&c, 1), &c[2]),
                variants(group(&c, 3)),
            )));
        }
    }
    let mut names = [
        "oneplus", "realme", "poco", "redmi", "honor", "vivo", "cmf", "nothing",
    ]
    .into_iter()
    .filter(|w| s.contains(w));
    let Some(brand) = names.next() else {
        return Some(None);
    };
    // Multi-brand titles depend on the first successful family parser.
    if names.next().is_some() {
        return None;
    }
    match brand {
        "honor" => Some(honor(s)),
        "vivo" => Some(vivo(s)),
        "cmf" | "nothing" => Some(other(s, brand)),
        _ => family(s, brand),
    }
}

fn honor(s: &str) -> Option<Phone> {
    if let Some(c) = rx!(r"\bhonor +(\d+) *(pro|lite)?").captures(s) {
        return Some(basic("honor", &c));
    }
    if let Some(c) = rx!(r"\bhonor\b.{0,24}?\bmagic *(\d+) *(rsr|pro|air|lite|ultra)?").captures(s)
    {
        let mut p = basic("honor_magic", &c);
        let tail = head(&s[c.get(0)?.end()..], 16);
        for suffix in ["rsr", "pro", "air", "lite", "ultra", "max"] {
            if rx!(r"\b\w+\b")
                .find_iter(tail)
                .any(|x| x.as_str() == suffix)
            {
                push(&mut p.2, suffix)
            }
        }
        return Some(p);
    }
    rx!(r"\bhonor\b(?: +(?:смартфон|phone)){0,2} +(\d+) *(pro|lite)?")
        .captures(s)
        .map(|c| basic("honor", &c))
}
fn vivo(s: &str) -> Option<Phone> {
    if let Some(c) =
        rx!(r"\bvivo\b.{0,56}?\b([vs]\d{2,4})(?: *(fe|pro|plus|\+|lite|ultra|mini))?").captures(s)
    {
        let mut p = basic("vivo", &c);
        if rx!(r"^ +mini\b").is_match(&s[c.get(0)?.end()..]) {
            push(&mut p.2, "mini")
        }
        return Some(p);
    }
    if let Some(c) = rx!(r"\bvivo\b.{0,56}?\b(x\d{2,4})(fe|pro|plus|lite|ultra|mini)\b").captures(s)
    {
        return Some(basic("vivo", &c));
    }
    let c =
        rx!(r"\bvivo\b.{0,56}?\b(x\d{2,4})(?: *(fe|pro|plus|\+|lite|ultra|mini))?").captures(s)?;
    let mut p = basic("vivo", &c);
    if head(&s[c.get(0)?.end()..], 16).contains("mini") {
        push(&mut p.2, "mini")
    }
    Some(p)
}
fn other(s: &str, brand: &str) -> Option<Phone> {
    let c=rx!(r"\b(?:cmf|nothing) +phone *\(? *(\d+) *([a-z])? *\)? *(?:\( *([a-z]) *\))? *(pro|plus|\+|lite|ultra|mini)?").captures(s)
 .or_else(||rx!(r"\b(?:cmf|nothing)\b(?: +\w+){0,2} +phone *\(? *(\d+) *([a-z])? *\)? *(?:\( *([a-z]) *\))? *(pro|plus|\+|lite|ultra|mini)?").captures(s))?;
    let letter = c.get(2).or_else(|| c.get(3)).map_or("", |x| x.as_str());
    Some(signature(
        brand,
        &format!("{}{letter}", &c[1]),
        variants(group(&c, 4)),
    ))
}

fn family(s: &str, brand: &str) -> Option<Option<Phone>> {
    if brand == "oneplus" {
        if let Some(c) = rx!(r"\boneplus\b.{0,40}?\bnord *(ce)? *(\d+[a-z]?)\b").captures(s) {
            return Some(Some(signature(
                brand,
                &format!("nord{}{}", group(&c, 1), &c[2]),
                vec![],
            )));
        }
        if let Some(c) = rx!(r"\boneplus\b.{0,40}?\bturbo *(\d+[a-z]?)\b").captures(s) {
            return Some(Some(signature(brand, &format!("turbo{}", &c[1]), vec![])));
        }
    }
    if matches!(brand, "poco" | "redmi") {
        if rx!(r"\b(?:poco|redmi) +pad\b").is_match(s) {
            return Some(None);
        }
        for (prefix, r) in [
            (
                "m",
                rx!(r"\b(?:poco|redmi) +m *(\d+)(?: *(pro|ultra|max|plus|\+))?"),
            ),
            (
                "x",
                rx!(r"\b(?:poco|redmi) +x *(\d+)(?: *(pro|ultra|max|plus|\+))?"),
            ),
            (
                "f",
                rx!(r"\b(?:poco|redmi) +f *(\d+)(?: *(pro|ultra|max|plus|lite|\+))?"),
            ),
        ] {
            if let Some(c) = r.captures(s) {
                let mut p = basic(brand, &c);
                p.1.insert_str(0, prefix);
                if prefix == "x" && rx!(r"\bmax\b").is_match(head(&s[c.get(0)?.end()..], 12)) {
                    push(&mut p.2, "max")
                }
                return Some(Some(p));
            }
        }
        if let Some(c) =
            rx!(r"\bredmi +note +(\d{1,3})(?: *(pro|pr|plus|\+|lite|ultra|mini|air|max|ma))?")
                .captures(s)
        {
            let mut v = variants(match group(&c, 2) {
                "pr" => "pro",
                "ma" => "max",
                x => x,
            });
            if rx!(r"^ +(?:max|ma)\b").is_match(head(&s[c.get(0)?.end()..], 12)) {
                push(&mut v, "max")
            }
            return Some(Some(signature(brand, &c[1], v)));
        }
    }
    if let Some(c) =
        rx!(r"\brealme\b.{0,32}?\bgt *(neo)? *(\d+) *(pro|plus|\+|lite|ultra|mini|max)?\b")
            .captures(s)
    {
        return Some(Some(signature(
            "realme_gt",
            &format!("{}{}", group(&c, 1), &c[2]),
            variants(group(&c, 3)),
        )));
    }
    let mut v = Vec::new();
    if let Some(c)=look!(r"\b(?:poco|redmi|oneplus|realme)\b(?: +\w+){0,2} +(\d{1,3}) *(pro|plus|lite|ultra|mini|air|max|r|t)(?: *\+)?(?= |$)").captures(s).ok()?{
 v.push(c[2].into());
 let tail=head(&s[c.get(0)?.end()..],12);
 if c[0].contains('+')||rx!(r"^ *(?:\+|plus\b)").is_match(tail){push(&mut v,"plus")}
 if rx!(r"\bmax\b").is_match(tail){push(&mut v,"max")}
 return Some(Some(signature(brand,&c[1],v)))
 }
    if rx!(r"\b(?:poco|redmi|oneplus|realme)\b +android +\d{1,2}\b").is_match(s) {
        return Some(None);
    }
    if let Some(c)=look!(r"\b(?:poco|redmi|oneplus|realme)\b(?: +(?:смартфон|phone|android)){0,2} +(\d{1,3})(?! *(?:gb|гб|tb|тб))\b").captures(s).ok()?{
 if num(&c[1])<100.&&!rx!(r"^[.,]\d").is_match(&s[c.get(1)?.end()..]){return Some(Some(signature(brand,&c[1],v)))}
 }
    for r in [
        rx!(
            r"\b(?:poco|redmi|oneplus|realme) +([a-z]\d+[a-z]?)(?: *(pro|plus|\+|lite|ultra|mini|air|max|r|t))?"
        ),
        rx!(
            r"\b(?:poco|redmi|oneplus|realme)\b(?: +\w+){0,2} +([a-z]\d+[a-z]?)(?: *(pro|plus|\+|lite|ultra|mini|air|max|r|t))?"
        ),
    ] {
        if let Some(c) = r.captures(s) {
            let mut p = basic(brand, &c);
            if rx!(r"\bmax\b").is_match(head(&s[c.get(0)?.end()..], 12)) {
                push(&mut p.2, "max")
            }
            return Some(Some(p));
        }
    }
    if let Some(c) =
        rx!(r"\b(?:poco|redmi|oneplus|realme)\b(?: +\w+){0,2} +(\d+)([a-z])\b").captures(s)
    {
        return Some(Some(basic(brand, &c)));
    }
    if let Some(c)=look!(r"\b(?:poco|redmi|oneplus|realme) *-? *(\d{1,3})(?: *(pro|plus|\+|lite|ultra|mini|air|r|t))?(?=[ ,;/)]|$)").captures(s).ok()?{
 let after=&s[c.get(1)?.end()..];
 if !rx!(r"^ *(?:gb|гб|tb|тб)").is_match(head(after,4)){
 if rx!(r"^[.,]\d").is_match(after){return Some(None)}
 let tail=head(&s[c.get(0)?.end()..],12);
 let mut v=variants(c.get(2).map_or("",|x|x.as_str()));
 if tail.contains("mini"){push(&mut v,"mini")}
 if rx!(r"\bplus\b|^ *\+").is_match(tail){push(&mut v,"plus")}
 if rx!(r"\bmax\b").is_match(tail){push(&mut v,"max")}
 return Some(Some(signature(brand,&c[1],v)))
 }
 }
    if let Some(c) = rx!(r"\b(?:poco|redmi|oneplus|realme) *-? *(\d+)([a-z])\b").captures(s) {
        return Some(Some(basic(brand, &c)));
    }
    if let Some(c)=look!(r"\b(?:poco|redmi|oneplus|realme)\b(?: +\w+){0,2} +([a-z]?\d+[a-z]?)(?![.,])(?: *(pro|plus|\+|lite|ultra|mini|air|r))?").captures(s).ok()?{
 let tail=head(&s[c.get(0)?.end()..],12);
 let suffix=c.get(2).map_or("",|x|x.as_str());
 let mut v=variants(suffix);
 if !suffix.is_empty()&&suffix!="mini"&&tail.contains("mini"){push(&mut v,"mini")}
 else if !suffix.is_empty()&&!matches!(suffix,"+"|"plus")&&look!(r"\bplus\b|^ *\+(?! *\d)").is_match(tail).ok()?{push(&mut v,"plus")}
 else if rx!(r"\bmax\b").is_match(tail){push(&mut v,"max")}
 return Some(Some(signature(brand,&c[1],v)))
 }
    Some(None)
}
