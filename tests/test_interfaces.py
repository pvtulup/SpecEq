"""Explicit interface, screen, connectivity and apparel requirements."""

import pytest

from speceq import (
    compare,
    compare_many,
    compare_products,
    extract,
    filter_results,
    parse,
    parse_many,
    rerank,
)


@pytest.mark.parametrize(
    "field,query,equivalent,other,missing",
    [
        ("storage_interface", "SSD NVMe", "SSD nvme", "SSD SATA", "SSD M.2"),
        ("sata_version", "SATA III", "SATA 3.0", "SATA II", "SATA 2 TB"),
        ("pcie_version", "PCIe 4.0", "PCI-E Gen 4", "PCIe Gen3", "PCIe x4"),
        ("panel_type", "Monitor VA", "VA 144Hz", "Monitor IPS", "Monitor 27″"),
        ("panel_type", "OLED", "QD-OLED", "TN", "UPS 1000 VA"),
        ("clothing_size", "T-shirt XXL", "Koszulka 2XL", "Camiseta S", "T-shirt cotton"),
        ("clothing_size", "Куртка M", "Jacke Größe M", "Kurtka XL", "Куртка"),
        ("video_connector", "HDMI", "HDMI2.1", "DisplayPort", "Monitor"),
        ("video_connector", "DP", "DisplayPort 1.4", "VGA", "Cable"),
        ("usb_connector", "USB-C", "Type C", "USB-A", "USB 3.2"),
        ("usb_version", "USB 3.2", "USB-C 3.2", "USB 2.0", "USB Type-C"),
        ("wifi_generation", "Wi-Fi 6E", "WiFi6E", "Wi-Fi 6", "Wi-Fi 5 GHz"),
        ("hdmi_version", "HDMI 2.1", "HDMI2.1", "HDMI 2.0", "HDMI 2.0 m"),
        ("displayport_version", "DP 1.4", "DisplayPort 1.4", "DP 2.1", "DisplayPort"),
        ("bluetooth_version", "Bluetooth 5.3", "BT 5.3", "Bluetooth 5.2", "Bluetooth"),
        ("thunderbolt_version", "Thunderbolt 4", "Thunderbolt4", "Thunderbolt 3", "USB-C"),
    ],
)
def test_attribute_decisions(field, query, equivalent, other, missing):
    assert parse(query).get(field) == parse(equivalent).get(field) is not None
    titles = [equivalent, other, missing]
    expected = [compare(query, title) for title in titles]
    assert [r.status for r in expected] == ["match", "conflict", "unknown"]
    assert field in {c.attribute for c in expected[1].conflicts}
    assert field in compare_products(query, other).differences
    assert list(compare_many(query, titles * 12)) == expected * 12
    assert list(parse_many(titles * 12)) == list(map(parse, titles)) * 12


@pytest.mark.parametrize(
    "query, title",
    [
        ("USB-C", "USB-A/C"),
        ("USB-C", "USB-A to USB-C"),
        ("USB 3.2", "USB 3.0/3.2"),
        ("Wi-Fi 6", "Wi-Fi 6/7"),
        ("XL", "T-shirt L/XL"),
        ("NVMe", "SSD SATA/NVMe"),
    ],
)
def test_ambiguous_offers(query, title):
    assert compare(query, title).is_unknown
    assert all(r.is_unknown for r in compare_many(query, [title] * 32))


@pytest.mark.parametrize(
    "title,field",
    [
        ("Galaxy S", "clothing_size"),
        ("M.2 SSD", "clothing_size"),
        ("Cable 2 m", "clothing_size"),
        ("Men's shirt", "clothing_size"),
        ("UPS 750 VA", "panel_type"),
        ("SSD SATA 1 TB", "sata_version"),
        ("Wi-Fi 5.0 GHz", "wifi_generation"),
        ("USB-C 2 m", "usb_version"),
    ],
)
def test_unrelated_tokens(title, field):
    assert not any(s.attribute == field for s in extract(title))
    assert parse(title).get(field) is None


def test_policies_and_search():
    q = "Monitor 27″ IPS"
    titles = ["Monitor 27″ OLED", "Monitor 27″", "Monitor 27″ IPS"]
    assert filter_results(q, titles * 12) == titles[1:] * 12
    assert rerank(q, titles) == titles[::-1]
    assert compare(q, titles[0], ignore=["panel_type"]).is_match
    assert compare("27″", titles[1], required=["panel_type"]).is_unknown
    assert compare("SATA3", "SATA III").is_match
    assert compare("Monitor HDMI", "Monitor DisplayPort").has_conflict
    assert compare("HDMI", "HDMI + DisplayPort").is_unknown
    assert compare("USB4", "USB 4.0").is_match
    assert compare("SSD 1 TB PCIe 4.0", "SSD 1 TB PCIe 3.0", ignore=["pcie_version"]).is_match
