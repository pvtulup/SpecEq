"""Independent, directional query relevance labels from literal phrase evidence."""

import csv
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def make_reader(lexicon):
    phrases = {}
    for entry in lexicon:
        pair = entry["kind"], entry["value"]
        for alias in entry["aliases"]:
            phrase = normalize(alias)
            if not phrase or phrases.setdefault(phrase, pair) != pair:
                raise ValueError(f"Empty or ambiguous phrase: {alias!r}")

    # Longer alternatives must take precedence at any shared starting point.
    choices = sorted(phrases, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, choices)) + r")(?!\w)")

    def read(text):
        found = {}
        for match in pattern.finditer(normalize(text)):
            kind, value = phrases[match[0]]
            if found.setdefault(kind, value) != value:
                raise ValueError(f"Multiple {kind} values in {text!r}")
        return found

    return read


def judge(request, offer):
    missing = False
    for kind, wanted in request.items():
        if kind not in offer:
            missing = True
        elif offer[kind] != wanted:
            return "no"
    return "unsure" if missing or not request else "yes"


def main():
    read = make_reader(json.loads((HERE / "lexicon.json").read_text(encoding="utf-8-sig")))
    rows = {}
    with (HERE / "blind.csv").open(encoding="utf-8-sig", newline="") as stream:
        for record in csv.DictReader(stream):
            key = record["id"]
            if not key or key in rows:
                raise ValueError(f"Missing or duplicate id {key!r}")
            rows[key] = judge(read(record["query"]), read(record["title"]))
    with (HERE / "a.csv").open("w", encoding="utf-8", newline="") as stream:
        output = csv.writer(stream)
        output.writerow(["id", "label"])
        output.writerows(rows.items())
    print(len(rows), dict(Counter(rows.values())))


if __name__ == "__main__":
    main()
