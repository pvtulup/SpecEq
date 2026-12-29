# Parsing and product cards

[SpecEq](../README.md) · [All guides](README.md) · [Parse and normalize](#parse-and-normalize) · [Compare product cards](#compare-product-cards)

## Parse and normalize

```python
from speceq import normalize, parse

title = "Айфон15про 256гб черн."
assert normalize(title) == "iPhone 15 Pro 256 GB Black"
phone = parse(title)
assert (phone.brand, phone.model) == ("Apple", "iPhone 15 Pro")
assert (phone.storage, phone.color) == ("256 GB", "black")

case = parse("Case for Apple iPhone 15 Pro")
assert case.category == "accessory"
assert case.compatible_with == phone.model
assert case.brand is None

pc = parse("ASUS TUF Gaming 15.6 FHD Ryzen 7 7735HS 16GB DDR5 SSD 1TB RTX 4060 8GB")
assert (pc.ram, pc.storage, pc.vram) == ("16 GB", "1000 GB", "8 GB")
assert pc.get("gpu") == "RTX 4060"
assert pc.get("diagonal") == "15.6 in"
```

`normalize(text)` standardizes whitespace, selected brand spellings, colors,
model suffixes and units. Keyboard layout corrections require an exact vocabulary
match. Display units are preserved where possible. For example, `0,5 литра`
becomes `0.5 L` and `parse("0,5 литра").get("volume")` returns `"500 ml"`.

`parse(text)` returns an immutable `Product`. It keeps `original`, `normalized`,
`category`, `brand`, `model`, `series`, `compatible_with` and a tuple of `specs`.
Each spec quotes the **normalized** title. Use `extract(text)` for evidence in
the original input. The comparison APIs still operate on their supplied inputs.

Use `get(field)` for one exact value. Missing fields, conflicting values and
constraints such as `at least 128 GB` return `None`. Inspect `specs` for the
individual values and operators or serialize everything with `to_dict()`.
The built-in vocabulary focuses on phones, cases and computer hardware.
Inferred brands and categories are hints. Unknown brands and ambiguous memory
labels may need catalog-specific review. All rules run offline.

### SKUs and local dictionaries

```python
from speceq import Parser, parse

phone = parse("Samsung Galaxy S23 Ultra SM-S918B/DS 256GB")
assert phone.sku == "SM-S918B/DS"
assert phone.model == "Galaxy S23 Ultra"
assert parse("Case for Galaxy S23 SKU: 00123").sku == "00123"

parser = Parser(
    brands={"Xiaomi": ["шаоми", "сяоми"]},
    categories={"laptop": ["ноут", "ноутбук"]},
)
item = parser.parse("ноут шаоми 16GB RAM")
assert (item.brand, item.category) == ("Xiaomi", "laptop")

titles = ["ноут шаоми 16GB RAM", "Apple iPhone 15"]
assert [p.brand for p in parser.parse_many(titles)] == ["Xiaomi", "Apple"]
```

`brand` recognizes names and aliases such as `Hewlett-Packard` → `HP`
and `TP Link` → `TP-Link`. If no stronger brand evidence is present,
the parser also looks for a complete leading name in a bundled
[catalog dictionary](../benchmarks/ml/esci/README.md#prefix-brand-dictionary).
It prefers the longest entry, so `Dickies Girl` wins over `Dickies`.
A later mention such as `Socks by Hanes` is insufficient for this fallback.
Local aliases take priority. The dictionary runs offline and does not
rewrite titles or require ML dependencies.

For supported accessories, compatibility phrases
limit brand and inferred code extraction to the part before the target.

`model` uses device and component rules first, then explicit alphanumeric
model labels such as `Model No.`, `модель`, `Modell`, `modèle` and `modelo`.
Selected families also have brand-specific rules, including ThinkPad,
EliteBook, Latitude, EOS and Archer. The parser skips competing candidates.

```python
from speceq import parse

item = parse("TP Link Archer AX55 AX3000 SKU: 00041")
assert (item.brand, item.model, item.sku) == ("TP-Link", "Archer AX55", "00041")
assert parse("Batería para Canon EOS R6").brand is None
```

`sku` preserves spelling and leading zeros. Seller labels such as `SKU`,
`артикул`, `Referencia` and `Artikelnummer` take priority over manufacturer
part numbers (`MPN`, `Part Number`, `P/N`). Each code needs at least one
digit. A labeled model alone does not populate `sku`. For relationships,
`compare_products()` still prioritizes GTIN, then MPN, then seller SKU.
Without a label, SpecEq looks for a single uppercase alphanumeric code
of 6–64 characters with at least two letters and two digits. This heuristic
can also pick up manufacturer model numbers. Missing or competing candidates
return `None`. Verify inferred codes before using them as catalog keys.

Each parser matches canonical names and aliases against the original text,
ignoring case and repeated whitespace. Longer aliases win at the same
position. Local matches take priority over built-ins for that field.
Assigning one alias to different names raises `ValueError`. Multiple distinct
local matches in a title return `None` for that field. Dictionaries stay local
to the parser and leave `normalize()` unchanged.

Use `from speceq import parse_many` for the default dictionaries.
Both versions accept an iterable of strings and yield one product per input
in order, including duplicates. Use `list(parse_many(titles))` to collect results.

### Custom numeric attributes

Define a base `unit` for each field. Each entry
in the optional `units` mapping multiplies the input by a constant to get the
base value. The base unit itself always has factor 1.

```python
from speceq import Parser

parser = Parser(
    attributes={
        "pressure": {"unit": "bar", "units": {"бар": 1, "kPa": 0.01, "MPa": 10}},
        "voltage": {"unit": "V", "units": {"В": 1, "mV": 0.001, "kV": 1000}},
    }
)

item = parser.parse("Компрессор 0,8 MPa 220 В")
assert item.get("pressure") == "8 bar"
assert item.get("voltage") == "220 V"
assert parser.compare("7-9 bar", "800 kPa").is_match

pair = parser.compare_products(
    "Компрессор 8 бар 220 В",
    "Компрессор 790 kPa 110 V",
    ignore=["voltage"],
    tolerance={"pressure": 0.1},
    required=["pressure"],
)
assert pair.is_match
assert pair.relation == "unknown"
```

The same configuration applies to `parser.parse_many()` and `parser.compare_many()`.
Tolerances use the base unit. A matching custom field can establish specification
agreement without a known category. Product identity still requires separate
evidence. The module-level functions keep their built-in vocabulary.

Use unique field names and positive finite numeric factors. Custom unit symbols
are case-sensitive. Register each accepted spelling explicitly. Built-in power
units distinguish `mW` from `MW` and `мВт` from `МВт`. Common catalog spellings
such as `kg` and `KG` remain interchangeable.

```python
from speceq import Parser

parser = Parser(attributes={"voltage": {"unit": "V", "units": {"mV": 0.001, "MV": 1000000}}})
assert parser.compare("1000 mV", "1 V").is_match
assert parser.compare("1 mV", "1 MV").has_conflict
```

The parser rejects conflicting definitions and attempts to redefine built-in
fields or unit aliases. Only multiplication is supported. Conversions requiring
an offset, such as Celsius to Fahrenheit, are outside this API.

## Compare product cards

Use `compare_products(left, right)` with two listing titles. It checks both
directions. Reversing the inputs preserves the decision and swaps the evidence
in `expected` (left) and `actual` (right).

```python
from speceq import compare_products

a = "Apple iPhone 15 Pro 256GB Natural Titanium"
b = "Смартфон Apple iPhone 15 Pro 256 ГБ Titanium"
assert compare_products(a, b).is_match
assert compare_products("SSD 1 TB", "HDD 1 TB").has_conflict
assert compare_products("iPhone 15", "iPhone 15 128 GB").is_unknown
```

A detected conflict wins. Otherwise missing fields on either side give
`unknown`. With the built-in vocabulary, a match requires a recognized model or a shared category with a
substantive specification. A shared capacity alone gives `unknown`. Category
rules cover selected phones, drives, monitors, laptops, TVs, headphones,
coffee and tea. Unsupported attributes may go unnoticed. A match means the
recognized specifications agree, not a guarantee of identical SKUs.

### Structured cards

Each side may be a title, a `Product` from `parse()` or a non-empty mapping.
Pass the original pair to `features()` to include similarity signals.

```python
from speceq import compare_products

left = {"brand": "Samsung", "model": "990 Pro", "attributes": {"storage": "1 TB"}}
right = {
    "title": "SSD",
    "brand": "Samsung",
    "model": "990 Pro",
    "attributes": {"storage": "500 GB"},
}
pair = compare_products(left, right)
assert pair.relation == "variant"
assert pair.differences == ["storage"]
assert pair.features(left, right)["brand.exact"] == 1
```

- Optional text fields are `title`, `brand`, `category`, `model`, `gtin`, `mpn`,
  `sku` and `description`. Omit missing fields or pass `None`. Unknown keys
  raise `ValueError`. Keep leading zeros in identifiers. GTIN must pass
  the checksum. Supply seller SKUs only within a shared namespace.
- `attributes` maps SpecEq attribute names to one parseable string each,
  such as `{"ram": "8 GB", "storage": "128 GB", "color": "Black"}`.
  Include units for measurements. Use `parser.compare_products()` for
  custom units. Explicit values replace readings of the same field in
  the title. Other title evidence can still conflict.
- Descriptions contribute only to similarity features. A mention of an
  accessory in the description cannot by itself change the relation.
  Use `relation` for identity and `status` for specification agreement.

### Product relationships

`compare_products()` returns a
`ProductResult` with the usual specification checks and three additional fields.

```python
from speceq import compare_products

pair = compare_products("iPhone 15 128GB", "iPhone 15 256GB")
assert pair.has_conflict
assert pair.relation == "variant"
assert pair.relation_reason == "Same model, different storage."
assert pair.differences == ["storage"]

pair = compare_products("SSD 1 TB", "SSD 1000 GB")
assert pair.is_match
assert pair.relation == "unknown"
```

`status` describes specification agreement. `relation` estimates how the
listings are connected. Both are symmetric. `relation_reason` explains the
decision in English. Use `relation` for branching. `differences` lists the names
of conflicting checks in sorted order. Missing specifications are excluded.
For bundles, the comparison uses the accessories explicitly listed in each title.
The same values are included in `to_dict()` and `speceq products` JSON.

| Relation | Left | Right | Interpretation |
| --- | --- | --- | --- |
| `same` | iPhone 15 128GB | Айфон 15 128ГБ | Matching recognized model and details, or a shared code with consistent checks |
| `variant` | iPhone 15 black | iPhone 15 white | Same model with a different configuration, condition or grade |
| `bundle` | iPhone 15 | iPhone 15 + charger | Same phone with different listed accessories |
| `related` | iPhone 15 | iPhone 15 Pro | Different models in a recognized family |
| `accessory` | iPhone 15 | Case for iPhone 15 | The named target matches the phone |
| `incompatible` | Galaxy S24 Ultra | Case for Galaxy S24 | The named target differs from the phone |
| `unrelated` | iPhone 15 | Galaxy S24 | Distinct brands or categories |
| `unknown` | Смартфон Apple | iPhone 15 | Insufficient or ambiguous identity evidence |

These are rule-based suggestions for review. Model recognition covers selected
phones and computer hardware. SKU candidates can be manufacturer codes shared
by different listings. Accessory checks compare model names only and cannot
verify physical fit. Two cases for the same phone can be different products.

#### Bundles and condition

```python
from speceq import compare_products, parse

offer = parse("iPhone 15 + чехол + зарядка")
assert offer.category == "phone"
assert offer.get("bundle") == "case + charger"
assert compare_products("iPhone 15", offer.original).relation == "bundle"
assert compare_products("iPhone 15", "Чехол для iPhone 15").relation == "accessory"
assert compare_products("iPhone 15 new", "iPhone 15 open box").differences == ["condition"]
assert compare_products("iPhone 15 Grade A", "iPhone 15 Grade B").relation == "variant"
assert compare_products("iPhone 15", "Case for iPhone 15/16").relation == "unknown"
```

Parsing and product comparison recognize simple add-on lists after a supported
phone model, including cases, chargers, cables and screen protectors. Order
doesn't matter. A bundle difference describes what the sellers mention.
Check the package contents before assuming an unlisted item is absent.
Grades A, B and C are compared literally, without inferring a seller's grading scale.
Compatible [condition and wear](comparison.md#condition-and-wear) descriptions
can coexist. A used phone can also be fully functional.

#### Identifier priority

The strongest identifier present on both sides takes priority for identity.

1. **GTIN** includes EAN and UPC. Use a labeled, uninterrupted number.
   SpecEq checks the length and [GS1 check digit](https://ref.gs1.org/standards/genspecs/10.0.0/#page=410)
   and compares 14-digit representations. This does not verify registration.
2. **MPN** includes `P/N`, `Part No.` and `Part Number`. Letter case is ignored.
3. **SKU** includes `артикул` and `арт.`. Case and leading zeros matter.
   Only use SKU matches within a shared catalog namespace.

Codes must contain a digit. Invalid barcodes are ignored. Multiple distinct
codes at the deciding level give `unknown`. A weaker code cannot override a
disagreement. Different codes can still describe variants of one model.
Matching GTIN or MPN with conflicting product details gives `unknown` for review.
An accessory and its target are checked separately before identity matching.

```python
from speceq import compare_products

pair = compare_products("EAN 4006381333931 SKU 01", "GTIN 04006381333931 SKU 02")
assert pair.relation == "same"
assert pair.relation_reason == "Matching GTIN."

pair = compare_products("MPN AB-12 128GB", "P/N ab-12 256GB")
assert pair.relation == "unknown"
assert pair.relation_reason == "Matching MPN conflicts with storage."
```

Only the relationship calculation separates labeled codes from the titles.
The original specification checks still see the full input, so `status` and
`differences` can reflect code differences even when a stronger identifier matches.
