"""Audit the paired native CS1 trials and video. Python 3.10+, local compiled policy."""
from __future__ import annotations

import argparse
import csv
import functools
import math
import sys
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from demo.verify import (KINDS, POLICIES, END, HOLD, MORNING, EVENING, BALANCED, check,
                         schedule, event_counts, journey_totals, active_stage, physical,
                         allocation, verify_decisions, load as basic_tables)
from regional.control.messages import Local

FLOATS = set(('minimum_side_margin west_pressure east_pressure speed_ratio occupancy stopped '
              'end_x end_z quarter_z center_z wheel_rad steer_rad max_bend max_error max_step').split())


def load(folder):
    data = basic_tables(folder)
    for name in ('setup', 'envelope', 'stations', 'votes', 'interlock', 'motion'):
        with (folder / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
            data[name] = [{k: (str if k in ('profile', 'policy', 'mechanism', 'stage') else
                               float if k in FLOATS else int)(v) for k, v in row.items()}
                          for row in csv.DictReader(f)]
    return data


def verify_votes(data, trips, last, policy):
    # Replay the extracted aggregate packets in a separate process. Check detector
    # totals against the order of each stream's independently logged centre passages.
    changes, decisions = data['changes'], data['decisions']
    ticks = list(range(128, last + 1, 128))
    check([r['t'] for r in data['votes']] == ticks, 'vote cadence')
    check(len(data['stations']) == 4 * len(ticks), 'sample count')
    tally, targets = defaultdict(int), {0: 2}
    centres = [event_counts([r for r in trips if r['direction'] == d], 'center', last)
               for d in (0, 1)]
    with Local() as controller:
        controller.reset(1, 5, [4, 4], [1.8, 1.8])
        for j, (t, votes) in enumerate(zip(ticks, data['votes'])):
            width = allocation(changes, t - 1)
            check(width == votes['width'], 'policy width')
            packet = []
            for k in range(4):
                r = data['stations'][j * 4 + k]
                site, d = divmod(k, 2)
                check((r['t'], r['station'], r['direction'], r['width']) == (t, site, d, width),
                      'observation schema')
                pair = r['inbound'], r['outbound']
                sp, occ, halt = r['speed_ratio'], r['occupancy'], r['stopped']
                check(min(pair) >= 0 and all(0 <= v <= 1 for v in (sp, occ, halt)), 'sensor range')
                for i, n in enumerate(pair):
                    tally[site, d, i] += n
                check(tally[site, d, 0] >= tally[site, d, 1], 'negative station stock')
                packet.append((3 + site, d, pair[0] / 5, pair[1] / 5, sp, occ, halt, 1))
            for d in (0, 1):
                check(tally[d, d, 1] >= centres[d][t] >= tally[1 - d, d, 0], 'out-of-order passage')
            response = controller.observe(width, width, packet)
            targets[t] = 2 + response.west if response.west == response.east else 2
            check((votes['west'], votes['east'], votes['proposal']) ==
                  (response.west, response.east, targets[t]), 'district replay')
            for name, prefix in [('west', 'w'), ('east', 'e')]:
                value = getattr(response, prefix + '_forward') - getattr(response, prefix + '_reverse')
                check(abs(votes[name + '_pressure'] - value) <= .000014, 'pressure replay')
    if policy == 'Entry':
        verify_decisions(decisions, trips, changes, last)
        return
    check([r['frame'] for r in decisions] == [0] + ticks, 'pair cadence')
    expected = []
    for r in decisions:
        t = r['frame']
        current = allocation(changes, t - 1)
        target = 2 if t >= END else targets[t]
        check((r['current'], r['target']) == (current, target), 'wrong pair decision')
        for k, name in enumerate(('in', 'out')):
            stream = [v for v in trips if v['direction'] == k]
            check(r['recent_' + name] == sum(t-512 <= v['request'] < t for v in stream) and
                  r[name + '_queue'] == sum(v['request'] < t <= v['admit'] for v in stream), 'display counter')
        if not active_stage(changes, t-1) and current != target:
            expected.append(t)
    check(expected == [c['closed'] for c in changes], 'wrong command time')


@functools.lru_cache(maxsize=1)
def geometry():
    """Independent reconstruction from end delays and the pinned lengths."""
    def smooth(x):
        v = max(0, min(1, x))
        return 6*v**5 - 15*v**4 + 10*v**3

    result, endpoints, last = [], [], []
    roll = 0.
    for f in range(417):
        t = f / 416
        z = []
        for j in range(35):
            u = j / 34
            delay = .585 * u * (1 + u * (1-u))
            z.append(4.6 * smooth((t-delay)/.415) + .4 * smooth(t))
        dz = [q-p for p,q in zip(z,z[1:])]
        angles = [math.degrees(math.asin(value/2)) for value in dz]
        bends = [abs(q-p) for p,q in zip(angles,angles[1:])] + [2*abs(angles[-1])]
        points = [(0., z[-1])]
        for i in range(33,-1,-1):
            points.append((points[-1][0] + math.sqrt(4 - dz[i]**2), z[i]))
        end = points[-1]
        maximum = max((math.dist(a,b) for a,b in zip(last, points)), default=0)
        if last:
            roll += math.dist(end, last[-1]) / .323
        endpoints.append(end)
        result.append((end[0], z[0], z[17], z[34], roll, max(bends), maximum))
        last = points
    for f in range(417):
        steer = 0.
        if 0 < f < 416:
            a, b = endpoints[f-1], endpoints[f+1]
            steer = math.atan2(b[0]-a[0], b[1]-a[1])
        result[f] += (steer,)
    return result

def verify_motion(data, trips, transit, injected):
    changes = data['changes']
    envelope, = data['envelope']
    spine = transit == 416
    travel = [r['opened'] - r['closed'] for r in changes] or [0]
    check([envelope['first_transition'], envelope['last_transition']] == [travel[0], travel[-1]],
          'closure durations')
    margin = envelope['minimum_side_margin']
    check(0 < margin < 2 if spine else margin == 100, 'barrier envelope')
    expected = [(t, c) for c in changes for t in range(c['closed'], c['opened']+1)]
    check(len(data['interlock']) == len(expected), 'missing clearance frame')
    absent = []
    quiet = False
    for (t, c), row in zip(expected, data['interlock']):
        check((row['t'], row['closed']) == (t, c['closed']), 'clearance frame order')
        n = sum(r['channel'] == c['old_channel'] and r['admit'] < t < r['retire'] for r in trips)
        check(row['registered'] == n, 'admission ledger mismatch')
        sensor = row['physical']
        if t == c['closed']:
            quiet = False
        if sensor < 0:
            check(sensor == -1 and t < c['empty'], 'lost independent observation after motion start')
            absent.append(t)
        ok = not n and sensor == 0
        if t < c['empty']:
            stage = 'unknown' if sensor < 0 else 'observe' if ok else 'drain'
            check(not (quiet and ok), 'two empty samples without motion')
        else:
            check(quiet and ok, 'motion without two independent zeroes')
            stage = 'move' if t < c['inverted'] else 'invert' if t == c['inverted'] else (
                'verify' if t < c['opened'] else 'open')
        quiet = ok
        check((row['stage'], row['confirmed']) == (stage, int(t >= c['empty'])), 'gate state')
    if injected:
        check(len(absent) == 96 and absent == list(range(changes[0]['empty']-97, changes[0]['empty']-1)),
              'missing outage or failed to reacquire')
    else:
        check(not absent, 'unexpected scan outage')
    expected = [(step, c) for c in changes for step in range(417)] if spine else []
    check(len(data['motion']) == len(expected), 'missing rigid link record')
    for (step, c), row in zip(expected, data['motion']):
        check(tuple(row[k] for k in ('t','closed','step','old','new')) ==
              (c['empty'] + step, c['closed'], step, c['old'], c['new']), 'pose order')
        direction, base = c['new'] - c['old'], 5 * (c['old']-2)
        x, end, mid, centre, roll, bend, maximum, steer = geometry()[step]
        values = (x, base + direction*end, base + direction*mid, base + direction*centre,
                  direction*roll, direction*steer, bend, 0, maximum)
        for key, v in zip('end_x end_z quarter_z center_z wheel_rad steer_rad max_bend max_error max_step'.split(), values):
            tol = 3e-6 if key == 'steer_rad' else 1e-8
            check(abs(row[key]-v) < tol, f'wrong {key} at {step}, logged {row[key]} vs {v}')


def validate_changes(changes, profile, trips, transit, injected):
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
        check(shut <= empty and empty + transit == c['inverted'] == c['opened'] - HOLD,
              'transfer or check shortened')
        last = [r for r in same_lane if r['channel'] == old and r['admit'] < shut]
        missing = 97 if injected and c is start else 0
        check(last and max(shut, max(r['retire'] for r in last)) + 1 + missing == empty,
              'incorrect drain time')
        check(sum(r['retire'] > shut for r in last) == c['cars_on_closure'], 'closure occupancy')
        check(not any(shut <= r['admit'] < c['opened'] for r in same_lane), 'admission during closure')
        check(not any(r['admit'] < c['opened'] and r['retire'] > empty for r in same_lane),
              'occupied during transfer')
        groups.append(len(last))
    groups.append(sum(r['channel'] == original and r['admit'] >= back['opened'] for r in same_lane))
    check(min(groups) > 0 and sum(groups) == len(same_lane), 'missing direction trace')
    return tuple(groups)


def verify_samples(samples, events, trips, changes, last, transit):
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
            elif t < c['inverted']:
                phase = 'Transfer'
                progress = (t - c['empty']) / transit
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


def audit(data, injected=False):
    config, = data['setup']
    mechanism, policy = config['mechanism'], config['policy']
    transit = 416 if mechanism == 'Spine' else 576
    check(mechanism in ('Truck', 'Spine') and policy in ('Entry', 'Pair') and
          (config['transfer'], config['interval'], config['hold']) == (transit,128,HOLD), 'setup')
    trips, changes, decisions, samples, result = [data[name] for name in KINDS]
    check([r['policy'] for r in result] == list(POLICIES), 'missing result')
    a, b = result
    profile = a['profile']
    check(profile == config['profile'] == b['profile'] and profile in (MORNING, EVENING, BALANCED), 'profile')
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
    groups = validate_changes(changes, profile, tidal, transit, injected)
    verify_votes(data, tidal, last, config['policy'])
    verify_motion(data, tidal, transit, injected)
    verify_samples(samples, events, tidal, changes, last, transit)
    gain = (1 - b['total_frames'] / a['total_frames']) * 100
    return (f"{profile:8s} {count} per arm, {a['total_frames']/count:.1f} -> "
            f"{b['total_frames']/count:.1f} frames, saving {gain:.2f}%, "
            f"peak {a['peak_waiting']} -> {b['peak_waiting']}, directions {groups}")


def verify_film(path, runs):
    """Cross-check counters and lane state for each recorded game image."""
    transit = runs[0]['setup'][0]['transfer']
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
                check(abs(float(row['progress'])-(t-switch['empty'])/transit) < .000051,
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
    cases = [
        ('trips', 'model', 'Unmatched'), ('trips', 'dx_cm', 0), ('trips', 'segment', 0),
        ('trips', 'center', 0), ('changes', 'seg1', 0), ('changes', 'empty', 0),
        ('changes', 'cars_on_closure', -1), ('changes', 'inverted', 0),
        ('decisions', 'recent_in', 999), ('result', 'entry_frames', 0),
        ('samples', 'tidal_passed', 99), ('samples', 'progress', .5),
        ('stations', 'inbound', 1000), ('stations', 'speed_ratio', math.nan),
        ('votes', 'proposal', 0), ('votes', 'west_pressure', 10),
        ('interlock', 'physical', -1), ('interlock', 'confirmed', 1),
        ('setup', 'hold', 0), ('envelope', 'minimum_side_margin', -1)]
    if data['motion']:
        cases += [('motion', name, 500) for name in
                  ('end_x','end_z','center_z','quarter_z','step','wheel_rad','steer_rad','max_bend','max_error','max_step')]
    for table, key, value in cases:
        bad = deepcopy(data)
        bad[table][0][key] = value
        try:
            audit(bad)
        except ValueError:
            continue
        raise ValueError(f'corruption not caught in {table} {key}')
    return len(cases)


def check_session(session, negative=False):
    if not session.is_dir():
        raise FileNotFoundError(session)
    injected = (session/'fault.txt').exists()
    log = (session/'session.log').read_text(encoding='utf-8-sig')
    check('ERROR' not in log and 'TEST TIMEOUT' not in log and 'Exit dedicated session' in log,
          'no clean exit')
    records, failed, drivers = [], [], []
    for number, folder in enumerate(sorted(session.glob('run-*-*')), 1):
        if not (folder/'result.csv').is_file():
            check(f'CANCEL round={number} ' in log, 'unexplained partial round')
            failed.append(number)
            continue
        data = load(folder)
        cfg, = data['setup']
        check(f"run-{number:02d}-{cfg['profile']}" == folder.name and number == cfg['round'],
              'session round order')
        check(f'COMPLETE round={number} ' in log, 'missing completion marker')
        drivers.append((cfg['policy'],cfg['mechanism'],cfg['profile']))
        print(f"{session.name} #{number} {cfg['policy']} {cfg['mechanism']}", audit(data,injected))
        if negative and not records and not injected:
            print('corruption checks', corruptions(data))
        records.append(data)
    check(bool(records), 'no completed round')
    if (session/'suite.txt').exists():
        check(failed == [4] and len(records) == 4 and 'CHECK completed suite' in log and
              'Released private scenario clock' in log and 'CHECK pause, camera' in log, 'partial playback suite')
    else:
        check(not failed, 'cancelled session')
    if (session/'compare.txt').exists():
        check(len(drivers) == 12 and set(drivers) ==
              {(p, m, f) for p in ('Pair','Entry') for m in ('Spine','Truck')
               for f in (MORNING, EVENING, BALANCED)}, 'incomplete factorial')
        for f in (MORNING, EVENING, BALANCED):
            requests = {tuple(sorted((r['id'],r['request'],r['direction'],r['model'])
                                    for r in x['trips'] if r['policy']=='fixed'))
                        for x in records if x['setup'][0]['profile']==f}
            check(len(requests)==1, 'different demand across treatments')
    if (session/'frames.csv').is_file():
        n, chapters = verify_film(session/'frames.csv', records)
        check(f'frames={n} unique={n} fps=30' in log, 'incomplete recording')
        print(f"{n} video frames", chapters)
    return records


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('sessions', type=Path, nargs='+')
    args.add_argument('--negative', action='store_true')
    params = args.parse_args()
    for path in params.sessions:
        check_session(path, params.negative)
