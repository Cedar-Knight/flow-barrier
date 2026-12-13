"""Build scheduled requests independently of the game and export a profile crosswalk."""
import argparse
import csv
import datetime as dt
from functools import lru_cache
import hashlib
from pathlib import Path
import random
import statistics as st

ROOT = Path(__file__).resolve().parents[2]
NATIVE = tuple(f"short{i}" for i in range(1,6))
REJECTED = ('native1','length1')
GRID = (6,8,10,12,14,16,22,27)
EXTRA = ("profile1","profile2","profile3","gap12","gap27") + NATIVE
HEAD = ("seed","scene","rule","am","pm","gap","trip","direction","request")


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


@lru_cache(maxsize=1)
def zone():
    path = ROOT / "study/data/nov-ten.csv"
    digest = hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    if digest != "69413883027d6b3631ec1949be7d2c6f3dc34d2a700828ee16087134a3fccc50":
        raise ValueError("Recheck the November ten-minute source")
    cells = {}
    for r in read(path):
        site = {'Hugh L. Carey Tunnel':28, 'Queens Midtown Tunnel':27}[r['detection_group']]
        date = dt.date.fromisoformat(r["toll_date"][:10])
        key = site, date.isoformat(), int(r["hour_of_day"]), int(r['minute_of_hour'])
        values = int(r['entries']), int(r['excluded'])
        if key in cells or min(values)<0 or sum(values)<=0 or int(r['records'])<=0:
            raise ValueError("Invalid interval")
        cells[key] = sum(values)
    expected = {(s,f'2025-11-{d:02}',h,m) for s in (27,28) for d in range(1,31)
                for h in (8,17) for m in range(0,60,10)}
    if set(cells)!=expected:
        raise ValueError("Missing zone interval")
    return cells


def allocation(site,date,hour,n):
    series = [zone()[int(site),date,hour,t] for t in range(0,60,10)]
    total = sum(series)
    pieces = [divmod(x*n,total) for x in series]
    result = [a for a,b in pieces]
    missing = n-sum(result)
    for i in sorted(range(6),key=lambda k:-pieces[k][1])[:missing]:
        result[i] += 1
    if sum(result)!=n:
        raise ValueError('Allocation mismatch')
    return total, result


def hours(month):
    counts, record, totals = {}, {}, {}
    for prefix in (["mta"] if month == 10 else ["mta","nov"]):
        for r in read(ROOT / f"study/data/{prefix}-hourly.csv"):
            d = dt.date.fromisoformat(r["date"][:10])
            h = int(r['hour'])
            if d.month not in (9,month) or h not in (8,17):
                continue
            site = int(r["facility_id"])
            direction = 0 if r["direction"].endswith("Manhattan") else 1
            key = (site,d,h,direction)
            if key in counts or int(r["vehicles"]) < 1 or int(r["records"]) < 1:
                raise ValueError("Duplicate or invalid MTA bin")
            counts[key] = int(r["vehicles"])
            if d.month == month:
                k = site, r['direction']
                record[k] = record.get(k,0) + int(r["records"])
                totals[k] = totals.get(k,0) + counts[key]
    reference = list(read(ROOT / f"study/data/{prefix}-check.csv"))
    if (len(reference) != 4 or len(totals) != 4 or
            any((int(r["total"]), int(r["records"])) != (totals[int(r["facility_id"]), r["direction"]],
                                                          record[int(r["facility_id"]), r["direction"]])
                for r in reference)):
        raise ValueError("Independent aggregation mismatch")
    for (site, d, h, direction), inbound in sorted(counts.items()):
        if d.month != month or direction:
            continue
        train = [k for k in counts if k[0]==site and k[1].month==9 and k[2]==h and k[3]==0
                 and (k[1].weekday()>=5) == (d.weekday()>=5)]
        a, b = (st.mean(counts[site,k[1],h,i] for k in train) for i in (0,1))
        clock = 3 if a>=2700 and b<=1350 else 1 if b>=2700 and a<=1350 else 2
        yield site, d.isoformat(), h, inbound, counts[site,d,h,1], clock


def profiles():
    pairs = {(site,date,h): (a,b,c) for site,date,h,a,b,c in hours(11)}
    if len(pairs) != 120:
        raise ValueError("Missing site-hour")
    for site in (27,28):
        for day in range(1,31):
            date = f"2025-11-{day:02}"
            r = dict(batch="profile"+str((day-1)%3+1),seed=2000+30*(site-27)+day,site=site,date=date)
            for time,h in (("am",8),("pm",17)):
                a,b,c = pairs[site,date,h]
                r[time+"_clock"] = c
                for name, n in (("in",a),("out",b)):
                    r[time+"_"+name] = n
                    r[time+"_"+name+"_game"] = (n+25)//50
            yield r


def calibrated_gap(path=None):
    data = list(read(path or ROOT / 'study/data/calibration/space0/spacing.csv'))
    result = {}
    for distance in GRID:
        rows = [r for r in data if r['scene'].endswith('_'+str(distance))]
        if len(rows)!=8 or any(int(r['length_cm'])!=435 for r in rows):
            raise ValueError('Calibration case count or car size')
        result[str(distance)] = dict(min_cm=min(int(r['min_cm']) for r in rows),
                                     short=sum(int(r['overlap_frames']) for r in rows),
                                     pairs=sum(int(r['pair_frames']) for r in rows))
    eligible = [g for g in GRID if not result[str(g)]['short'] and result[str(g)]['min_cm']>=535]
    if not eligible or len(data)!=64:
        raise ValueError('No qualified spacing or incomplete calibration')
    return min(eligible),result


def extra_cases(name):
    if name=='space0':
        examples = []
        for (seed,scene,p),(am,pm,_),trips in extra_cases('length1'):
            if (seed==1000 and scene.startswith('on_time')) or (seed==2001 and scene=='profile'):
                examples.append(((seed,scene,p),(am,pm),trips))
        if len(examples)!=8:
            raise ValueError('Calibration inputs missing')
        for distance in GRID:
            for (seed,scene,p),(am,pm),trips in examples:
                yield (seed,scene+'_'+str(distance),p), (am,pm,distance), trips
        return
    if name in NATIVE or name in REJECTED:
        batch = int(name[-1])
        gap = (0 if name=='native1' else -1) if name in REJECTED else calibrated_gap()[0]
        for (seed,scene,p),_,base in extra_cases('gap12'):
            if p != 'fixed' or (seed-1000)//4+1 != batch:
                continue
            rng = random.Random(900000+seed)
            schedule = base.copy()
            for n in (72,108,144):
                if n>72:
                    for d,t in enumerate((1280,5888)):
                        for j in range(36):
                            schedule.append((len(schedule),d,t+1024*(scene=='late')+rng.randrange(3072)))
                for k in range(2):
                    rule = ("fixed","aware")[(k+seed+(scene=='late')+(n//36))%2]
                    label = scene if n==72 else f'{scene}{n}'
                    yield (seed,label,rule), (3,1,gap), schedule.copy()
        for j in range(1,4):
            for (seed,scene,p),(am,pm,_),trips in extra_cases(f'profile{j}'):
                if (seed-2001)%5+1 == batch and p!='clock':
                    yield (seed,scene,p), (am,pm,gap), trips
    elif name.startswith("profile"):
        for r in profiles():
            if name != r["batch"]:
                continue
            seed = r["seed"]
            rng = random.Random(seed)
            trips = []
            for period,t in (("am",1280),("pm",5888)):
                for direction,d in enumerate(("in","out")):
                    for _ in range(r[period+"_"+d+"_game"]):
                        trips.append((len(trips), direction, t+rng.randrange(3072)))
            for k in range(3):
                rule = ("fixed","clock","aware")[(seed+k)%3]
                yield (seed, "profile", rule), (r["am_clock"],r["pm_clock"],22), trips
    else:
        for i in range(1,6):
            data = {}
            for r in read(ROOT / f"study/data/game/main{i}/trips.csv"):
                if r['scene'] in ('on_time','late') and r['rule']=='fixed':
                    k = int(r['seed']),r['scene']
                    data.setdefault(k, []).append(tuple(int(r[n]) for n in ('trip','direction','request')))
            for (seed, scene), items in sorted(data.items()):
                if len(items) != 208:
                    raise ValueError("Incomplete high-pressure case")
                for j in range(2):
                    rule = ("fixed","aware")[(seed+j+(scene=='late'))%2]
                    yield (seed,scene,rule), (3,1,int(name[3:])), sorted(items)


def write_plans(output, names):
    output.mkdir(parents=True, exist_ok=True)
    if any(v.startswith("profile") for v in names):
        r = list(profiles())
        with (output / 'profile-map.csv').open("w", newline="", encoding="ascii") as f:
            out = csv.DictWriter(f, fieldnames=r[0], lineterminator="\n")
            out.writeheader()
            out.writerows(r)
    for name in names:
        items = list(extra_cases(name))
        with (output / (name + '.csv')).open("x", newline="", encoding="ascii") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(HEAD)
            for key, config, trips in items:
                out.writerows(key+config+v for v in trips)
        print(name,len(items),sum(len(t) for _,_,t in items))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("names", nargs="+", choices=EXTRA+REJECTED+('space0',))
    args = p.parse_args()
    write_plans(args.folder, args.names)
