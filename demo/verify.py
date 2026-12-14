"""Independent checks for TidalShow run directories. Python 3.10+, no dependencies."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

KINDS = ('trips', 'changes', 'decisions', 'samples', 'result')
POLICIES = ('fixed', 'tidal')
TRANSIT, HOLD, END = 576, 128, 5376
MORNING, EVENING, BALANCED = 'Morning', 'Evening', 'Balanced'


def check(value, reason):
    if not value:
        raise ValueError(reason)


def convert(key, value):
    if key in ('profile', 'policy', 'state', 'model'):
        return value
    if key in ('progress', 'min_gap'):
        return float(value)
    return int(value)


def load(folder):
    tables = {}
    for name in KINDS:
        with (folder / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
            tables[name] = [{k: convert(k, v) for k, v in row.items()} for row in csv.DictReader(f)]
    return tables


def physical(ch):
    return min(ch, 6 - ch)


def allocation(changes, t):
    return next((c['new'] for c in reversed(changes) if c['opened'] <= t), 2)


def active_stage(changes, t):
    return next((c for c in changes if c['closed'] <= t < c['opened']), None)


def schedule(profile, rows, count):
    flow = {MORNING: (120, 10), EVENING: (10, 120), BALANCED: (39, 39)}[profile]
    check(len(rows) == count == 16 + sum(flow) + 54, 'request count')
    for d in (0, 1):
        times = sorted(r['request'] for r in rows if r['direction'] == d)
        slots = [(start + i * (end - start) // n, start + (i + 1) * (end - start) // n)
                 for start, end, n in [(0, 512, 8), (512, 3072, flow[d]), (3072, END, 27)]
                 for i in range(n)]
        check(len(slots) == len(times), 'demand split')
        for t, (left, right) in zip(times, slots):
            check(left <= t < left + max(1, (right - left) * 2 // 3), 'request outside assigned slot')


def validate_changes(changes, profile, trips):
    if profile == BALANCED:
        check(not changes, 'balanced demand triggered a reversal')
        return (0, 0, 0)
    outbound = profile == EVENING
    borrowed = 5 if outbound else 2
    original = 6 - borrowed
    expected = 1 if outbound else 3
    check(len(changes) == 2, 'reversal and restoration both required')
    start, back = changes
    check(start['opened'] < back['closed'], 'overlapping switches')
    ids = lambda c: (c['seg1'], c['seg2'], c['seg3'])
    check(ids(start) == ids(back) and min(ids(start)) > 0 and len(set(ids(start))) == 3,
          'the three original segments were not restored')
    same_lane = [r for r in trips if physical(r['channel']) == physical(original)]
    check(all(r['segment'] == start['seg2'] for r in same_lane), 'vehicle middle segment mismatch')
    groups = []
    for c, old, new, before, after in [(start, original, borrowed, 2, expected),
                                      (back, borrowed, original, expected, 2)]:
        check((c['old'], c['new'], c['old_channel'], c['new_channel']) == (before, after, old, new),
              'wrong reversal order')
        shut, empty = c['closed'], c['empty']
        check(shut <= empty and empty + TRANSIT == c['inverted'] == c['opened'] - HOLD,
              'transfer or check shortened')
        last = [r for r in same_lane if r['channel'] == old and r['admit'] < shut]
        check(last and max(shut, max(r['retire'] for r in last)) == empty, 'incorrect drain time')
        check(sum(r['retire'] > shut for r in last) == c['cars_on_closure'], 'closure occupancy')
        check(not any(shut <= r['admit'] < c['opened'] for r in same_lane), 'admission during closure')
        check(not any(r['admit'] < c['opened'] and r['retire'] > empty for r in same_lane),
              'occupied during transfer')
        groups.append(len(last))
    groups.append(sum(r['channel'] == original and r['admit'] >= back['opened'] for r in same_lane))
    check(min(groups) > 0 and sum(groups) == len(same_lane), 'missing direction trace')
    return tuple(groups)


def verify_decisions(rows, trips, changes, last):
    check([r['frame'] for r in rows] == list(range(0, last + 1, 256)), 'decision cadence')
    target = 2
    predicted = []
    for row in rows:
        t = row['frame']
        recent, queue = [], []
        for d, name in enumerate(('in', 'out')):
            stream = [r for r in trips if r['direction'] == d]
            recent.append(sum(t - 512 <= r['request'] < t for r in stream))
            queue.append(sum(r['request'] < t <= r['admit'] for r in stream))
            check((row['recent_' + name], row[name + '_queue']) == (recent[d], queue[d]),
                  f'controller inputs at {t}')
        a, b = recent
        if t < 512 or t >= END:
            target = 2
        elif target != 2:
            side = 0 if target == 3 else 1
            if recent[1 - side] > 4 or (recent[side] < 6 and not queue[side]):
                target = 2
        elif a >= 8 and b <= 3 and a >= 3 * b and not queue[1]:
            target = 3
        elif b >= 8 and a <= 3 and b >= 3 * a and not queue[0]:
            target = 1
        current = allocation(changes, t - 1)
        check((row['current'], row['target']) == (current, target), f'decision at {t}')
        if target != current and not active_stage(changes, t - 1):
            predicted.append(t)
    check(predicted == [c['closed'] for c in changes], 'closure does not follow controller')



def event_counts(rows, key, last):
    events = Counter(r[key] for r in rows)
    value = 0
    result = []
    for t in range(last + 1):
        value += events[t]
        result.append(value)
    return result


def journey_totals(rows, summary, last):
    counts = {key: event_counts(rows, key, last) for key in ('request', 'admit', 'finish', 'retire')}
    waiting = [a - b for a, b in zip(counts['request'], counts['admit'])]
    counts['waiting'] = waiting

    def elapsed(start, end):
        return sum(r[end] - r[start] for r in rows)

    totals = {'trips': len(rows), 'last_frame': last, 'total_frames': elapsed('request', 'finish'),
              'entry_frames': elapsed('request', 'spawn'), 'road_frames': elapsed('spawn', 'finish'),
              'peak_waiting': max(waiting), 'borrowed': sum(r['channel'] in (2, 5) for r in rows)}
    for d, prefix in enumerate(('in', 'out')):
        stream = [r for r in rows if r['direction'] == d]
        totals[prefix + '_trips'] = len(stream)
        totals[prefix + '_frames'] = sum(r['finish'] - r['request'] for r in stream)
    for name, value in totals.items():
        check(summary[name] == value, 'wrong summary ' + name)
    check(summary['gap_checks'] > 0 and 5 <= summary['min_gap'] < 192 and
          math.isfinite(summary['min_gap']), 'invalid spacing record')
    return counts


def verify_samples(samples, events, trips, changes, last):
    expected = set(range(0, last + 1, 8)) | {last}
    for c in changes:
        expected.update(c[k] for k in ('closed', 'empty', 'inverted', 'opened'))
    check([r['frame'] for r in samples] == sorted(expected), 'missing or extra sample')
    for row in samples:
        t = row['frame']
        current = allocation(changes, t)
        c = active_stage(changes, t)
        following, strip, occupied, progress = current, -1, 0, 0
        phase = 'Complete' if t == last else 'Open'
        if c:
            following = c['new']
            strip = physical(c['old_channel'])
            occupied = sum(r['channel'] == c['old_channel'] and r['admit'] <= t < r['retire']
                           for r in trips)
            if t < c['empty']:
                phase = 'Drain'
                check(occupied > 0, 'empty drain')
            elif t < c['inverted']:
                phase = 'Transfer'
                progress = (t - c['empty']) / TRANSIT
            else:
                phase, progress = 'Check', 1
        check((row['state'], row['split'], row['next'], row['strip'], row['occupied']) ==
              (phase, current, following, strip, occupied), f'state mismatch at {t}')
        check(abs(row['progress'] - progress) < .000051, f'movement at {t}')
        for policy in POLICIES:
            n = events[policy]
            check(row['requests'] == n['request'][t] and
                  row[policy + '_wait'] == n['waiting'][t] and
                  row[policy + '_active'] == n['admit'][t] - n['retire'][t] and
                  row[policy + '_passed'] == n['finish'][t] and
                  row[policy + '_done'] == n['retire'][t], f'{policy} display at {t}')


def audit(data):
    trips, changes, decisions, samples, result = [data[name] for name in KINDS]
    check([r['policy'] for r in result] == list(POLICIES), 'missing result')
    a, b = result
    profile = a['profile']
    check(profile == b['profile'] and profile in (MORNING, EVENING, BALANCED), 'profile')
    count = a['trips']
    check(len(trips) == count * 2 and b['trips'] == count, 'number of trips')
    last = max(END, max(r['retire'] for r in trips))
    check(last <= END + 6144, 'timeout')
    lifetime = defaultdict(list)
    segments = defaultdict(set)
    events = {}
    for r in trips:
        ch, policy = r['channel'], r['policy']
        check(policy in POLICIES and ch in range(6) and r['direction'] == int(ch >= 3), 'direction')
        check(0 <= r['request'] <= r['admit'] < r['spawn'] <= r['path_mid'] < r['finish'] < r['retire'],
              'trip timeline')
        check(r['spawn'] < r['center'] < r['finish'], 'missing center crossing')
        check(16500 <= r['end_cm'] <= 18800 and r['dx_cm'] == r['end_cm'] * (1 - 2*r['direction']),
              'signed displacement')
        check(r['vehicle'] > 0 and r['segment'] > 0 and r['model'], 'missing vehicle evidence')
        lifetime[r['vehicle']].append((r['admit'], r['retire']))
        segments[policy, physical(ch)].add(r['segment'])
        split = 2 if policy == 'fixed' else allocation(changes, r['admit'])
        check(ch in list(range(split)) + list(range(3, 7 - split)), 'admission in wrong direction')
    for lifetimes in lifetime.values():
        lifetimes.sort()
        check(all(p[1] <= q[0] for p, q in zip(lifetimes, lifetimes[1:])), 'overlapping ID reuse')
    check(len(segments) == 8 and all(len(v) == 1 for v in segments.values())
          and len(set.union(*segments.values())) == 8, 'physical lane identity')
    by_policy = {}
    for policy, summary in zip(POLICIES, result):
        rows = sorted((r for r in trips if r['policy'] == policy), key=lambda r: r['id'])
        by_policy[policy] = rows
        check([r['id'] for r in rows] == list(range(count)), 'missing or repeated request')
        schedule(profile, rows, count)
        events[policy] = journey_totals(rows, summary, last)
    for left, right in zip(*by_policy.values()):
        check(all(left[k] == right[k] for k in ('id', 'request', 'model', 'direction')), 'unmatched demand')
    tidal = by_policy['tidal']
    check(a['swaps'] == 0 and b['swaps'] == len(changes), 'switch totals')
    groups = validate_changes(changes, profile, tidal)
    verify_decisions(decisions, tidal, changes, last)
    verify_samples(samples, events, tidal, changes, last)
    gain = (1 - b['total_frames'] / a['total_frames']) * 100
    return (f"{profile:8s} {count} per arm, {a['total_frames']/count:.1f} -> "
            f"{b['total_frames']/count:.1f} frames, saving {gain:.2f}%, "
            f"peak {a['peak_waiting']} -> {b['peak_waiting']}, directions {groups}")


def verify_film(path, runs):
    """Cross-check counters and lane state for each recorded game image."""
    phase, previous, run, chapters = None, -1, 0, []
    previous_seconds = -1
    count = 0
    events = {}
    with path.open(encoding='utf-8-sig', newline='') as f:
        for i, row in enumerate(csv.DictReader(f)):
            t = int(row['simulation_frame'])
            seconds = float(row['source_seconds'])
            if phase == 'Complete' and row['step'] == 'Open':
                check(previous == last, 'missing first scorecard')
                run += 1
                previous = -1
                events = {}
            check(int(row['frame']) == i and t >= previous and seconds > previous_seconds,
                  f'source frame order at {i}')
            previous, previous_seconds, count = t, seconds, i+1
            if phase != row['step']:
                phase = row['step']
                if phase != 'Setup':
                    chapters.append([phase, i, t])
            if phase in ('Title','Setup'):
                check(t == 0 and run == 0, 'invalid pre-roll')
                continue
            if not events:
                data = runs[run]
                last = data['result'][0]['last_frame']
                for policy, outcome in zip(POLICIES, data['result']):
                    rows = [r for r in data['trips'] if r['policy']==policy]
                    events[policy] = journey_totals(rows, outcome, last)
            switch = active_stage(data['changes'], t)
            expected = ('Complete' if t == last else 'Open') if not switch else (
                'Drain' if t < switch['empty'] else 'Transfer' if t < switch['inverted'] else 'Check')
            check(phase == expected and int(row['split']) == allocation(data['changes'], t),
                  f'recorded state at {i}')
            if phase == 'Transfer':
                check(abs(float(row['progress'])-(t-switch['empty'])/TRANSIT) < .000051,
                      f'recorded movement at {i}')
            for policy in POLICIES:
                check(int(row[policy+'_wait']) == events[policy]['waiting'][t] and
                      int(row[policy+'_passed']) == events[policy]['finish'][t], f'recorded counters at {i}')
    stages = 'Open Drain Transfer Check Open Drain Transfer Check Open Complete'.split()
    check([r[0] for r in chapters] == ['Title'] + stages * len(runs), 'movie missing a step')
    return count, chapters


def corruptions(data):
    if not data['changes']:
        return 0
    count = 0
    for table, key, value in [
        ('trips', 'model', 'Unmatched'), ('trips', 'dx_cm', 0), ('trips', 'segment', 0),
        ('trips', 'center', 0), ('changes', 'seg1', 0), ('changes', 'empty', 0),
        ('changes', 'cars_on_closure', -1), ('changes', 'inverted', 0),
        ('decisions', 'recent_in', 999), ('result', 'entry_frames', 0),
        ('samples', 'tidal_passed', 99), ('samples', 'progress', .5),
    ]:
        bad = deepcopy(data)
        bad[table][0][key] = value
        try:
            audit(bad)
        except ValueError:
            count += 1
        else:
            raise RuntimeError('accepted corrupted ' + key)
    return count


def main():
    args = sys.argv[1:]
    if not args:
        args = [str(Path(__file__).with_name('evidence'))]
    tests = 0
    n = 0
    for arg in args:
        root = Path(arg)
        manifest = root / 'checks.json'
        if manifest.exists():
            checked=json.loads(manifest.read_text(encoding='utf-8'))
            check(set(checked['sha256']) == {'recorded','morning','evening','evening-repeat','balanced','replay','release'},
                  'missing evidence group')
            for name, files in checked['sha256'].items():
                check(set(files)==set(KINDS), 'missing data hash')
                for k in KINDS:
                    raw=(root/name/(k+'.csv')).read_bytes()
                    # Git checkouts may have normalized the Windows text files to LF.
                    windows=raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
                    check(hashlib.sha256(windows).hexdigest()==files[k], 'unexpected change to '+name+'/'+k)
            count, chapters = verify_film(root/'frames.csv', [load(root/'recorded'),load(root/'evening')])
            film = checked['video']
            check(count == film['frames'] == film['distinct_reads'] and chapters == film['chapters'],
                  'movie count or chapter mismatch')
            print(f'Checked {count} distinct frame records across {len(chapters)} chapters.')
            for session in checked['sessions'].values():
                check(session['clean_exit'] and sum(session['errors_before_quit'].values())==0,
                      'engine failed before shutdown')
        dirs = [root] if (root / 'trips.csv').exists() else sorted(p.parent for p in root.rglob('result.csv'))
        check(dirs, 'No completed runs found in ' + str(root))
        for folder in dirs:
            tables = load(folder)
            print(folder.name, audit(tables))
            n += 1
            if not tests:
                tests = corruptions(tables)
    print(f'PASS: {n} completed runs, {tests} corruptions rejected.')


if __name__ == '__main__':
    main()
