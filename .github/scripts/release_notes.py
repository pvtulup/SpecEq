"""Render the README highlight and GitHub release notes with Python 3.11+."""

import argparse
import re
from pathlib import Path

import tomllib

START = "<!-- whats-new:start -->"
END = "<!-- whats-new:end -->"


def render(version: str, changelog: str, readme: str) -> tuple[str, str]:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"Expected a stable version, received {version!r}")
    sections = re.split(r"^## +", changelog, flags=re.MULTILINE)[1:]
    matches = [
        s.partition("\n")[2].strip() for s in sections if s.splitlines()[0].strip() == version
    ]
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f"Expected one nonempty changelog section for {version}")
    body = matches[0]
    intro = body.split("\n\n", 1)[0]
    if intro.startswith(("-", "*", "#")):
        intro = body.splitlines()[0].lstrip("-*# ")
    if (
        readme.count(START) != 1
        or readme.count(END) != 1
        or readme.index(END) < readme.index(START)
    ):
        raise ValueError("Expected one ordered pair of What's New markers")

    url = f"https://github.com/pvtulup/SpecEq/releases/tag/v{version}"
    highlight = f"**[SpecEq {version}]({url})**\n\n{intro}"
    updated = readme.split(START)[0] + f"{START}\n{highlight}\n{END}" + readme.split(END)[1]
    notes = (
        f"{body}\n\n### Install\n\n```bash\npython -m pip install speceq=={version}\n```\n\n"
        f"[View on PyPI](https://pypi.org/project/speceq/{version}/)\n"
    )
    return updated, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args()
    version = tomllib.loads(Path("pyproject.toml").read_text("utf-8"))["project"]["version"]
    readme = Path("README.md")
    updated, notes = render(
        version, Path("CHANGELOG.md").read_text("utf-8"), readme.read_text("utf-8")
    )
    readme.write_text(updated, encoding="utf-8", newline="\n")
    if args.notes:
        args.notes.write_text(notes, encoding="utf-8", newline="\n")
    print(version)


if __name__ == "__main__":
    main()
