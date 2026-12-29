"""Compare quality throughput and JSON digests with SPECEQ_DISABLE_NATIVE=1 and 0."""

import csv
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter

from speceq import enrich, profile, validate
from speceq._native import _backend
from speceq.cache import clear_parse_cache


def anomaly_probe():
    """Compare contaminated min/max and quartile bounds on held-out synthetic measurements."""
    rng = Random(42)
    for category, typical, spread in (("phone", 180, 0.16), ("laptop", 1800, 0.35)):

        def draw(typical=typical, spread=spread):
            return round(typical * rng.lognormvariate(0, spread))

        values = [draw() for _ in range(1000)]
        values += [round(draw() * factor) for factor in (0.01, 100) for _ in range(15)]
        ref = profile({"category": category, "attributes": {"mass": f"{n} g"}} for n in values)
        stats = ref[category]["fields"]["mass"]
        old = {category: {"fields": {"mass": {"ranges": stats["ranges"]}}}}
        good = [draw() for _ in range(1000)]
        bad = [round(draw() * factor) for factor in (0.1, 10) for _ in range(100)]
        for label, baseline in (("min/max", old), ("quartiles", ref)):
            counts = []
            for group in (good, bad):
                counts.append(
                    sum(
                        "mass"
                        in validate(
                            {"category": category, "attributes": {"mass": f"{n} g"}},
                            reference=baseline,
                        )["outliers"]
                        for n in group
                    )
                )
            print(category, label, "false positives / 1000", counts[0], "detected / 200", counts[1])


def main():
    anomaly_probe()
    path = Path(__file__).parent / "ml/multilingual/pairs.csv"
    with path.open(encoding="utf-8") as file:
        titles = list(dict.fromkeys(r["title"] for r in csv.DictReader(file)))[:5000]
    cards = [{"title": t} for t in titles]
    print("Rust" if _backend else "Python", len(cards), "unique titles")
    for func in (validate, enrich, profile):
        func(cards[:32] if func is profile else cards[0])
        times = []
        for _ in range(3):
            clear_parse_cache()
            start = perf_counter()
            result = profile(iter(cards)) if func is profile else list(map(func, cards))
            times.append(perf_counter() - start)
        digest = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()[:16]
        print(func.__name__, round(len(cards) / median(times)), "cards/s", digest, flush=True)


if __name__ == "__main__":
    main()
