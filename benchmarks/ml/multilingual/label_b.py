"""Independent directional shopping relevance annotations, using displayed text only."""

import csv
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Retain punctuation inside literal terms (in particular decimal commas).
BREAKS = re.compile(r"([;|·]|(?<!\d),|,(?!\d))")
END = None


def tokenize(text):
    return BREAKS.sub(r" \1 ", text.casefold()).split()


def index_terms(entries):
    root = {}
    for entry in entries:
        meaning = entry["kind"], entry["value"]
        for alias in entry["aliases"]:
            path = tokenize(alias)
            if not path:
                raise ValueError("Empty alias")
            node = root
            for part in path:
                node = node.setdefault(part, {})
            node.setdefault(END, set()).add(meaning)
    return root


def extract(text, terms):
    words = tokenize(text)
    candidates = []
    for start in range(len(words)):
        node = terms
        for pos in range(start, len(words)):
            node = node.get(words[pos])
            if node is None:
                break
            if END in node:
                candidates.append((start - pos - 1, start, node[END]))
    claimed = [False] * len(words)
    fields = {}
    for neg_length, start, meanings in sorted(candidates):
        stop = start - neg_length
        if any(claimed[start:stop]):
            continue
        claimed[start:stop] = [True] * (stop - start)
        if len(meanings) != 1:
            raise ValueError(f"Ambiguous phrase in {text!r}: {meanings!r}")
        kind, value = next(iter(meanings))
        if kind in fields and fields[kind] != value:
            raise ValueError(f"Multiple {kind} values in {text!r}")
        fields[kind] = value
    return fields


def classify(request, offer):
    if any(request[k] != offer[k] for k in request.keys() & offer.keys()):
        return "no"
    if not request or not request.keys() <= offer.keys():
        return "unsure"
    return "yes"


def main():
    terms = index_terms(json.loads((HERE / "lexicon.json").read_text(encoding="utf-8-sig")))
    rows = {}
    with (HERE / "blind.csv").open(encoding="utf-8-sig", newline="") as src:
        for record in csv.DictReader(src):
            rid = record["id"]
            if not rid or rid in rows:
                raise ValueError(f"Missing or duplicate id {rid!r}")
            request = extract(record["query"], terms)
            offer = extract(record["title"], terms)
            rows[rid] = classify(request, offer)
    with (HERE / "b.csv").open("w", encoding="utf-8", newline="") as dst:
        writer = csv.writer(dst, lineterminator="\n")
        writer.writerow(("id", "label"))
        writer.writerows(rows.items())
    print(len(rows), dict(Counter(rows.values())))


if __name__ == "__main__":
    main()
