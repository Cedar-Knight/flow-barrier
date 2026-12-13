"""Validate the fixed pilot design and summarize paired runs. Standard library only."""
import csv
import random
import statistics
import sys
from pathlib import Path

SCENES = ("tidal", "balanced", "late")
POLICIES = ("fixed", "clock", "recent")
SEEDS = range(11, 31)


def checked_rows(path):
    with path.open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    data = {(r["scene"], int(r["seed"]), r["policy"]): r for r in rows}
    expected = {(s, k, p) for s in SCENES for k in SEEDS for p in POLICIES}
    if len(data) != len(rows) or set(data) != expected:
        raise ValueError("Need one observation per scene, seed and treatment")
    for s in SCENES:
        hashes = set()
        for k in SEEDS:
            group = [data[s, k, p] for p in POLICIES]
            inputs = {row["demand_sha256"] for row in group}
            if len(inputs) != 1 or hashes & inputs:
                raise ValueError(f"Bad demand pairing or repeated seed in {s} {k}")
            hashes.update(inputs)
            for row in group:
                if int(row["requested"]) != 1990 or int(row["arrived"]) != 1990:
                    raise ValueError("Trip accounting failed")
                if abs(float(row["total_s"]) / 1990 - float(row["mean_s"])) > 0.00051:
                    raise ValueError("Inconsistent total")
                events = row["trace"].split("|") if row["trace"] else []
                if len(events) != int(row["changes"]):
                    raise ValueError("Missing transition")
                layout, previous = 2, 0
                for event in events:
                    interval, after = event.split("=")
                    start, end = map(float, interval.split(">"))
                    if not (start >= previous and 5 <= end - start <= 120
                            and int(after) in (1, 2, 3) and abs(layout - int(after)) == 1):
                        raise ValueError("Invalid transition")
                    layout, previous = int(after), end
                if layout != 2 or (row["policy"] == "fixed" and events):
                    raise ValueError("Incorrect final layout")
    return data


def report(data):
    for scene in SCENES:
        print(scene)
        def values(policy, key):
            return [float(data[scene, seed, policy][key]) for seed in SEEDS]
        for policy in POLICIES:
            print(" ", policy, *(f"{field}={statistics.mean(values(policy, field)):.3f}"
                                  for field in ("mean_s", "entry_wait_s", "p95_s", "peak_pending",
                                                "in_s", "out_s", "changes")))
        for ref, alt in (("fixed", "clock"), ("fixed", "recent"), ("clock", "recent")):
            gain = [(1 - y / x) * 100 for x, y in zip(values(ref, "total_s"), values(alt, "total_s"))]
            rng = random.Random(20261213)
            boot = sorted(sum(rng.choices(gain, k=len(gain))) / len(gain) for _ in range(10000))
            print(f"  {alt} vs {ref}: mean gain {statistics.mean(gain):.2f}% "
                  f"95% bootstrap [{boot[249]:.2f}, {boot[9749]:.2f}] "
                  f"better/tie/worse {sum(g > 0 for g in gain)}/{gain.count(0)}/"
                  f"{sum(g < 0 for g in gain)}")


if __name__ == "__main__":
    report(checked_rows(Path(sys.argv[1]) if sys.argv[1:] else Path(__file__).with_name("runs.csv")))
