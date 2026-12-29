"""Set native wheel requirements from the same lists as the legacy extras."""

import json
import sys
from pathlib import Path

import tomllib

# PEP 508 platform markers cannot distinguish musl from glibc.
target = sys.argv[1]
path = Path("pyproject.toml")
source = path.read_text(encoding="utf-8")
project = tomllib.loads(source)["project"]
extras = project["optional-dependencies"]
dependencies = extras["pandas"] + extras["polars"]
if "musl" not in target and target != "aarch64-pc-windows-msvc":
    dependencies += extras["ml"]
assert "dependencies" not in project
source = source.replace("[project]\n", f"[project]\ndependencies = {json.dumps(dependencies)}\n")
assert tomllib.loads(source)["project"]["dependencies"] == dependencies
path.write_text(source, encoding="utf-8")
