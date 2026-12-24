"""Small diagnostic cases outside the scored corpus. Each pair differs on one requirement."""

from speceq import compare

CASES = (
    ("Display resolution", 'Monitor 27" 1920x1080', 'Monitor 27" 2560x1440'),
    ("Display panel", 'Monitor 27" IPS', 'Monitor 27" OLED'),
    ("Drive protocol", "SSD NVMe 1 TB", "SSD SATA 1 TB"),
    ("PCIe generation", "SSD 1 TB PCIe 4.0", "SSD 1 TB PCIe 3.0"),
    ("Apparel size", "T-shirt cotton XL", "T-shirt cotton S"),
    ("Paint finish", "Краска 5 л матовая", "Краска 5 л глянцевая"),
    ("Energy class", "Fridge 250 L class A", "Fridge 250 L class F"),
    ("Food form", "Coffee 250 g ground", "Coffee 250 g beans"),
    ("Wi-Fi generation", "Router Wi-Fi 6", "Router Wi-Fi 5"),
    ("Lens aperture", "Lens 50 mm f/1.8", "Lens 50 mm f/2.8"),
    ("Bolt thread", "Bolts M8 x 30 mm", "Bolts M6 x 30 mm"),
    ("Cable version", "Cable HDMI 2.1 2 m", "Cable HDMI 2.0 2 m"),
    ("Lamp base", "Lamp E27 10 W", "Lamp E14 10 W"),
    ("Oil viscosity", "Motor oil 5W-30 4 L", "Motor oil 5W-40 4 L"),
)

if __name__ == "__main__":
    print("| Requirement | Query | Title | Decision | Checks |")
    print("| --- | --- | --- | --- | --- |")
    for field, query, title in CASES:
        result = compare(query, title)
        checks = ", ".join(c.attribute for c in result.checks) or "—"
        print(f"| {field} | {query} | {title} | {result.status} | {checks} |")
