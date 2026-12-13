"""New York City DOT bidirectional quarter-hour counts. Paired temporal-resolution check."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
import hashlib
import random
import subprocess
import tempfile
from pathlib import Path

from field_replay import ROOT, pilot, live, Guard

SOURCE = ROOT / 'study/data/bqe.csv'
DIRECTIONS = ("NB", "SB")
START = (6, 15)


def counts():
    digest = hashlib.sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if digest != "cade9fa4577aa2dadb9611d6cabf7a96eb940fc36b33220c37a8fef9799e0583":
        raise ValueError("NYC DOT source changed")
    raw = {}
    with SOURCE.open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            k = int(r["d"]), int(r["hh"]), int(r["mm"]), r["direction"]
            if (r["requestid"] != "38963" or r['yr'] != "2025" or r["m"] != "5"
                    or r['segmentid'] != {"NB": "142655", "SB": "142657"}[k[-1]]
                    or k in raw or int(r["vol"]) < 0):
                raise ValueError(k)
            raw[k] = int(r["vol"])
    expected = {(d, h, m, dr) for d in range(3, 12) for h in range(24)
                for m in range(0, 60, 15) for dr in DIRECTIONS}
    if set(raw) != expected:
        raise ValueError("Missing measurement")
    zeros = [k for k, v in raw.items() if v == 0]
    if len(zeros) != 26 or {k[0] for k in zeros} != {4}:
        raise ValueError("Recheck zero counts")
    return raw


def jobs():
    raw = counts()
    for day in range(3, 12):
        if day == 4:
            continue
        for start in START:
            flows = [[raw[day, h, m, dr] for h in range(start, start+4)
                      for m in range(0, 60, 15)] for dr in DIRECTIONS]
            for minutes in (15, 60):
                yield day, start, minutes, flows, 390000 + day * 100 + start


def arrivals(job):
    _, _, minutes, flows, seed = job
    trips = []
    for i, dr in enumerate(pilot.DIRECTIONS):
        rng = random.Random(seed + i * 100000)
        for hour in range(4):
            q = flows[i][4*hour:4*hour+4]
            draws = [rng.random() for _ in range(sum(q))]
            if minutes == 60:
                times = sorted(int(u*7200) for u in draws)
            else:
                # Condition on the exact quarter totals. Avoid any changes to vehicle counts.
                # Use the same random draws as the hourly run, assigned before sorting.
                times = sorted(j*1800 + int(u*1800) for j in range(4)
                               for u in draws[sum(q[:j]):sum(q[:j+1])])
            for n, t in enumerate(times):
                trips.append((hour*7200+t, dr, f"{dr}_{hour}_{n}"))
    return sorted(trips)


def run(job):
    day, start, minutes, flows, seed = job
    trips = arrivals(job)
    xml = pilot.routes(trips).encode()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        road = Path(tmp) / "road.net.xml"
        road.write_bytes(NETWORK)
        routes = road.with_name("vehicles.rou.xml")
        routes.write_bytes(xml)
        for name, rule in (("fixed", lambda *_: 2), ("live", live), ("guard", Guard())):
            row = dict(date=f"2025-05-{day:02}", start=start, minutes=minutes,
                       n_in=sum(flows[0]), n_out=sum(flows[1]), seed=seed, policy=name,
                       demand_sha256=hashlib.sha256(xml).hexdigest())
            row.update(pilot.run(road, routes, trips, seed, name, end=14400, controller=rule))
            rows.append(row)
    return rows


def init(net):
    global NETWORK
    NETWORK = net


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--limit", type=int)
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        road = Path(tmp) / "road.net.xml"
        subprocess.run(["netconvert", "-n", str(pilot.HERE / "road.nod.xml"), "-e",
                        str(pilot.HERE / "road.edg.xml"), "--no-turnarounds", "-o", str(road)], check=True)
        net = road.read_bytes()
    with args.output.open("x", encoding="utf8", newline="") as f, ProcessPoolExecutor(
            max_workers=args.workers, initializer=init, initargs=(net,)) as pool:
        for i, values in enumerate(pool.map(run, list(jobs())[:args.limit])):
            if not i:
                writer = csv.DictWriter(f, fieldnames=values[0], lineterminator="\n")
                writer.writeheader()
            writer.writerows(values)
            f.flush()
            print(i+1, values[0]["date"], values[0]["start"], values[0]["minutes"],
                  [v["mean_s"] for v in values], flush=True)


if __name__ == "__main__":
    main()
