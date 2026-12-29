"""On-demand numeric features preserve the public comparison contract."""

import json

import pytest

from speceq import Parser, compare, compare_many, compare_products, parse, parse_many


def test_partial_evidence_and_unchecked_fields():
    result = compare("SSD 1 TB black", "SSD 1000 GB")
    original = result.to_dict()
    features = result.features()
    assert result.is_unknown
    assert features["score"] == result.score == 0.5
    assert features["coverage"] == result.coverage == 0.5
    assert features["matched_count"] == features["missing_count"] == features["unknown_count"] == 1
    assert features["field.storage.match"] == features["field.storage.numeric"] == 1
    assert features["field.storage.gap"] == 0
    assert features["field.color.unknown"] == features["field.color.missing"] == 1
    assert not any(key.startswith("field.ram.") for key in features)
    assert json.loads(json.dumps(features, allow_nan=False)) == features
    features.clear()
    assert result.features()["check_count"] == 2
    assert result.to_dict() == original
    assert "features" not in original and "score" not in original


def test_score_never_overrides_conflict():
    result = compare("Laptop 16 GB RAM 1 TB SSD", "Laptop 8 GB RAM 1 TB SSD")
    row = result.features()
    assert result.score == 0.5 and result.coverage == 1
    assert result.has_conflict and row["conflict_count"] == row["field.ram.conflict"] == 1
    assert row["numeric_count"] == 2
    assert row["mean_gap"] == 0.25
    assert row["max_gap"] == row["field.ram.gap"] == 0.5


def test_empty_and_ambiguous_checks():
    empty = compare("SSD", "SSD")
    assert empty.score == empty.coverage == 0
    assert not any(empty.features().values())
    row = compare("SSD 256 GB", "SSD 128 GB / 512 GB").features()
    assert row["field.storage.unknown"] == 1
    assert row["missing_count"] == 0
    assert "field.storage.gap" not in row


def test_custom_attributes_and_policy():
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"MPa": 10}}})
    row = parser.compare(
        "pump 1 MPa black",
        "pump 8 bar red",
        ignore=["color"],
        tolerance={"pressure": 2},
        required=["pressure"],
    ).features()
    assert row["score"] == row["coverage"] == 1
    assert row["field.pressure.gap"] == pytest.approx(0.2)
    assert not any(key.startswith("field.color.") for key in row)
    assert compare("SSD", "SSD 1 TB", required=["storage"]).features()["missing_count"] == 0
    assert compare("SSD", "SSD", required=["storage"]).features()["missing_count"] == 1


@pytest.mark.parametrize(
    "query,title",
    [
        ("at least 128 GB", "SSD 256 GB"),
        ("iPhone 15", "iPhone 14"),
        ("black", "red"),
    ],
)
def test_skip_constraints_codes_and_categorical_values(query, title):
    row = compare(query, title).features()
    assert row["check_count"] > 0
    assert row["numeric_count"] == row["mean_gap"] == row["max_gap"] == 0


def test_listing_features_are_symmetric():
    left, right = "SSD 1 TB black", "SSD 1 TB"
    a, b = compare_products(left, right), compare_products(right, left)
    assert a.features() == b.features()
    assert a.features()["field.color.missing"] == 1
    assert a.score == a.coverage == pytest.approx(2 / 3)


def test_batch_features_match_single_comparisons():
    titles = [f"SSD {i + 240} GB black" for i in range(40)] + ["SSD", "SSD"]
    rows = [r.features() for r in compare_many("SSD 256 GB black", titles)]
    assert rows == [compare("SSD 256 GB black", t).features() for t in titles]
    assert rows[-1] is not rows[-2]


def test_pair_features_are_optional_and_reuse_parsed_products():
    q = "Samsung Galaxy S23 128 GB SKU SM-S911B"
    t = "Samsung Galaxy S24 128 GB SKU SM-S921B"
    result = compare(q, t)
    base = result.features()
    pair = result.features(q, t)
    assert pair == result.features(parse(q), parse(t))
    assert pair == result.features(parse(q), t)
    assert base.items() <= pair.items()
    assert "model.exact" not in base
    assert pair["brand.available"] == pair["brand.exact"] == pair["brand.similarity"] == 1
    for field in ("model", "sku"):
        assert pair[field + ".available"] == 1
        assert pair[field + ".exact"] == 0
        assert 0 < pair[field + ".similarity"] < 1
    assert 0 < pair["text.trigrams"] < 1
    assert "brand.exact" not in result.to_dict()


def test_identifier_presence_and_custom_brands():
    p = Parser(brands={"Northwind": ["NW"]})
    a, b = "NW SSD SKU AB-123", "Northwind SSD SKU ab-123"
    r = p.compare(a, b)
    row = r.features(p.parse(a), p.parse(b))
    assert row["brand.exact"] == row["sku.exact"] == 1
    assert row["model.available"] == row["model.similarity"] == 0
    assert r.features(a, b)["brand.available"] == 0


def test_numeric_tokens_do_not_override_units():
    q, t = "SSD 1 TB", "SSD 1000 GB"
    row = compare(q, t).features(q, t)
    assert row["field.storage.gap"] == 0
    assert row["numbers.jaccard"] == 0
    assert row["numbers.coverage"] == 0
    assert row["numbers.count_gap"] == 0
    q, t = "Масса 1,50 кг", "Масса 1.5 kg"
    assert compare(q, t).features(q, t)["numbers.jaccard"] == 1


def test_directional_overlap_and_empty_values():
    q, t = "SSD 256 GB", "Black SSD 256 GB"
    features = compare(q, t).features(q, t)
    assert not any(key.startswith("detail.") for key in features)
    assert features["words.jaccard"] == pytest.approx(2 / 3)
    assert features["words.coverage"] == 1
    assert features["words.count_gap"] == 1
    assert compare(t, q).features(t, q)["words.coverage"] == pytest.approx(2 / 3)
    row = compare("", "").features("", "")
    assert row["text.trigrams"] == row["numbers.jaccard"] == row["sku.exact"] == 0
    json.dumps(row, allow_nan=False)


def test_pair_features_for_product_and_batch():
    q = "Apple iPhone 15"
    titles = [f"iPhone 15 SKU AX-{i:04d}" for i in range(35)]
    left = parse(q)
    for result, product, t in zip(compare_many(q, titles), parse_many(titles), titles, strict=True):
        assert result.features(left, product) == compare(q, t).features(q, t)
        assert compare_products(q, t).features(left, product)["model.exact"] == 1


def test_pair_inputs_must_come_together():
    r = compare("Camera", "Camera")
    with pytest.raises(TypeError, match="both"):
        r.features("Camera")
    with pytest.raises(TypeError, match="right"):
        r.features("Camera", 42)
