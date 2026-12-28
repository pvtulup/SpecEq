# Comparing specifications

[SpecEq](../README.md) · [All guides](README.md) · [Quick start](#quick-start) · [Decision rules](#decision-rules) · [Reading the result](#reading-the-result) · [Shopping requirements](#shopping-requirements) · [Comparison settings](#comparison-settings) · [Supported inputs](#supported-inputs)

## Quick start

The Python import and command-line executable are both named `speceq`.

```python
from speceq import compare

result = compare("Pixel 8 256 ГБ", "Pixel 8 128 GB")
assert result.has_conflict
issue = result.conflicts[0]
print(issue.attribute, issue.expected[0].source, issue.actual[0].source)
# storage 256 ГБ 128 GB

assert compare("coffee 1 kg", "кофе 1000 г").is_match
assert compare("coffee 1 kg", "coffee").is_unknown
```

| Query | Title | Status | Evidence |
| --- | --- | --- | --- |
| 6 × 500 ml | 0,5 л × 6 | match | 6 units, 500 ml each, 3000 ml total |
| 6 × 500 ml | 3 × 1 L | conflict | same total, different count and unit volume |
| 8/256 GB | 256 GB | unknown | missing RAM |
| 205/55 R16 | 205/60 R16 | conflict | different tire profile |
| 1 TB | 1000 GB | match | decimal storage units |
| 128 GB | 128 GB or 256 GB | unknown | multiple storage values |
| iPhone 15 Pro | iPhone 15 Pro Max | conflict | phone variant |
| RTX 4060 | RTX 4060 Ti | conflict | graphics card series |
| DDR4 | DDR5 | conflict | memory generation |

## Specialized product fields

The same fields work in `parse()`, `compare()`, `compare_products()` and batch search.

| Example | Fields and canonical values |
| --- | --- |
| SO-DIMM DDR5-5600 | `memory_form_factor` SO-DIMM, `memory_type` DDR5, `memory_speed` 5600 MT/s |
| ECC RDIMM | `memory_ecc` ECC, `memory_buffering` registered, `memory_form_factor` DIMM |
| GPU 8 GB GDDR6 | `graphics_memory_type` GDDR6, `vram` 8 GB in parsed products |
| mATX LGA 1700 | `motherboard_form_factor` microATX, `cpu_socket` LGA1700 |
| SSD M.2 2280 NVMe | `drive_form_factor` M.2, `m2_size` 2280, `storage_interface` NVMe |
| Lens 24–70 mm f/2.8 | `focal_length` 24-70 mm, `aperture` 2.8 |
| Лампа Е27 3000 К 800 лм | `lamp_base` E27, `color_temperature` 3000 K, `luminous_flux` 800 lm |
| Fridge 250 L class A++ | `volume` 250000 ml, `energy_class` A++ |
| IP camera 4 MP 2.8 mm f/1.6 | `megapixels` 4 MP, `focal_length` 2.8 mm, `aperture` 1.6 |
| Harina de maíz 500 g | `flour_grain` corn, `mass` 500 g |
| Dog food salmon | `pet_food_flavor` salmon |
| SFX PSU 600 W ATX 3.1 | `psu_form_factor` SFX, `power` 600 W |
| Cast iron pan 24 cm | `diameter` 240 mm, `material` cast iron |
| Case fan 120 mm 4-pin | `fan_size` 120 mm, `pin_count` 4 |
| Garden hose 15 m 19 mm | `hose_length` 15000 mm, `hose_diameter` 19 mm |
| Filament PET-G | `filament_material` PETG |
| Managed switch 8-port 2.5 Gbps | `network_management` managed, `port_count` 8 ports, `link_speed` 2500 Mbps |
| Bolt M8 × 1.25 × 30 mm | `thread` M8, `thread_pitch` 1.25 mm, `fastener_length` 30 mm |
| Winter tires 205/55 R16 91V | `tire_season` winter, `tire` 205/55 R16, `tire_load_index` 91, `tire_speed_rating` V |
| Paint semi-gloss | `finish` semi-gloss |
| Zinc-plated bolt | `coating` zinc |
| Jeans W32 L34 | `waist` 32 in, `inseam` 34 in |
| adidas EU 42 2/3 | `shoe_size` 42⅔ EU |

Use explicit data rates such as `DDR5-5600` or `5600 MT/s`. MHz alone does
not specify a transfer rate. M.2 describes the format. A separate label
such as NVMe or SATA identifies the interface. An offer listing both
`M.2 2230/2280` leaves a request for one size unresolved.

Tire ratings compare printed values exactly. A missing requested rating
leaves the comparison unresolved. SpecEq does not evaluate safe substitutions.
Finish describes sheen (matte, satin, semi-gloss or glossy). Coating identifies
zinc plating, chrome plating or powder coating.

For adult footwear, use the same brand on both sides and specify the men's
or women's range. See the [supported charts](../ROADMAP.md#02--understand-shopping-requirements).
Jeans require both W and L labels. A single letter size does not imply either measurement.

```python
from speceq import compare

assert compare("adidas men's shoes US 9", "adidas EU 42 2/3").is_match
assert compare("Nike men's shoes US 9", "Nike UK 8").is_match
assert compare("Jeans W32L34", "Jeans W32 L30").has_conflict
assert compare("205/55 R16 91V", "205/55 R16").is_unknown
```

Use product words such as `Lens`, `Lamp` or `Bolt` for ambiguous codes.
For example, `ThinkPad E14` does not specify a lamp base. Lens ranges match
the advertised endpoints exactly. Energy grades compare the printed label
without converting between rating schemes. Litres and kilograms use the
existing volume and mass rules, which cannot distinguish load from net weight.

For metric fasteners, `M8x30` supplies length, `M8x1.25` supplies pitch and
`M8x1x30` supplies both. No default pitch is inferred. Luminous flux accepts
`lm`, `лм`, `lumen`, `lumens`, `люмен`, `люмена` and `люменов`.

## Decision rules

SpecEq uses nearby words to decide which item a color or condition describes.
For example, "blue shoes with red laces" contributes only blue. A "camera
with a new battery" has no stated camera condition, while "new battery for
camera" describes a new battery. These rules cover common phrases in five
languages, including linked parts such as "watch with silver dial and
brown strap". Both colors belong to components, so neither establishes
the watch color. A strap sold on its own keeps its color. Indirect
references and long lists of modifiers can still be ambiguous.

Color matching is directional. A blue query accepts navy or sky blue.
A navy query returns `unknown` for plain blue or dark blue and `conflict`
for sky blue. Exclusions follow the same direction. For example, `not red`
excludes scarlet and burgundy, while `not burgundy` with plain red returns
`unknown`. Extracted values preserve the recognized shade.

The [shared vocabulary](../src/speceq/_colors.py) covers 15 base colors
and 13 shades. It includes light and dark gray and brown, mint and olive
green, lilac, and metallic color names. A silver color alone does not
establish that an item is made of silver. For furniture, SpecEq treats
`natur`, `naturfarben` and `natural finish` as the color `natural`.
For example, `Schreibtisch natur mit weißen Metallbeinen` conflicts with
a request for a white desk. Only the legs are white.

### Condition and wear

The existing `condition` field can hold several observations about an
item. Check the original phrases in `Check.actual` when more than one
value is present. The [vocabulary](../src/speceq/_conditions.py) covers
common descriptions in English, Russian, German, Spanish and Polish.

| Evidence | Values |
| --- | --- |
| Sale grade | `new`, `like_new`, `used`, `open_box`, `refurbished`, `display` |
| Visible wear | `no_wear`, `cosmetic_wear`, `worn` |
| Damage, operation and sale for parts | `damaged`, `working`, `broken`, `for_parts` |

```python
from speceq import compare

assert compare("used", "Used laptop, fully functional").is_match
assert compare("new", "Phone with no visible signs of wear").is_unknown
assert compare("like new", "Camera with heavy wear").has_conflict
assert compare("broken", "Tablet with cracked screen").is_unknown
assert compare("broken", "Tablet won't power on").is_match
```

Heavy wear supports a used query. Cosmetic damage alone does not establish
the sale grade. A cracked screen can rule out like-new condition without
proving that the device cannot power on. The words “for parts” alone do
not establish a fault. Contradictory claims such as “new/used” return
`unknown`. Explicit references to packaging and separate accessories are
excluded where recognized. These rules describe seller claims and cannot
verify the actual item.

### Screen sizes

Screen sizes use inches. A labeled size such as “68.58 cm screen” converts
to 27 inches (2.54 cm per inch, rounded to six decimal places). SpecEq
also reads “TV OLED 139.7 cm” as 55 inches. Explicit widths and dimensions
such as “TV 139.7 cm x 70 cm” are excluded. Conversion uses the stated
value, so 109 cm and 43 inches differ under exact comparison.

Screen labels include “58in HDR” on a TV and “27-calowy” on a monitor.
`Notebook 15.6″ with free 24″ monitor` has one main screen of 15.6 inches.
The parser also skips case compatibility ranges in bundles. A title
offering several sizes such as “Laptop 13 / 14 inch” is ambiguous.

### Interpreting decisions

- `match` means the title satisfies all extracted query requirements.
- `conflict` means a field disagrees or a contextual rule detects a mismatch.
  A conflict takes priority over missing evidence.
- `unknown` covers missing fields, ambiguous alternatives for one field,
  and queries without recognized specifications. Keep these candidates for further review.

The comparison is directional. Extra title attributes are ignored unless they trigger a contextual conflict.

```python
from speceq import compare_many, extract

titles = ["8/128 GB", "8/256 GB", "phone"]
print([r.status for r in compare_many("256 GB", titles)])
# ['conflict', 'match', 'unknown']
print(extract("12 × 0,33 л"))
```

`compare_many` parses the query once and yields results in order.
`extract` returns immutable Spec objects. Each contains attribute, normalized
value as a string, canonical unit and exact source text. Use `result.to_dict()`
for JSON serialization.

## Reading the result

Use `compare` for field-level evidence and a three-way decision. It combines
explicit unit checks with 39 ordered catalog rules. These cover phone variants,
SIM types, electronics, brands and model codes, apparel sizes, tire indices,
optical powers, packaging and more. Contextual conflicts quote the entire pair
and identify the rule in `Check.attribute`. The first rule to fire wins.

Exactly one of these boolean properties is true. The same fields appear in CLI JSON.

| status | is_match | has_conflict | is_unknown |
| --- | --- | --- | --- |
| match | True | False | False |
| conflict | False | True | False |
| unknown | False | False | True |

Use `result.is_match` to select confirmed matches. Use `not result.has_conflict`
to keep both matches and candidates that need review.

```python
from speceq import compare_many

titles = ["1 kg", "500 g", "coffee"]
results = list(compare_many("coffee 1 kg", titles))
assert [r.is_match for r in results] == [True, False, False]
assert [r.has_conflict for r in results] == [False, True, False]
assert results[2].is_unknown
```

Pass a dictionary to `compare_many(query, titles, diagnostics=stats)` or
`parser.compare_many(query, titles, diagnostics=stats)` to
accumulate calls, hits and elapsed seconds for the contextual rules that run.
Streaming comparisons cache up to 256 results, evicting the oldest insertion
when full. Diagnostics retain least-recently-used eviction and use the
sequential reference rules to keep per-rule counts and timings
meaningful. Cache hits and explicit conflicts skip these checks.

## Shopping requirements

```python
from speceq import compare

assert compare("от 500 г до 1 кг", "750 g").is_match
assert compare("128 или 256 ГБ", "512 GB").has_conflict
assert compare("не менее 500 Вт", "0.6 kW").is_match
assert compare("кофе без кофеина", "coffee").is_unknown
assert compare("чехол iPhone 15", "case for iPhone 16").has_conflict
assert compare("black", "czarny").is_match
assert compare("EU 42", "US 9").is_unknown
```

In Python and JSON, each specification has an `operator`. Exact values use
`eq`, exclusions use `ne`, inclusive bounds use `ge` and `le`, and strict bounds
use `gt` and `lt`. A range produces two bounds with the original phrase as
evidence. Two numeric alternatives use `any`. A title offering multiple values
remains ambiguous even when one option satisfies the query.

## Comparison settings

The same optional keywords work
with `compare`, `compare_many`, `compare_products`, `compare_dataframe` and
`compare_product_dataframe`.

```python
from speceq import compare, compare_products

pair = compare_products(
    "Monitor 23.8 inch Black",
    "Monitor 24 inch White",
    ignore=["color"],
    tolerance={"diagonal": 0.2},
    required=["diagonal"],
)
assert pair.is_match and pair.differences == []
assert pair.applied_rules == {
    "ignored": ["color"],
    "tolerance": {"diagonal": 0.2},
    "required": ["diagonal"],
}
assert compare("coffee 1 kg", "coffee 995 g", tolerance={"mass": 5}).is_match
assert compare("coffee", "coffee", required=["mass"]).is_unknown
assert compare_products("iPhone 15", "iPhone 15", required=["storage"]).is_unknown
```

Python results expose `applied_rules`. It includes ignored fields encountered,
required checks and tolerances evaluated for unequal readings, including those
outside the limit. The CLI and `to_dict()` include the field when nonempty.

- `ignore` removes fields from the checks. Product relationships use the same
  settings, so two color variants can count as `same` when color is ignored.
  Model and identifier checks remain active. Ignoring all available evidence gives `unknown`.
- `tolerance` accepts an inclusive absolute difference between two single exact
  values after unit conversion. Limits, ranges and alternatives keep their usual
  meaning. A pack total is skipped when a component is ignored or accepted by
  tolerance, unless the total has its own tolerance or is required.
- `required` requires a field in the candidate for search and on both sides for
  product comparisons. A missing or ambiguous value gives `unknown`. An explicit
  conflict still wins. An ignored field cannot be required or given a tolerance.

Use the following numeric fields and units for all three settings.

| Fields | Unit |
| --- | --- |
| `diagonal` | inches |
| `mass`, `total_mass` | g |
| `volume`, `total_volume` | ml |
| `storage`, `ram` | GB |
| `link_speed`, `port_count` | Mbps, ports respectively |
| `battery`, `frequency`, `power`, `count` | mAh, Hz, W, pieces respectively |

`ignore` and `required` also accept `color`, `material`, `condition`, `grade`,
`caffeine`, `sugar`, `shoe_size`, `tire`, `dimensions` and `viscosity`.
The [specialized fields](#specialized-product-fields) also support both settings.
Pass one field name or an iterable of names. Unknown fields, conflicting
settings and negative or non-finite tolerances raise an error.

### IP cameras and product variants

```python
from speceq import compare

assert compare("IP camera at least 4 MP 2.8mm", "IP-камера 6 Мп 2,8 мм").is_match
assert compare("IP camera 4 MP 2.8 mm", "IP camera 4 MP").is_unknown
assert compare("PSU SFX at most 750 W", "ATX power supply 550 W").has_conflict
```

The parser reads the advertised megapixel count in IP or surveillance
camera titles. It does not infer a count from a video label such as 4K.
A zoom range such as 2.8–12 mm is compared as a complete lens specification.
A pair of housing dimensions such as 80 × 100 mm does not supply a focal length.

Food terms require a flour or pet food context. Multiple flavors in one
title can leave the result unknown. Power supply formats include ATX,
SFX, SFX-L and TFX. An ATX version label such as ATX 3.1 by itself does
not establish the physical format.

### Sizes, quantities and networking

```python
from speceq import compare

assert compare("at least 1000 pcs", "1500 pcs").is_match
assert compare("como máximo 2 kg", "2500 g").has_conflict
assert compare("Fan >=120 mm", "Fan 14 cm").is_match
assert compare("Switch 8 ports 1 Gbps", "8-port switch 1000 Mbps").is_match
```

A bounded pack count does not establish an exact total mass or volume.
Hose lengths use metres or centimetres and hose diameters use millimetres.
Fan dimension tuples stay separate from a single fan size.
Material labels include aluminium, cast iron, stainless steel, wool, jute,
linen and nylon. PLA, ABS, TPU and PETG require filament context.

Link speeds use decimal conversion. A capital B in `GBps` indicates bytes
and does not trigger a bit-rate check. The parser compares explicit port
counts and management labels. It does not infer a device's switching capacity.

### Interfaces, panels and letter sizes

SpecEq 0.10 exposes these fields through `extract()`,
`parse().get()`, comparison checks, `ignore` and `required`.

| Field | Examples | Canonical values |
| --- | --- | --- |
| `storage_interface` | NVMe, Serial ATA, SAS | NVMe, SATA, SAS |
| `sata_version`, `pcie_version` | SATA III, PCI-E Gen 4, PCIe 4.0 | 3, 4, 4 |
| `panel_type` | IPS, VA, TN, OLED, QD-OLED, AMOLED, QLED | QD-OLED and WOLED map to OLED |
| `clothing_size` | T-shirt 2XL, Куртка XXL, talla M | XXS through 5XL, including XXL and XXXL |
| `usb_connector` | Type-C, USB-A, USB-B, Micro-USB, Mini-USB | USB-C, USB-A, USB-B, Micro-USB, Mini-USB |
| `video_connector` | HDMI, DP, DVI, VGA | HDMI, DisplayPort, DVI, VGA |
| `usb_version`, `hdmi_version`, `displayport_version` | USB 3.2, HDMI 2.1, DP 1.4 | 3.2, 2.1, 1.4 |
| `wifi_generation`, `bluetooth_version`, `thunderbolt_version` | Wi-Fi 6E, BT 5.3, Thunderbolt 4 | 6E, 5.3, 4 |

```python
from speceq import compare, parse

assert parse("SSD NVMe PCIe Gen4").get("pcie_version") == "4"
assert compare("T-shirt XXL", "Koszulka 2XL").is_match
assert compare('Monitor 27" IPS', 'Monitor 27" OLED').has_conflict
assert compare("USB 3.2", "USB-C").is_unknown
assert compare("HDMI", "HDMI + DisplayPort").is_unknown
```

Versions are exact advertised requirements. A difference does not establish
physical incompatibility. Multiple values of one field leave that check
unknown. SpecEq does not infer a storage protocol from M.2, a USB version
from the connector, or a numeric size from an apparel label. Letter sizes
require a recognized clothing or size term or a standalone size code.

## Supported inputs

| Field | Examples | Convention |
| --- | --- | --- |
| Storage and RAM | 8/256 GB, 16 GB RAM, ОЗУ 8 ГБ, 1 ТБ | unlabelled GB means storage, 1 TB = 1000 GB |
| Mass and volume | 250 g, 0,25 кг, 750 мл, 1.5 L | grams and milliliters |
| Packs | 6x500ml, 500 мл × 6, 12 pcs, 12 шт, 12 Stück, 12 uds, 12 szt | explicit multipliers preserve unit size, count and total |
| Dimensions | 20×30 см, 200x300x10 mm | ordered axes, one trailing unit, millimeters |
| Tires and oil | 205/55R16, 5W-30 | compare the whole designation |
| Power, frequency, battery | 2 кВт, 120 Hz, 5000 mAh | W, Hz, mAh |
| Diagonal | до 15 дюймов, 17.3", 24 Zoll | inches |
| Attributes | refurbished, wie neu, como nuevo, jak nowy, navy blue, cuero auténtico, skóra syntetyczna | selected condition, color and material labels |
| Ingredients | decaf, без сахара, sin cafeína | explicit presence or absence |
| Accessories | iPhone 15 case, защитное стекло Pixel 8 | type and target model |
| Footwear | Nike men's shoes EU 42, Nike US 8.5 | selected adult Nike and adidas charts |

### Scope and limitations

SpecEq checks recognized fields only. Two unrelated products with the same
capacity can match. Model and accessory rules cover selected families only.
Model-only queries with no detected conflict can return unknown. A small
unlabelled memory capacity may be RAM instead of storage. Arbitrary logical
expressions, unitless model numbers, thousands separators, binary storage
units and mixed bundles beyond the [supported phone add-ons](catalog.md#bundles-and-condition) are outside the supported
grammar. A decimal comma and a decimal point have the same meaning. Explicit
fields use exact equality unless constrained. Validate on your own catalog before
automatically discarding results.
