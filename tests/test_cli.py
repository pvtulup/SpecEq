import json
import subprocess
import sys

import pytest


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "speceq", *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_title_commands():
    title = "Айфон15про 256гб"
    clean = cli("normalize", title)
    assert clean.returncode == 0
    assert clean.stdout.strip() == "iPhone 15 Pro 256 GB"
    parsed = cli("parse", title)
    assert parsed.returncode == 0
    data = json.loads(parsed.stdout)
    assert data["original"] == title
    assert data["normalized"] == clean.stdout.strip()
    assert data["attributes"]["storage"] == "256 GB"


def test_pair():
    result = cli("compare", "чай 1 кг", "чай 500 г")
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["has_conflict"] is True
    assert data["is_match"] is False
    assert data["is_unknown"] is False
    assert data["checks"][0]["expected"][0]["source"] == "1 кг"


def test_csv(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text('query,title\n"0,5 л",500 ml\n1kg,tea\n', encoding="utf-8-sig")
    result = cli("batch", path)
    assert result.returncode == 0
    assert [
        (row["line"], row["status"]) for row in map(json.loads, result.stdout.splitlines())
    ] == [(2, "match"), (3, "unknown")]


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"query\n1kg",
        b"query,title\n1kg",
        b"query,title\n1,2,3",
        b"query,title\n\xff,1",
        b'query,title\n"open',
    ],
)
def test_invalid_input(tmp_path, content):
    path = tmp_path / "invalid.csv"
    path.write_bytes(content)
    result = cli("batch", path)
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
