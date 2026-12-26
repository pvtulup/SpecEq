"""Export blind review packets for the 0.12 search benchmarks."""

import csv
import hashlib
import io
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).parent
LANGUAGES = ("en", "ru", "de", "es", "pl")
GUIDE = """Would this listing satisfy the shopping request?
Work alone, without looking up source labels, rankings or SpecEq results.
Use the query, title and catalog_fact (extra listing information, sometimes
in English). A blank fact supplies no extra information.

Enter yes if the product type and all requested properties match.
Enter no if any requirement clearly fails, including an accessory instead
of the product. Enter unclear if evidence is insufficient or contradictory
and you cannot decide. Explain no and unclear briefly in note in your language.
Flag implausible facts or ambiguous wording even if you can decide.

Treat quantities as exact unless a minimum or maximum is given (inclusive).
Accept equivalent units. External drives use decimal capacities (1 TB = 1000 GB).
MicroSDXC is a microSD card. Check both bottle volume and count for water,
and total sheet count for paper.

Return the UTF-8 CSV with decision and note filled in. Keep IDs and inputs intact.
"""


def digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(("speceq-0.12", *parts)).encode()).hexdigest()


def sample(language: str):
    for version, folder in (("v1", ROOT), ("v2", ROOT / "v2")):
        with (folder / f"{language}.csv").open(encoding="utf-8-sig") as source:
            rows = list(csv.DictReader(source))
        groups = defaultdict(set)
        for row in rows:
            intent = row["intent"]
            category = intent.rsplit("_", 1)[0] if version == "v2" else intent
            groups[category].add(intent)
        selected = {
            min(intents, key=lambda name: digest(language, name)) for intents in groups.values()
        }
        for row in rows:
            if row["intent"] in selected:
                uid = digest(version, language, row["intent"], row["rank"])
                yield "r" + uid[:16], version, row


def export(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=False)
    with (output / "PRIVATE-key.csv").open("w", encoding="utf-8-sig", newline="") as key:
        writer = csv.writer(key)
        writer.writerow(["id", "language", "version", "intent", "rank", "relevant", "reason"])
        for language in LANGUAGES:
            data = io.StringIO(newline="")
            blind = csv.writer(data)
            blind.writerow(["id", "query", "title", "catalog_fact", "decision", "note"])
            for uid, version, row in sorted(sample(language)):
                blind.writerow([uid, row["query"], row["title"], row["catalog_fact"], "", ""])
                writer.writerow(
                    [
                        uid,
                        language,
                        version,
                        row["intent"],
                        row["rank"],
                        row["relevant"],
                        row["reason"],
                    ]
                )
            with ZipFile(output / f"{language}.zip", "w", ZIP_DEFLATED) as packet:
                packet.writestr("instructions.txt", GUIDE)
                packet.writestr(f"{language}.csv", data.getvalue().encode("utf-8-sig"))


if __name__ == "__main__":
    export(Path(sys.argv[1]))
