from itertools import repeat

import pytest

from speceq import AuditIssue, Negative, Parser, audit, compare, mine_negatives
from speceq._native import BLOCK_SIZE


def test_audit_reports_only_disagreements_with_evidence():
    rows = [
        ("DDR4", "DDR5", True),
        ("SSD 1TB", "SSD 1000GB", 0),
        ("SSD 1TB", "SSD", 1),
        ("SSD 1TB", "SSD", 0),
        ("SSD 1TB", "SSD 1000GB", True),
        ("DDR4", "DDR5", False),
    ]
    assert list(audit(iter(rows))) == [
        AuditIssue(0, "DDR4", "DDR5", True, compare("DDR4", "DDR5")),
        AuditIssue(1, "SSD 1TB", "SSD 1000GB", False, compare("SSD 1TB", "SSD 1000GB")),
    ]
    assert list(audit([])) == []


def test_interleaved_audit_preserves_order_and_duplicate_rows():
    rows = [
        ("SSD 256 GB", f"SSD {i} GB", 1) if i % 2 else ("coffee 1 kg", f"coffee {i} g", 0)
        for i in range(1, BLOCK_SIZE * 2)
    ]
    rows += [rows[0], ("coffee 1 kg", "coffee 1000 g", 0)]
    expected = []
    for i, (q, t, label) in enumerate(rows):
        result = compare(q, t)
        if not result.is_unknown and result.is_match != bool(label):
            expected.append(AuditIssue(i, q, t, bool(label), result))
    assert list(audit(iter(rows))) == expected


def test_audit_reads_at_most_one_block_before_first_issue():
    def rows():
        yield from repeat(("DDR4", "DDR5", 1), BLOCK_SIZE)
        pytest.fail("read into the next block")

    assert next(audit(rows())).index == 0


@pytest.mark.parametrize("label", [None, "1", "False", 2, -1, 0.5])
def test_bad_labels_are_not_coerced(label):
    with pytest.raises(ValueError, match="label at index 1"):
        list(audit([("DDR4", "DDR5", 1), ("a", "b", label)]))


def test_mining_ranks_real_titles_skipping_missing_unrelated_and_multi_conflicts():
    q = "iPhone 15 128GB black"
    titles = [
        "iPhone 15 256GB black new sealed",
        "iPhone 15 128GB black",
        "iPhone 15 256GB",
        "iPhone 15 256GB white",
        "SSD 256GB black",
        "iPhone 15 256GB black",
        "iPhone 15 256GB black",
        "iPhone 14 128GB black",
    ]
    found = mine_negatives(q, iter(titles))
    assert [n.index for n in found] == [5, 7, 0]
    assert found[0] == Negative(5, titles[5], 4 / 6, compare(q, titles[5]))
    assert found[1].result.conflicts[0].attribute == "phone"
    assert mine_negatives(q, titles, limit=1) == found[:1]


def test_top_k_across_blocks_and_stable_ties():
    titles = [f"SSD 512GB extra long SKU {i}" for i in range(BLOCK_SIZE)]
    titles += ["SSD 512GB", "SSD 512GB", "SSD 128GB", titles[0]]
    assert [x.index for x in mine_negatives("SSD 256GB", titles, limit=3)] == [
        BLOCK_SIZE,
        BLOCK_SIZE + 2,
        0,
    ]


def test_mining_needs_context_and_handles_model_numbers_and_unicode():
    assert not mine_negatives("256GB black", ["128GB black"])
    assert not mine_negatives("coffee 1kg", ["tea 500g"])
    assert not mine_negatives("SSD 1TB", [])
    assert mine_negatives("DDR4", ["DDR5"])[0].title == "DDR5"
    assert mine_negatives("КОФЕ 1 кг", ["кофе 500 г"])[0].result.has_conflict


def test_audit_and_mining_reuse_custom_units_and_policy():
    parser = Parser(attributes={"pressure": {"unit": "bar", "units": {"kPa": 0.01}}})
    q = "pump 8 bar black"
    titles = ["pump 795 kPa white", "pump 6 bar white"]
    opts = dict(parser=parser, ignore="color", tolerance={"pressure": 0.1})
    issues = list(audit(((q, t, 1) for t in titles), **opts))
    negatives = mine_negatives(q, titles, **opts)
    assert [n.index for n in negatives] == [1]
    assert len(issues) == 1
    assert (
        issues[0].result
        == negatives[0].result
        == parser.compare(q, titles[1], ignore="color", tolerance={"pressure": 0.1})
    )
    assert not mine_negatives(q, titles, required="mass", **opts)


@pytest.mark.parametrize("limit", [True, 0, -1, 1.5])
def test_invalid_limit(limit):
    with pytest.raises(ValueError, match="limit"):
        mine_negatives("SSD", [], limit=limit)


def test_invalid_dataset_inputs():
    with pytest.raises(ValueError, match="index 0"):
        list(audit([("SSD", "SSD")]))
    with pytest.raises(ValueError, match="title at index 1"):
        mine_negatives("SSD", ["SSD", " "])
    with pytest.raises(TypeError, match="titles"):
        mine_negatives("SSD", "SSD")
