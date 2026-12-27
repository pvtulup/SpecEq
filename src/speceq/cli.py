"""JSON for a pair, JSON Lines for CSV batches."""

import argparse
import csv
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ._policy import Policy
from .core import _compare_query
from .normalization import normalize
from .parsing import parse
from .products import _compare_products


def main() -> int:
    parser = argparse.ArgumentParser(prog="speceq", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("parse", help="extract structured product data as JSON").add_argument(
        "text"
    )
    commands.add_parser("normalize", help="standardize a product title").add_argument("text")
    pair = commands.add_parser("compare", help="compare two strings")
    pair.add_argument("query")
    pair.add_argument("title")
    products = commands.add_parser("products", help="compare two product titles symmetrically")
    products.add_argument("left")
    products.add_argument("right")
    batch = commands.add_parser("batch", help="read UTF-8 CSV with query,title columns")
    batch.add_argument("file", type=Path)
    for command in (pair, products, batch):
        command.add_argument("--ignore", action="append", metavar="FIELD")
        command.add_argument("--required", action="append", metavar="FIELD")
        command.add_argument("--tolerance", action="append", default=[], metavar="FIELD=VALUE")
    if args_encoding := getattr(sys.stdout, "reconfigure", None):
        args_encoding(encoding="utf-8")
    args = parser.parse_args()
    if args.command == "normalize":
        print(normalize(args.text))
        return 0
    if args.command == "parse":
        print(json.dumps(parse(args.text).to_dict(), ensure_ascii=False, indent=2))
        return 0
    limits = {}
    for setting in args.tolerance:
        field, _, value = setting.partition("=")
        if field in limits:
            parser.error(f"duplicate tolerance for {field}")
        try:
            limits[field] = Decimal(value)
        except InvalidOperation:
            parser.error(f"expected --tolerance FIELD=VALUE, got {setting!r}")
    try:
        policy = Policy(args.ignore, limits, args.required)
    except ValueError as exc:
        parser.error(str(exc))
    if args.command in ("compare", "products"):
        decision = (
            _compare_query(args.query, args.title, policy)
            if args.command == "compare"
            else _compare_products(args.left, args.right, policy)
        )
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        return 0
    try:
        with args.file.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            headers = reader.fieldnames or []
            if not {"query", "title"} <= set(headers):
                parser.error("CSV requires query,title columns")
            if len(set(headers)) != len(headers):
                parser.error("CSV column names must be unique")
            for row in reader:
                if None in row or None in row.values():
                    parser.error(f"invalid column count at line {reader.line_num}")
                result = _compare_query(row["query"], row["title"], policy)
                print(json.dumps({"line": reader.line_num, **result.to_dict()}, ensure_ascii=False))
    except (OSError, UnicodeError, csv.Error) as exc:
        parser.error(str(exc))
    return 0
