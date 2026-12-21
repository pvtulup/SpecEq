use super::*;

fn flags(s: &str, rules: &[&Regex]) -> u32 {
    rules
        .iter()
        .enumerate()
        .fold(0, |v, (i, r)| v | ((r.is_match(s) as u32) << i))
}

fn batteries(s: &str) -> Vec<usize> {
    let letter = |c: char| matches!(c,'a'..='z'|'а'..='я');
    rx!(r"a{2,3}|а{2,3}")
        .find_iter(s)
        .filter(|m| !s[..m.start()].ends_with(letter) && !s[m.end()..].starts_with(letter))
        .map(|m| m.as_str().chars().count())
        .collect()
}

fn chips(q: &str, t: &str) -> bool {
    let chip = rx!(r"\bm([1-5])\s*(pro|max|ultra)?\b");
    let a = values(chip, q, true);
    let b = values(chip, t, true);
    if a.is_empty() || b.is_empty() {
        return false;
    }
    let common = |g: &str| b.iter().any(|(x, _)| *x == g);
    if !a.iter().any(|(g, _)| common(g)) {
        return true;
    }
    for &(g, v) in &a {
        if !v.is_empty()
            && common(g)
            && !a
                .iter()
                .any(|p| p.0 == g && !p.1.is_empty() && b.contains(p))
        {
            return true;
        }
    }
    [rx!(r"(\d{1,2})\s*c\s+cpu"), rx!(r"(\d{1,2})\s*c\s+gpu")]
        .iter()
        .any(|r| disjoint(&captures(r, q), &captures(r, t)))
}

pub fn conflict(q: &Facts, t: &Facts, tables: &Tables) -> bool {
    let (x, y) = (q.text.as_str(), t.text.as_str());
    let either = |w: &[&str]| q.any(w) || t.any(w);
    let pair = |s: &str| both(q, t, s);
    let diff = |r: &Regex| disjoint(&captures(r, x), &captures(r, y));
    let mismatch = |r: &Regex| matches!((first(r,x),first(r,y)),(Some(a),Some(b)) if a!=b);
    let decimal = |r: &Regex| matches!((first(r,x),first(r,y)),(Some(a),Some(b)) if (num(a)-num(b)).abs()>0.01);
    let incompatible = |rules: &[&Regex]| {
        let a = flags(x, rules);
        a != 0 && {
            let b = flags(y, rules);
            b != 0 && a & b == 0
        }
    };
    let codes = |filter: fn(&str) -> bool| {
        q.codes.iter().any(|c| filter(c))
            && t.codes.iter().any(|c| filter(c))
            && !q.codes.intersection(&t.codes).any(|c| filter(c))
    };
    if t.has("portal")
        && !q.has("portal")
        && rx!(r"\b(?:playstation|play\s*station|ps)\s*5\b").is_match(x)
    {
        return true;
    }
    let child = rx!(r"\b(?:детск|девоч|мальчик)");
    let child_signals = rx!(
        r"\b(?:детск|дет\b|детей\b|малыш|трехколесн|с\s+\d+\s+мес|кашк|обруч|дошкольн|(?:bamb[yi]|boy|girl)\b|девоч|мальчик)"
    );
    if child.is_match(x)
        && !child_signals.is_match(y)
        && !t.any(&[
            "для детей",
            "для малышей",
            "kids",
            "0+",
            "мамако",
            "фрутоняня",
            "gipopo",
            "малютка",
            "joonies",
            "caring star",
        ])
    {
        return true;
    }
    if (rx!(r"\bвзросл").is_match(x) || q.has("для взрослых"))
        && rx!(r"\bдетск|для детей|kids|\bподростков|для подростков").is_match(y)
    {
        return true;
    }
    if incompatible(&[
        rx!(r"\b(?:муж|мальчик)"),
        rx!(r"\b(?:жен|девоч)|lady collection"),
        rx!(r"\bдетск|для детей|kids"),
    ]) && tables.wear_words.iter().any(|s| q.has(s) || t.has(s))
    {
        return true;
    }
    if (q.token("sber") || q.token("сбер")) && !t.token("sber") && !t.token("сбер")
        || q.has("автомобильный") && t.any(&["робот-пылесос", "робот пылесос", "напольный"])
        || q.has("настольный") && t.has("напольный")
        || q.has("напольный") && t.has("настольный")
        || rx!(r"\bчопп?ер").is_match(x) && !rx!(r"\b(?:чопп?ер|измельчител)").is_match(y)
        || pair("ryzen") && mismatch(rx!(r"\bryzen\s+([3579])\b"))
    {
        return true;
    }
    if either(&["амортизатор", "стойка"]) {
        let front = rx!(r"\bпередн");
        let back = rx!(r"\bзадн");
        if front.is_match(x) && back.is_match(y) || back.is_match(x) && front.is_match(y) {
            return true;
        }
    }
    if q.any(&["раскладк", "гравировк"])
        && incompatible(&[
            rx!(r"\bрусск\w*\s+(?:раскладк|гравировк)"),
            rx!(r"\bанглийск\w*\s+(?:раскладк|гравировк)"),
        ])
        && (rx!(r"\b(?:русск|английск)\w*\s+гравировк").is_match(x)
            || !["ram", "storage", "diagonal"]
                .iter()
                .any(|&k| q.measures.contains_key(k)))
    {
        return true;
    }
    if q.has("пород")
        && format!("{x} {y}").contains("для собак")
        && incompatible(&[
            rx!("мелких пород"),
            rx!("средних пород"),
            rx!("крупных пород"),
        ])
        || either(&["батар"]) && disjoint(&batteries(x), &batteries(y))
        || pair("grand court") && decimal(rx!(r"\bgrand\s+court\s+(\d+(?:[.,]\d+)?)\b"))
        || pair("электрод") && diff(rx!(r"\b(\d{1,2})\s*электрод"))
        || either(&["диван", "кровать", "углов"]) && incompatible(&[rx!(r"\bлев"), rx!(r"\bправ")])
    {
        return true;
    }
    if t.has("держатель")
        && !q.any(&["держатель", "стойк", "третья рука"])
        && (y.starts_with("держатель") || t.has("держатель для"))
        && !(q.any(&["подставка", "зарядк"]) && t.has("зарядк"))
    {
        return true;
    }
    let cheese = rx!(r"\bсыр(?:ок|к(?:а|и|у|ов|ом|е|ам|ами|ах))\b");
    if cheese.is_match(x) && !cheese.is_match(y)
        || q.has("купальник") && !t.any(&["купальник", "купальный костюм"])
        || ["ресивер", "рюкзак", "бомбер", "миксер"]
            .iter()
            .any(|s| q.has(s) && !t.has(s))
        || pair("грм") && diff(rx!(r"\b(\d{1,2})\s*кл\b"))
    {
        return true;
    }
    let fake = rx!(r"\b(?:имитац|имитирован)");
    if pair("икра")
        && (!fake.is_match(x) && fake.is_match(y)
            || q.has("красная") && t.has("черная")
            || q.has("черная") && t.has("красная"))
        || pair("холодильник") && mismatch(rx!(r"\b(одно|двух|трех|четырех)камерн"))
        || q.has("салфет")
            && rx!(r"\b\d+\s*шт\b").is_match(x)
            && rx!(r"\b\d+\s*сло[яйев]\b").is_match(y)
        || q.has("покрышк") && q.has("велосипед") && rx!(r"\bкамер[аы]\b").is_match(y)
        || (either(&["постельное белье"]) || x.ends_with("постельное") && y.starts_with("белье"))
            && decimal(rx!(r"\b(\d+(?:[.,]\d+)?)\s*спальн"))
    {
        return true;
    }
    if pair("borcam")
        && t.measures.contains_key("volume")
        && first(rx!(r"\bborcam\s+(\d+(?:[.,]\d+)?)\b"), x)
            .is_some_and(|s| !overlap("volume", &[num(s) * 1000.], &t.vals("volume")))
    {
        return true;
    }
    if q.token("deko") && t.token("deko") && codes(|c| rx!(r"^[a-z]{2,8}\d{2}v$").is_match(c)) {
        return true;
    }
    if pair("cybex") && pair("priam") {
        let r = rx!(r"\b(\d)\s*(?:в|v|/)\s*1\b");
        if first(r, x).is_some() && first(r, x) != first(r, y) {
            return true;
        }
    }
    if q.has("умное кольцо") && !t.has("кольц")
        || q.any(&[
            "наушник",
            "airpods",
            "freebuds",
            "soundcore",
            "liberty",
            "anker",
        ]) && !q.has("амбушюр")
            && (t.has("амбушюр")
                || rx!(
                    r"\b(?:левый|правый)\b.{0,40}\bнаушник\b|\bнаушник\b.{0,40}\b(?:левый|правый)\b"
                )
                .is_match(y))
        || q.has("шампун") && t.has("автошампун") && !q.has("автошампун")
        || q.has("куриные крыл") && t.any(&["искусствен", "пвх"])
        || q.has("блок") && q.has("заряд") && t.has("кабель") && !t.has("зарядн")
        || q.has("чехол") && q.has("подушка") && !t.has("чехол")
        || q.has("global")
            && q.any(&["смартфон", "phone", "iqoo", "oneplus", "honor", "realme"])
            && rx!(r"\bcn\b|китайск").is_match(y)
    {
        return true;
    }
    let clip = rx!(r"\bfreeclip\s*2\b");
    if q.has("freeclip") && !clip.is_match(x) && clip.is_match(y)
        || q.has("earbuds x5") && t.any(&["earbuds x5e", "earbuds x5 lite"])
        || t.has("freebuds 6i") && rx!(r"\bfreebuds\s+6\b").is_match(x)
        || q.has("tv box") && rx!(r"\b(?:2nd|2)\s+gen\b").is_match(y)
        || q.has("всесезон") && t.has("летние") && either(&["шин"])
        || q.has("silk-expert") && t.any(&["silk-эпил", "silk-epil"])
        || q.has("airpods") && t.has("airpods pro2")
        || q.has("macbook") && t.laptop() && chips(x, y)
        || q.has("картридж")
            && q.has("аквафор")
            && t.has("кувшин")
            && (q.codes.contains("a5") || q.has("а5"))
        || q.has("sacd") && t.has("marantz") && t.any(&["nr", "cd6007"])
        || q.has("кофевар") && q.has("tuvio") && t.has("kitfort")
        || q.has("jbl") && q.has("ac15") && t.has("prx415")
        || pair("watch") && q.has("m/l") && rx!(r"\bs\s+m\b").is_match(y)
    {
        return true;
    }
    if q.has("системный блок")
        && disjoint(
            &captures(rx!(r"\brtx\s*(\d{4})"), x),
            &captures(rx!(r"\b(?:rtx|gt)\s*(\d{4})"), y),
        )
    {
        return true;
    }
    if rx!(r"\bamd\s+r[3579]\b").is_match(x)
        && !rx!(r"\bamd\s+r[3579]\b|\br[3579]\s*[- ]?\s*\d{4}").is_match(y)
        || q.has("jbl") && pair("tune") && t.has("buds")
        || q.has("edifier") && t.has("audio technica")
        || pair("baseus") && either(&["наушник"]) && codes(|c| c.chars().count() >= 3)
    {
        return true;
    }
    if pair("огнетушитель") {
        let r = rx!(r"\bо([уп])\s*-?\s*(\d+)");
        if let (Some(a), Some(b)) = (r.captures(x), r.captures(y)) {
            if a[1] != b[1] || a[2] != b[2] {
                return true;
            }
        }
    }
    (either(&["телевизор"]) || q.has("tcl"))
        && ["tcl", "haier", "sber", "hisense"]
            .iter()
            .any(|s| q.token(s) || t.token(s))
        && diff(rx!(r"\b(?:\d{2})?([a-z]\d[a-z0-9]{1,3})\b"))
}
