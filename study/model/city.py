"""Reduce the opt-in game census to anonymous, auditable counts at the selected junction."""
from collections import Counter
import csv
import hashlib
from pathlib import Path
import shutil
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "study/data/city"
ARMS = (103, 10430, 15853, 26249, 26386)
NODE = 12489
FRAMES = range(0, 4097, 8)
PERIOD = range(1032, 4097, 8)


def read(path):
    with path.open(newline='', encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def write(path, fields, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def freeze(folder):
    if DATA.exists():
        raise FileExistsError("Keep the archived census intact. Use a fresh copy of the study.")
    raw = folder / 'cars.csv'
    stats = list(read(folder / "census.csv"))
    by_frame = Counter()
    slow = Counter()
    selected = []
    for r in read(raw):
        t, link = int(r["frame"]), int(r["segment"])
        by_frame[t] += 1
        slow[t] += int(int(r["speed100"]) < 10)
        if link in ARMS:
            selected.append((t, r['id'], link, r['lane'], r['speed100']))
    if set(by_frame) != set(FRAMES) or len(stats) != len(FRAMES):
        raise ValueError("Frames missing")
    for r in stats:
        t = int(r['frame'])
        if by_frame[t] != int(r['tracked_cars']) or slow[t] != int(r['standing_cars']):
            raise ValueError(f"Count mismatch at frame {t}")
    DATA.mkdir(parents=True)
    for name in ['census.csv', 'run.txt']:
        shutil.copyfile(folder / name, DATA / name)
    lanes = [r for r in read(folder / "lanes.csv") if int(r["segment"]) in ARMS]
    write(DATA / "lanes.csv", lanes[0], (r.values() for r in lanes))
    write(DATA / "selected.csv", ("frame", "vehicle", "segment", "lane", "speed100"), selected)
    write(DATA / "source.csv", ("file", "records", "sha256"),
          [("cars.csv", sum(by_frame.values()), hashlib.sha256(raw.read_bytes()).hexdigest())])


def summarize():
    counts = list(read(DATA / "census.csv"))
    if [int(r['frame']) for r in counts] != list(FRAMES):
        raise ValueError("Census must cover 4,096 frames at stride 8")
    observed = counts[-len(PERIOD):]
    if (sum(int(r["tracked_cars"]) for r in counts) != int(next(read(DATA / 'source.csv'))['records'])
            or not all(int(r["active_cars"]) >= int(r["tracked_cars"]) >= int(r["standing_cars"])
                       for r in counts)):
        raise ValueError("Census count mismatch")
    lanes = {}
    for r in read(DATA / "lanes.csv"):
        seg = int(r['segment'])
        a, b = int(r['from_node']), int(r['to_node'])
        if (a == NODE) == (b == NODE) or seg not in ARMS or r["prefab"] != "Medium Road":
            raise ValueError("Unexpected road")
        lanes[seg, int(r['lane'])] = "toward" if b == NODE else "away"
    if Counter((seg, d) for (seg, _), d in lanes.items()) != Counter(
            {(s, d): 2 for s in ARMS for d in ("toward", "away")}):
        raise ValueError("Expected two car lanes per direction")
    cars, near, seen = Counter(), Counter(), set()
    for r in read(DATA / "selected.csv"):
        frame, vehicle, seg, lane, speed = (int(v) for v in r.values())
        if (frame, vehicle) in seen or frame not in FRAMES or speed < 0:
            raise ValueError("Bad observation")
        seen.add((frame, vehicle))
        if frame not in PERIOD:
            continue
        key = seg, lanes[seg, lane], frame
        cars[key] += 1
        near[key] += int(speed < 10)
    def mean(column):
        return statistics.mean(int(r[column]) for r in observed)
    results = []
    for s in ARMS:
        for d in ("toward", "away"):
            keys = [(s, d, t) for t in PERIOD]
            results.append(dict(segment=s, direction=d, samples=len(keys),
                                mean_cars=statistics.mean(cars[k] for k in keys),
                                mean_near_still=statistics.mean(near[k] for k in keys),
                                frames_with_still=sum(near[k] > 0 for k in keys)))
    multi=Counter(sum(near[s,'toward',t]>0 for s in ARMS) for t in PERIOD)
    if sum(multi.values())!=len(observed):
        raise ValueError("Incomplete approach coverage")
    return dict(samples=len(observed), population=mean('population'), active=mean('active_cars'),
                tracked=mean('tracked_cars'), tracked_pct=100*mean('tracked_cars')/mean('active_cars'),
                slow=mean('standing_cars'), legs=results,
                approaches_with_near_still={str(i):multi[i] for i in range(len(ARMS)+1)},
                three_or_more=sum(n for i,n in multi.items() if i>=3))


if __name__ == '__main__':
    if len(sys.argv) == 2:
        freeze(Path(sys.argv[1]))
    print(summarize())
