"""Reconstruct every game decision, lane assignment and clearance from the exported events."""
import argparse
from collections import defaultdict
import csv
import itertools
from pathlib import Path
import re
import shutil
import plans

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "study/data/game"
CONDITIONS = ("on_time", "late", "balanced", "limited")
RULES = ("fixed", "clock", "live", "aware")
DEV_RULES = RULES + ("fixed3", "fixed1")
HORIZON = 11264
ENTRY = (0, 1, 2, 3, 2, 1)
BATCHES = ["develop01"] + [f"main{i}" for i in range(1, 6)] + list(plans.EXTRA)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def groups(file):
    data = defaultdict(list)
    with file.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            key = int(row.pop('seed')), row.pop('scene'), row.pop('rule')
            data[key].append({k: int(v) for k, v in row.items()})
    return data


def proposed(rule, time, n, q, meter, layout, am, pm):
    base = {'fixed3': 3, 'fixed1': 1}.get(rule, 2)
    if rule.startswith("fixed") or time >= HORIZON:
        return base
    if rule == "clock":
        return am if 1280 <= time < 4352 else pm if 5888 <= time < 8960 else 2
    if meter >= 64 or time < 512:
        return 2
    if rule == 'live':
        return 3 if n[0] >= 9 and n[1] <= 4 else 1 if n[1] >= 9 and n[0] <= 4 else 2
    if layout != 2:
        d = 0 if layout == 3 else 1
        return layout if n[1-d] <= 4 and (n[d] >= 6 or q[d] > 0) else 2
    for d in (0, 1):
        if n[d] >= 8 and n[1-d] <= 3 and n[d] >= 3*n[1-d] and q[1-d] == 0:
            return 3 if d == 0 else 1
    return 2


def verify_case(key, trips, swaps, decisions, end, external=None):
    seed, scene, policy = key
    if scene.rsplit('_',1)[-1].isdigit():
        scene=scene.rsplit('_',1)[0]
    initial = {'fixed3': 3, 'fixed1': 1}.get(policy, 2)
    meter = 64 if scene == 'limited' else 0
    lag = 1024 if scene.startswith("late") else 0
    am, pm = 3, 1
    if external:
        (am, pm, _), expected = external
        require(sorted((r["trip"],r["direction"],r["request"]) for r in trips) == expected,
                f"Unmatched request {key}")
    else:
        require(sorted(r['trip'] for r in trips) == list(range(208)), f"Missing/duplicate trip {key}")
    require([d['time'] for d in decisions] == list(range(0, end+1, 256)), f"Missing decision {key}")
    strips, segments = {}, {}
    queues = [[], []]
    for tr in trips:
        w, t, d, ch = (tr[v] for v in ('trip', 'request', 'direction', 'channel'))
        if scene == 'profile':
            require(1280 <= t < 4352 or 5888 <= t < 8960, f"Unscheduled trip {key}")
        elif w < 88:
            require(d == w % 2 and t//256 == w//2, f"Base release {key}")
        elif w < 208:
            peak = (w-88)//60
            first = (1280, 5888)[peak]+lag
            require(d == (w%2 if scene == 'balanced' else peak) and first <= t < first+3072,
                    f"Peak release {key}")
        else:
            peak = ((w-208)%72)//36
            first = (1280,5888)[peak]+lag
            require(scene.endswith(('108','144')) and d==peak and first <= t < first+3072,
                    f"Extra demand {key}")
        require(0 <= t <= tr['admit'] < tr['spawn'] < tr['finish'] < tr['retire'] <= end
                and 16500 <= tr['end_cm'] <= 18800, f"Bad trajectory {key}")
        require(0 <= ch < 6 and ch//3 == d, f"Wrong way {key}")
        require(strips.setdefault(ENTRY[ch], tr['segment']) == tr['segment'], f"Changed strip {key}")
        require(segments.setdefault(tr['segment'], ENTRY[ch]) == ENTRY[ch], f"Split mapping {key}")
        queues[d].append((t, w, tr['admit']))
    require(len(strips) == 4, f"Width {key}")
    if external and external[0][2] <= 0:
        # At most one request may await a spawn on each track.
        for ch in range(6):
            events = sorted((tr['admit'],tr['spawn']) for tr in trips if tr['channel']==ch)
            require(all(prev[1]<=next_[0] for prev,next_ in zip(events,events[1:])),
                    f"Multiple unspawned cars {key}")
    for queue in queues:
        a = [item[2] for item in sorted(queue)]
        require(all(y-x >= meter for x, y in zip(a, a[1:])), f"Admission order {key}")
    layout = initial
    prior = -1
    identity = {}
    for change in sorted(swaps, key=lambda x: x['closed']):
        c, e, o = (change[n] for n in ('closed', 'empty', 'opened'))
        new, old_ch, new_ch = (change[n] for n in ('new_in', 'from_channel', 'to_channel'))
        require(prior < c <= e and o == e+64 and o <= end, f"Clearance {key}")
        require(layout == change['old_in'] and abs(new-layout) == 1 and 1 <= new <= 3,
                f"Lane count {key}")
        require((6-layout if new > layout else layout-1) == old_ch and new_ch == 6-old_ch
                and change['reverse'] == int(new != 2), f"Direction {key}")
        strip = ENTRY[old_ch]
        ids = tuple(change['segment'+str(i)] for i in (1,2,3))
        require(len(set(ids)) == 3 and min(ids) > 0 and ids[1] == strips[strip] and
                identity.setdefault(strip, ids) == ids, f"Track identity {key}")
        recent = [r['retire'] for r in trips if r['channel'] == old_ch and r['admit'] < c]
        require(e == max([c] + recent), f"Uncleared road {key}")
        require(not any(ENTRY[r['channel']] == strip and c <= r['admit'] < o for r in trips),
                f"New entry during closure {key}")
        layout, prior = new, o
    require(layout == initial, f"Not restored {key}")
    for r in trips:
        layout = initial
        for event in swaps:
            if event['opened'] <= r['admit']:
                layout = event['new_in']
        d = r['direction']
        require(r['channel'] % 3 < (layout if d == 0 else 4-layout), f"Wrong lane {key}")
    previous = target = layout = initial
    for rec in decisions:
        t = rec["time"]
        for v in swaps:
            if v["opened"] < t:
                layout = v['new_in']
        n = [sum(t-512 <= a < t for a, _, _ in line) for line in queues]
        q = [sum(a < t <= b for a, _, b in line) for line in queues]
        proposal = proposed(policy, t, n, q, meter, target, am, pm)
        if policy != 'live' or proposal == previous or t >= HORIZON:
            target = proposal
        previous = proposal
        require([rec[k] for k in ("n_in","n_out","q_in","q_out","meter","current","proposal","target")]
                == n+q+[meter,layout,proposal,target], f"Decision mismatch {key} {t}")
    # Check the first possible update tick after each approval or prior clearance.
    live_layout = initial
    pending_through = -1
    expected = []
    by_time = {r['time']: r['target'] for r in decisions}
    events = {r['closed']: r for r in swaps}
    checkpoints = sorted(set(by_time) | {r['opened']+1 for r in swaps if r['opened'] < end} | set(events))
    for t in checkpoints:
        if t <= pending_through:
            continue
        target = by_time[t//256*256]
        if live_layout != target:
            require(t in events, f"Missing switch {key} {t}")
            event = events[t]
            expected.append(t)
            live_layout += 1 if live_layout < target else -1
            require(live_layout == event['new_in'], f"Wrong target {key}")
            pending_through = event['opened']
    require(expected == [r['closed'] for r in swaps], f"Unexpected switch {key}")
    return set(segments)


def verify_spacing(spacing, cases, rejected=False, calibration=False):
    require(set(spacing)==set(cases), "Missing spacing observation")
    for key, group in spacing.items():
        require(len(group)==1, f"Duplicate spacing observation {key}")
        row = group[0]
        require(row['length_cm']==435 and 0<row['min_cm']<16500 and row['pair_frames']>0,
                f"Invalid geometry {key}")
        if calibration:
            require(0<=row['overlap_frames']<=row['pair_frames'] and
                    (row['min_cm']<=435 if row['overlap_frames'] else row['min_cm']>=435),
                    f"Bad calibration spacing {key}")
        elif rejected:
            require(row['min_cm']<row['length_cm'] and 0<row['overlap_frames']<=row['pair_frames'],
                    f"Missing exclusion reason {key}")
        else:
            require(row['min_cm']>=row['length_cm'] and row['overlap_frames']==0,
                    f"Check physical spacing {key}")
        # Adjacent pairs in a single channel equal active vehicles minus one
        # whenever that channel is occupied. Use half-open spawn / retirement times.
        pairs = 0
        for ch in range(6):
            prev = 0
            for start,stop in sorted((tr["spawn"],tr["retire"]) for tr in cases[key] if tr["channel"]==ch):
                pairs += max(0, min(stop,prev)-start)
                prev = max(prev,stop)
        require(pairs==row["pair_frames"], f"Spacing duration {key}")


def audit(folder):
    log = (folder / "run.txt").read_text(encoding="utf-8-sig")
    dev = folder.name == 'develop01'
    external = {}
    if folder.name in plans.EXTRA+plans.REJECTED+('space0',):
        external = {k: (conf, rows) for k, conf, rows in plans.extra_cases(folder.name)}
        expected = set(external)
        size = sum(len(r) for _,r in external.values())
        seeds = []
    else:
        seeds = range(50,53) if dev else range(1000+4*(int(folder.name[-1])-1), 1000+4*int(folder.name[-1]))
        rules = DEV_RULES if dev else RULES
        expected = set(itertools.product(seeds, CONDITIONS, rules))
        size = 208*len(expected)
    tag = re.findall(r'COMPLETE trial frame (\d+) checked trips (\d+)', log)
    require("FAILED" not in log and len(tag) == 1 and int(tag[0][1]) == size
            and "1.21.2-f5-steam-win" in log and 'Sedan controller PassengerCarAI' in log
            and 'All route lengths verified' in log and 'physical tracks' in log
            and 'NewGameFromScenario' in log, "Incomplete game launch")
    trips, events, decisions = [groups(folder / f"{name}.csv") for name in ("trips","switches","decisions")]
    require(set(trips) == expected == set(decisions) and set(events) <= expected, "Unexpected case coverage")
    registry = set()
    requests = {}
    for key in sorted(expected):
        links = verify_case(key, trips[key], events[key], decisions[key], int(tag[0][0]), external.get(key))
        require(registry.isdisjoint(links), "Track shared between experiments")
        registry.update(links)
        plan = sorted((r['trip'],r['direction'],r['request']) for r in trips[key])
        require(requests.setdefault(key[:2], plan) == plan, f"Unpaired releases {key}")
    for seed in seeds:
        require(requests[seed,'limited'] == requests[seed,'on_time'], "Meter input changed")
    if folder.name in plans.NATIVE+plans.REJECTED+('space0',):
        verify_spacing(groups(folder/'spacing.csv'),trips,rejected=folder.name in plans.REJECTED,
                       calibration=folder.name=='space0')
    return trips, events, decisions


def location(batch):
    if batch=='space0':
        return ARCHIVE.parent/'calibration'/batch
    if batch in plans.REJECTED:
        return ARCHIVE.parent/'rejected'/batch
    return ARCHIVE/batch


def freeze(batch):
    require(batch in BATCHES+['space0',*plans.REJECTED], "Unexpected run name")
    folder = ROOT / 'build/study' / batch
    player = (folder/'player.log').read_text(errors='replace')
    require('Simulation terminated' in player and
            'Path find error' not in player.split('Waiting for simulation to quit')[0],
            "Check engine messages before freeze")
    audit(folder)
    target = location(batch)
    target.mkdir(parents=True, exist_ok=False)
    artifacts = ['trips.csv','switches.csv','decisions.csv','run.txt']
    if batch in plans.NATIVE+plans.REJECTED+('space0',):
        artifacts.append('spacing.csv')
    for name in artifacts:
        shutil.copyfile(folder / name, target / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    choices=BATCHES+['space0',*plans.REJECTED]
    parser.add_argument("--freeze", nargs="+", choices=choices)
    args = parser.parse_args()
    for name in args.freeze or choices:
        if args.freeze:
            freeze(name)
        t, a, d = audit(location(name))
        print(name, "verified", *(sum(map(len, items.values())) for items in (t, a, d)))
