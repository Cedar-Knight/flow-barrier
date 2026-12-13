"""Paired SUMO replays of observed NYC hourly crossing totals. No time or volume scaling."""
import argparse
import calendar
import csv
import datetime as dt
import hashlib
import random
import statistics as st
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import plans

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'docs/evidence/sumo-pilot'))
import pilot

SOURCE = ROOT / "study/data/mta-hourly.csv"
SITES = {"27": ("Westbound to Manhattan", "Eastbound to Queens"),
         "28": ("Northbound to Manhattan", "Southbound to Brooklyn")}
HOURS = (8, 17)
POLICIES = ("fixed", "clock", "live")


def counts():
    # Use the publisher's date and hour, not the UTC-looking timestamp in API responses.
    if hashlib.sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != (
            "7879a564dc5da4fbf668cc20afe44063590544937c3a454a140999f1e6ea0749"):
        raise ValueError("Original source changed")
    values = {}
    with SOURCE.open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            d = dt.date.fromisoformat(r["date"][:10])
            key = (r['facility_id'], d, int(r['hour']), r['direction'])
            if key in values or int(r['vehicles']) < 0 or int(r['records']) <= 0:
                raise ValueError(key)
            values[key] = int(r["vehicles"])
    expected = {(s, dt.date(2025, 9, 1) + dt.timedelta(days=i), h, direction)
                for s in SITES for direction in SITES[s] for i in range(61) for h in range(24)}
    missing = {("28", dt.date(2025, 9, 28), h, v) for h in range(8, 13) for v in SITES['28']}
    if expected - set(values) != missing or set(values) - expected:
        raise ValueError("Unexpected MTA coverage")
    return values


def eligible(a, b):
    if a >= 2700 and b <= 1350:
        return 3
    if b >= 2700 and a <= 1350:
        return 1
    return 2


def jobs(month=10):
    raw = counts()
    if month == 11:
        path = SOURCE.with_name('nov-hourly.csv')
        if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != (
                "f4c09e943b20873260bb7016cdc605f5634d7c475b51129f5adee8df3074b9f8"):
            raise ValueError("November source changed")
        with path.open(encoding="utf8") as f:
            for r in csv.DictReader(f):
                key = r['facility_id'], dt.date.fromisoformat(r["date"][:10]), int(r['hour']), r['direction']
                if key in raw or int(r["vehicles"]) < 0 or int(r['records']) < 1:
                    raise ValueError(key)
                raw[key] = int(r['vehicles'])
    for site, (inbound, outbound) in SITES.items():
        for hour in HOURS:
            for day in range(1, 1 + calendar.monthrange(2025, month)[1]):
                date = dt.date(2025, month, day)
                train = [dt.date(2025, 9, d) for d in range(1, 31)]
                train = [d for d in train if (d.weekday() < 5) == (date.weekday() < 5)
                         and (site, d, hour, inbound) in raw and (site, d, hour, outbound) in raw]
                prior = [st.mean(raw[site, d, hour, dr] for d in train) for dr in SITES[site]]
                yield (site, date.isoformat(), hour, raw[site, date, hour, inbound],
                       raw[site, date, hour, outbound], eligible(*prior),
                       100000 * int(site) + 100 * day + hour + (month-10) * 10000)


def live(t, past, layout):
    # Sliding five-minute gate. Two successive matching windows to enter.
    if len(past) < 6:
        return 2
    def recent(start):
        return [12 * sum(v) for v in zip(*past[start:start+5])]
    a, b = recent(len(past)-5)
    if layout == 3:
        return 3 if a >= 2300 and b <= 1500 else 2
    if layout == 1:
        return 1 if b >= 2300 and a <= 1500 else 2
    previous = eligible(*recent(len(past)-6))
    return previous if previous == eligible(a, b) else 2


class Guard:
    """One attempted loan. All inputs are observed before the decision tick."""
    def __init__(self):
        self.target, self.used = 2, False
        self.queue = (0, 0)

    def observe_queue(self, counts):
        self.queue = counts

    def __call__(self, t, past, layout):
        if len(past) < 6:
            return 2
        rates = [12 * sum(v) for v in zip(*past[-5:])]
        prior = [12 * sum(v) for v in zip(*past[-6:-1])]
        if self.target != 2:
            d = 0 if self.target == 3 else 1
            if rates[1-d] > 1200 or rates[d] < 2600 or self.queue[1-d] >= 3:
                self.target = 2
        elif not self.used:
            for d in (0, 1):
                if (min(rates[d], prior[d]) >= 3150 and max(rates[1-d], prior[1-d]) <= 1080
                        and self.queue[d] >= 6):
                    self.target = 3 if d == 0 else 1
                    self.used = True
        return self.target


def arrivals(job, shape):
    site,date,hour,n_in,n_out,_,seed = job
    rng = random.Random(seed)
    subtick = random.Random(seed + 5000000)
    if shape=='inbound10':
        _, bins = plans.allocation(site,date,hour,n_in)
        # Six uniform ten-minute intervals with measured inbound weights.
        # Use exactly one base draw per car. The outbound draws are unchanged.
        trips = []
        for j,count in enumerate(bins):
            for i in range(count):
                trips.append((1200*j+rng.randrange(7200)//6,'in',f'in{len(trips)}'))
        trips.extend((rng.randrange(7200),'out',f'out{i}') for i in range(n_out))
        return sorted(trips)
    def draw():
        k = rng.randrange(7200)
        if shape == 'uniform':
            return k
        # Invert a piecewise linear CDF. Identical random ranks in both shapes.
        k = k + subtick.random()
        if k < 1350:
            return int(k * 4 / 3)
        if k < 5850:
            return 1800 + int((k - 1350) * 4 / 5)
        return 5400 + int((k - 5850) * 4 / 3)
    return sorted((draw(), d, d + str(i)) for d, n in zip(pilot.DIRECTIONS, (n_in, n_out))
                  for i in range(n))


def run(args):
    job, shape = args
    site, date, hour, n_in, n_out, clock, seed = job
    trips = arrivals(job, shape)
    xml = pilot.routes(trips).encode()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        network = Path(tmp) / "road.net.xml"
        network.write_bytes(NETWORK)
        route_file = Path(tmp) / "traffic.rou.xml"
        route_file.write_bytes(xml)
        policies = dict(fixed=lambda *_: 2, clock=lambda *_: clock, live=live)
        if date[5:7] == "11":
            policies["guard"] = Guard()
        for policy, controller in policies.items():
            row = dict(site=site, date=date, hour=hour, n_in=n_in, n_out=n_out, seed=seed,
                       clock_in=clock, policy=policy, demand_sha256=hashlib.sha256(xml).hexdigest())
            row.update(pilot.run(network, route_file, trips, seed, policy, end=3600, controller=controller))
            if date[5:7] == "11":
                row["shape"] = shape
            if shape=='inbound10':
                total,bins = plans.allocation(site,date,hour,n_in)
                row['zone_n'] = total
                row['in_bins'] = '|'.join(map(str,bins))
            rows.append(row)
    return rows


def init(net):
    global NETWORK
    NETWORK = net


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("output", type=Path)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--month", type=int, choices=[10, 11], default=10)
    ap.add_argument("--inbound-ten",action="store_true")
    args = ap.parse_args()
    if args.inbound_ten and args.month!=11:
        ap.error("Ten-minute input is available for November only")
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "road.net.xml"
        subprocess.run(["netconvert", "-n", str(pilot.HERE / "road.nod.xml"), "-e",
                        str(pilot.HERE / "road.edg.xml"), "--no-turnarounds", "-o", str(file)], check=True)
        net = file.read_bytes()
    shapes = ("uniform", "pulse") if args.month == 11 else ("uniform",)
    if args.inbound_ten:
        shapes = ("inbound10",)
    tasks = [(job, shape) for job in list(jobs(args.month))[:args.limit] for shape in shapes]
    with args.output.open("x", newline="", encoding="utf8") as f, ProcessPoolExecutor(
            max_workers=args.workers, initializer=init, initargs=(net,)) as ex:
        for i, rows in enumerate(ex.map(run, tasks)):
            if not i:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
            if i % 5 == 0 or i+1 == len(tasks):
                print(f"{i+1} of {len(tasks)} paired hours complete", flush=True)


if __name__ == "__main__":
    main()
