"""JSON for a pair, JSON Lines for CSV batches."""

import argparse
import csv
import json
import sys
from pathlib import Path

from .core import compare
from .products import compare_products


def main() -> int:
    parser = argparse.ArgumentParser(prog="speccheck", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pair = commands.add_parser("compare", help="compare two strings")
    pair.add_argument("query")
    pair.add_argument("title")
    products = commands.add_parser("products", help="compare two product titles symmetrically")
    products.add_argument("left")
    products.add_argument("right")
    batch = commands.add_parser("batch", help="read UTF-8 CSV with query,title columns")
    batch.add_argument("file", type=Path)
    if args_encoding := getattr(sys.stdout, "reconfigure", None):
        args_encoding(encoding="utf-8")
    args = parser.parse_args()
    if args.command in ("compare", "products"):
        decision = (
            compare(args.query, args.title)
            if args.command == "compare"
            else compare_products(args.left, args.right)
        )
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        return 0
    try:
        with args.file.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if not {"query", "title"} <= set(reader.fieldnames or []):
                parser.error("CSV requires query,title columns")
            for row in reader:
                if None in row or None in row.values():
                    parser.error(f"invalid column count at line {reader.line_num}")
                result = compare(row["query"], row["title"])
                print(json.dumps({"line": reader.line_num, **result.to_dict()}, ensure_ascii=False))
    except (OSError, UnicodeError, csv.Error) as exc:
        parser.error(str(exc))
    return 0
