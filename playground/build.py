"""Build a static, versioned demo and guides from one pure Python wheel."""

import re
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile

import markdown
import tomllib

root = Path(__file__).resolve().parents[1]
version = tomllib.loads((root / "pyproject.toml").read_text("utf8"))["project"]["version"]
wheel = Path(sys.argv[1])
if wheel.name != f"speceq-{version}-py3-none-any.whl":
    raise ValueError(f"Expected the pure wheel for {version}")
with ZipFile(wheel) as archive:
    if any(n.endswith((".so", ".pyd")) for n in archive.namelist()):
        raise ValueError("Browser wheel contains native code")
site = root / "build" / "pages"
out = site / f"v{version}"
(out / "docs").mkdir(parents=True, exist_ok=True)
(site / "index.html").write_text(
    f'<!doctype html><meta http-equiv="refresh" content="0;url=./v{version}/">'
    f'<a href="./v{version}/">SpecEq {version}</a>',
    "utf8",
)
shutil.copyfile(wheel, out / "speceq.whl")
for name in ("app.js", "worker.js", "style.css", "index.html"):
    text = (root / "playground" / name).read_text("utf8")
    (out / name).write_text(text.replace("@VERSION@", version), "utf8")

repo = f"https://github.com/pvtulup/SpecEq/blob/v{version}/"


def link(match):
    href = match[1]
    if href.startswith("../"):
        href = repo + href[3:]
    elif not href.startswith(("https:", "http:", "#")):
        href = href.replace(".md", ".html").replace("README.html", "index.html")
    return f'href="{href}"'


for path in (root / "docs").glob("*.md"):
    html = markdown.markdown(path.read_text("utf8"), extensions=["tables", "fenced_code", "toc"])
    html = re.sub(r'href="([^"]+)"', link, html)
    name = "index" if path.stem == "README" else path.stem
    (out / "docs" / f"{name}.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>SpecEq {version} · {name}</title><link rel="stylesheet" href="../style.css">'
        f'<main class="guide"><header><a href="../">← Playground</a>'
        f'<a href="./">SpecEq {version} docs</a></header>{html}</main></html>',
        "utf8",
    )
print(out)
