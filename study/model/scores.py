"""Common paired statistics. No SUMO or game runtime needed to audit the archive."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import random
import statistics as st

import city
import game_audit as game
import plans
import signal_check

ROOT = plans.ROOT
DATA = ROOT / 'study/data'
OUT = ROOT / 'study/results'
check = game.require


def gain(x, y):
    return 100*(1-y/x)


def p95(values):
    return sorted(values)[(95*len(values)+99)//100-1] if values else None


def pair(x, y, labels):
    """Pooled time ratio. Always resample intact paired clusters."""
    blocks = defaultdict(lambda: [0,0])
    check(len(x) == len(y) == len(labels) and len(x)>0, "Not paired")
    for a, b, k in zip(x, y, labels):
        blocks[k][0] += a
        blocks[k][1] += b
    groups = list(blocks.values())
    est = gain(sum(x),sum(y))
    observed = [gain(*r) for r in groups]
    lo = hi = None
    if len(groups) > 1:
        if all(a == b for a,b in groups):
            lo = hi = 0.
        else:
            rng = random.Random(20261213)
            dist = []
            for _ in range(10000):
                a,b = zip(*rng.choices(groups, k=len(groups)))
                dist.append(gain(sum(a),sum(b)))
            dist.sort()
            lo,hi = dist[249],dist[9749]
    return dict(gain=est, lo=lo, hi=hi, n=len(x), blocks=len(groups),
                minimum=min(observed),maximum=max(observed),
                win=sum(a>b for a,b in zip(x,y)), tie=sum(a==b for a,b in zip(x,y)),
                loss=sum(a<b for a,b in zip(x,y)))


def write_rows(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def verify_rows(path,rows):
    expected=[{k:('' if v is None else str(v)) for k,v in r.items()} for r in rows]
    check(list(plans.read(path))==expected, f"Stale summary table {path.name}")


def native(names, export=None, writer=write_rows):
    check(set(names).isdisjoint((*plans.REJECTED,'space0')),'Rejected or calibration input cannot be scored')
    requests,events = {},{}
    controls = 0
    mapping = list(plans.profiles())
    by_day = {r['seed']:r['date'] for r in mapping}
    for name in names:
        trips,swaps,decisions = game.audit(game.ARCHIVE / name)
        requests.update(trips)
        events.update(swaps)
        controls += sum(len(v) for v in decisions.values())
    seq = sorted({(k[0],k[1]) for k in requests})
    policies = [p for p in game.DEV_RULES if (*seq[0],p) in requests]
    def timing(tr):
        return tr["finish"]-tr["request"]
    def weak(scene,tr):
        if not scene.startswith(('on_time','late','limited')):
            return False
        t = tr['request'] - (1024 if scene.startswith("late") else 0)
        return (1280 <= t < 4352 and tr['direction']==1) or (5888 <= t < 8960 and tr['direction']==0)
    def block(key):
        seed = key[0]
        if names[0] in plans.NATIVE:
            return (seed-2001)%5 if key[1]=='profile' else (seed-1000)//4
        if names[0].startswith("main"):
            return (seed-1000)//4
        if names[0].startswith("profile"):
            return by_day[seed]
        return 0
    rows = {}
    for (seed,scene,p),trips in sorted(requests.items()):
        wait = sum(r["admit"]-r["request"] for r in trips)
        swaps = events[seed,scene,p]
        rows[seed,scene,p] = dict(seed=seed,scene=scene,policy=p,count=len(trips),
            total_frames=sum(map(timing,trips)),wait_frames=wait,
            p95=p95([timing(x) for x in trips]),weak_p95=p95([timing(x) for x in trips if weak(scene,x)]),
            use_in=sum(x["channel"]==2 for x in trips),use_out=sum(x["channel"]==5 for x in trips),
            changes=len(swaps),closed_frames=sum(e['opened']-e['closed'] for e in swaps))
    if export:
        writer(OUT / export,list(rows.values()))
    counts = dict(trips=sum(map(len,requests.values())), decisions=controls, cases=len(requests),
                  changes=sum(len(v) for v in events.values()))
    result = {'counts':counts}
    scenes = sorted({s for _,s in seq})
    for suffix in ('','108','144'):
        if 'on_time'+suffix in scenes:
            scenes.append('peaks'+suffix)
    for scene in scenes:
        selected = [key for key in seq if key[1] == scene
                    or (scene.startswith('peaks') and key[1] in ('on_time'+scene[5:],'late'+scene[5:]))]
        group = result[scene] = {}
        def times(rule):
            return [rows[k+(rule,)]['total_frames'] for k in selected]
        for p in policies:
            cells = [k+(p,) for k in selected]
            trips = [r for k in cells for r in requests[k]]
            swaps = [r for k in cells for r in events[k]]
            w = [(tr['direction'],timing(tr)) for k in cells for tr in requests[k] if weak(k[1],tr)]
            t = times(p)
            n = len(trips)
            entry = sum(rows[k]['wait_frames'] for k in cells)
            before_spawn = sum(tr['spawn']-tr['request'] for tr in trips)
            stat = dict(n=n,mean=sum(t)/n,wait=entry/n,after_entry=(sum(t)-entry)/n,
                     before_spawn=before_spawn/n,after_spawn=(sum(t)-before_spawn)/n,
                     p95=p95([timing(tr) for tr in trips]),weak_n=len(w),weak_p95=p95([v for _,v in w]),
                     weak_out=p95([v for d,v in w if d==1]),weak_in=p95([v for d,v in w if d==0]),
                     changes=len(swaps),change_runs=sum(bool(events[k]) for k in cells),
                     changes_with_cars=sum(e['empty'] > e['closed'] for e in swaps),
                     close_mean=st.mean(e['opened']-e['closed'] for e in swaps) if swaps else 0,
                     moved_in=sum(rows[k]['use_in'] for k in cells),
                     moved_out=sum(rows[k]['use_out'] for k in cells),
                     vs_fixed=pair(times("fixed"),t,[block(k) for k in selected]))
            if p == "aware" and 'clock' in policies:
                stat["vs_clock"] = pair(times("clock"), t,[block(k) for k in selected])
            if w:
                # Twelve lighter-direction requests per peak, so the nearest-rank
                # P95 for a single peak is its maximum. Keep the pooled P95 primary.
                peaks = []
                for k in cells:
                    for d in (0,1):
                        def weak_tail(treatment):
                            times_in_peak = [timing(t) for t in requests[treatment]
                                             if weak(k[1],t) and t['direction']==d]
                            check(len(times_in_peak)==12, "Lighter flow missing")
                            return p95(times_in_peak)
                        peaks.append(weak_tail(k)/weak_tail(k[:2]+('fixed',)))
                stat['weak_windows'] = len(peaks)
                stat['weak_over'] = sum(x>1.1+1e-10 for x in peaks)
                stat['weak_max_pct'] = (max(peaks)-1)*100
            if scene == 'profile':
                stat["am_remaining"] = sum(tr['request'] < 4352 and tr["retire"] > 5888 for tr in trips)
                ratios = []
                for k in cells:
                    for start in [1280,5888]:
                        for d in (0,1):
                            def tail(cell):
                                return p95([timing(tr) for tr in requests[cell] if tr['direction']==d
                                            and start <= tr['request'] < start+3072])
                            ratios.append(tail(k)/tail(k[:2]+("fixed",)))
                stat['p95_exceedances'] = sum(a>1.1+1e-10 for a in ratios)
                stat['p95_worst_pct'] = (max(ratios)-1)*100
                stat['p95_samples'] = len(ratios)
            group[p] = stat
    return result


def spacing(names, rejected=False):
    records=[]
    for name in names:
        folder = (game.ARCHIVE.parent / 'rejected' if rejected else game.ARCHIVE) / name
        if rejected:
            game.audit(folder)
        records.extend(plans.read(folder/'spacing.csv'))
    lengths = {int(r['length_cm']) for r in records}
    check(len(lengths)==1,'Length changed')
    return dict(cases=len(records),car_length=lengths.pop()/100,
                min_gap=min(int(row['min_cm']) for row in records)/100,
                pair_frames=sum(int(row['pair_frames']) for row in records),
                short_frames=sum(int(row['overlap_frames']) for row in records))


def sumo_sets():
    # Fail if any source row, policy, paired demand or site-hour is missing.
    result = {}
    for month, filename, policies, shapes in (
            (10, 'replay', ['fixed','clock','live'], ['uniform']),
            (11, 'november', ['fixed','clock','live','guard'], ['uniform','pulse']),
            (11, 'ten', ['fixed','clock','live','guard'], ['inbound10'])):
        ideal = {(site,d,h): (i,o,c) for site,d,h,i,o,c in plans.hours(month)}
        check(len(ideal)==(124 if month==10 else 120), "Unexpected MTA count")
        rows = list(plans.read(OUT / f'{filename}.csv'))
        check(len(rows)==len(ideal)*len(shapes)*len(policies), "Wrong replay size")
        for shape in shapes:
            groups = defaultdict(dict)
            for r in rows:
                if r.get('shape','uniform') != shape:
                    continue
                key = (int(r['site']),r['date'],int(r['hour']))
                check(ideal[key] == tuple(int(r[k]) for k in ('n_in','n_out','clock_in')), "Bad field match")
                if shape == 'inbound10':
                    volume,bins = plans.allocation(*key,int(r["n_in"]))
                    check(volume == int(r['zone_n']) and bins == list(map(int,r['in_bins'].split('|'))),
                          "Ten-minute reconstruction mismatch")
                check(r['policy'] not in groups[key], "Duplicate replay")
                groups[key][r['policy']] = r
            check(set(groups)==set(ideal), "Missing field input")
            for g in groups.values():
                check(list(g)==policies,"Missing treatment")
                for p,r in g.items():
                    check_row(r,g["fixed"],p,3600)
                    if p=='clock':
                        check(int(r['changes']) == 2*(int(r['clock_in'])!=2), "Timetable not followed")
            label = 'october' if month==10 else 'november' if shape=='uniform' else shape
            keys = sorted(groups)
            result[label] = sumo_group(groups,keys,[k[1] for k in keys])
            if shape=='inbound10':
                tolls = [ideal[key][0] for key in keys]
                zone = [int(groups[k]['fixed']['zone_n']) for k in keys]
                deviations = [100*abs(1-b/a) for a,b in zip(tolls,zone)]
                result['alignment'] = dict(bins=6*len(keys),toll_in=sum(tolls),zone_in=sum(zone),
                                            med_abs_pct=st.median(deviations),max_abs_pct=max(deviations))
                # Descriptive strata only. The schedule predates this replay.
                result['by_timetable']={}
                for allocation in (1,2,3):
                    subset=[k for k in keys if ideal[k][2]==allocation]
                    result['by_timetable'][str(allocation)]=sumo_group(groups,subset,[k[1] for k in subset])
            if shape in ('uniform','inbound10'):
                result[label+'_sites'] = {}
                for s,h in itertools_pairs((27,28),(8,17)):
                    selection = [k for k in keys if k[0]==s and k[2]==h]
                    result[label+'_sites'][f'{s}_{h}'] = sumo_group(groups,selection,[k[1] for k in selection])
    # Check the 15-minute series independently of the exporter.
    raw = list(plans.read(DATA/'bqe.csv'))
    bins = {(r['direction'],int(r['d']),int(r['hh']),int(r['mm'])): int(r['vol']) for r in raw}
    check(len(raw)==len(bins)==1728 and sum(v==0 for v in bins.values())==26 and
          {k[1] for k,v in bins.items() if not v}=={4}, "Unexpected BQE extract")
    for resolution in (15,60):
        groups = defaultdict(dict)
        for r in plans.read(OUT/'quarter.csv'):
            if int(r['minutes']) != resolution:
                continue
            key = (int(r['date'][-2:]),int(r['start']))
            check(r['date'].startswith('2025-05-') and r['policy'] not in groups[key], "Bad DOT replay")
            for index,d in enumerate(('NB','SB')):
                n = sum(bins[d,key[0],h,m] for h in range(key[1],key[1]+4) for m in (0,15,30,45))
                check(n==int(r[('n_in','n_out')[index]]), "Incorrect DOT trip totals")
            groups[key][r['policy']] = r
        keys=sorted(groups)
        check(keys==[(d,h) for d in range(3,12) if d!=4 for h in [6,15]], "DOT window coverage")
        for g in groups.values():
            check(list(g)==["fixed","live","guard"], "DOT policy coverage")
            for p,r in g.items():
                check_row(r,g['fixed'],p,14400)
        result[f'nyc{resolution}'] = sumo_group(groups,keys,[k[0] for k in keys])
    return result


def itertools_pairs(aa,bb):
    return ((a,b) for a in aa for b in bb)


def regional():
    rows = list(plans.read(OUT/'region.csv'))
    result = {}
    check(len(rows)==320, "Wrong number of network runs")
    inputs = {}
    for scene in ("peak","balanced","side","limited"):
        groups = defaultdict(dict)
        for r in rows:
            if r["scene"] != scene:
                continue
            seed,rule = int(r['seed']),r['rule']
            check(rule not in groups[seed], "Duplicate network run")
            groups[seed][rule]=r
            check(int(r["requested"])==(1344 if scene=="side" else 1254) and
                  sum(int(r[k+"_n"]) for k in "ARC")==int(r["requested"]) and
                  sum(float(r[k+"_s"]) for k in "ARC")==float(r["total_s"]), "Regional accounting")
            check(float(r['speed'])==(4.0 if scene=='limited' else 15.0), "Bad speed control")
            if scene in ('peak','limited'):
                check(inputs.setdefault(seed,r['demand_sha256'])==r['demand_sha256'], "Input mismatch")
            if int(r["changes"])==0:
                check(int(r["borrowed"])==0, "Nonzero use of closed lane")
        keys=sorted(groups)
        check(keys==list(range(301,321)), "Missing network seed")
        for g in groups.values():
            check(list(g)==['fixed','clock','local','region'], "Policy coverage")
            for p,r in g.items():
                check_row(r,g['fixed'],p,1560,True)
        result[scene] = sumo_group(groups,keys,keys,True)
    return result


def signals():
    train = list(plans.read(OUT/'signal-train.csv'))
    chosen = signal_check.choose(train)
    test = list(plans.read(OUT/'signal-eval.csv'))
    selected = sorted({14,*chosen.values()})
    scored = {'chosen':chosen,'train':{},'eval':{}}
    for stage,rows,greens,keys in (('train',train,signal_check.GRID,signal_check.TRAIN),
                                   ('eval',test,selected,signal_check.EVAL)):
        groups = {g:{k:{} for k in keys} for g in greens}
        shared = {}
        for r in rows:
            g,k,p = int(r['side_green']),int(r['seed']),r['rule']
            check(r['scene']=='side' and p not in groups[g][k] and int(r['requested'])==1344
                  and sum(int(r[leg+'_n']) for leg in 'ARC')==1344 and float(r['speed'])==15.0
                  and sum(float(r[leg+'_s']) for leg in 'ARC')==float(r['total_s']),
                  "Signal input or trip total changed")
            check(shared.setdefault(k,r['demand_sha256'])==r['demand_sha256'], "Signal demand changed")
            groups[g][k][p]=r
        for g in greens:
            for pair_rows in groups[g].values():
                check(tuple(pair_rows)==signal_check.POLICIES, "Unpaired signal treatment")
                for policy,r in pair_rows.items():
                    check_row(r,pair_rows['fixed'],policy,1560,True)
            scored[stage][str(g)]=sumo_group(groups[g],keys,keys,True)
        if stage=='eval':
            def times(g,p):
                return [float(groups[g][k][p]['total_s']) for k in keys]
            g0,gr=chosen['fixed'],chosen['region']
            scored['trained_vs_trained'] = pair(times(g0,'fixed'),times(gr,'region'),keys)
            scored['signal_only'] = pair(times(14,'fixed'),times(g0,'fixed'),keys)
            scored['combined'] = pair(times(14,'fixed'),times(gr,'region'),keys)
    return scored


def compute(export=True):
    import diagnostics
    import engine_checks
    import junction_ledger
    import key_results
    import lights
    import merge
    import reference
    import watch
    writer=write_rows if export else verify_rows
    check([dict((k,str(v)) for k,v in r.items()) for r in plans.profiles()]==
          list(plans.read(OUT / "profile-map.csv")), "Profile export stale")
    game.audit(game.location('space0'))
    distance,grid=plans.calibrated_gap()
    summary=dict(census=city.summarize(), dev=native(['develop01']),
                main=native([f'main{i}' for i in range(1,6)],'game-summary.csv',writer),
                profiles=native(list(plans.EXTRA[:3]),'profile-summary.csv',writer),
                gap12=native(['gap12']),gap27=native(['gap27']),
                native=native(plans.NATIVE,'native-summary.csv',writer),spacing=spacing(plans.NATIVE),
                calibration=dict(distance=distance,grid=grid),
                rejected={key:spacing([key],rejected=True) for key in plans.REJECTED},
                regional=regional(),public=sumo_sets(),junction_ledger=junction_ledger.verify(),
                signals=signals(),diagnostics=diagnostics.summarize(),sparse=reference.summary(),
                engine=engine_checks.check_frozen(connected=True,signals=True,loads=True,observe=True),
                watch=watch.summarize(export=export,check_table=not export),
                loads=lights.summarize(names=lights.LOADS,export=export,check_table=not export),
                speeds=reference.speeds(),
                signal_setup=lights.summarize(names=['lamp'])['counts'],
                lights=lights.summarize(export=export,check_table=not export),
                merge=merge.summarize(export=export,check_table=not export))
    writer(OUT/'key-results.csv',key_results.rows(summary))
    return summary


def check_row(r, baseline, controller, cutoff, region=False):
    check(r['demand_sha256']==baseline['demand_sha256'] and len(r['demand_sha256'])==64
          and r['seed']==baseline['seed'] and int(r['requested'])==int(r['arrived'])==int(baseline['requested']),
          "Missing or mismatched trips")
    n = int(r['requested'])
    check(n>0 and abs(float(r['mean_s'])-float(r['total_s'])/n)<0.00051, "Incorrect mean")
    check(all(math.isfinite(float(r[k])) and float(r[k])>=0
              for k in ("in_s","out_s","in_p95_s","out_p95_s","entry_wait_s","total_s","p95_s")),
          "Bad duration")
    if not region:
        check(int(r['n_in'])+int(r['n_out'])==n and
              abs(float(r['in_s'])*int(r['n_in'])+float(r['out_s'])*int(r['n_out'])-
                  float(r['total_s'])) <= 0.00051*n, "Directional totals disagree")
    else:
        waits=[float(r[k+'_entry_s']) for k in 'ARC']
        check(all(0<=w<float(r[d+'_s']) for d,w in zip('ARC',waits)) and
              abs(sum(waits)/n-float(r['entry_wait_s']))<=0.00051,'Approach delays disagree')
    events = r['trace'].split('|') if r['trace'] else []
    check(len(events)==int(r['changes']) and (controller!='fixed' or not events), "Bad changes")
    before = 2
    last = 0
    for event in events:
        interval,layout = event.split('=')
        s,e = map(float,interval.split('>'))
        check(s>=last and 5<=e-s<=(720 if region else 120) and int(layout) in (1,2,3)
              and abs(int(layout)-before)==1 and e<=cutoff+1620, "Bad transition")
        before,last = int(layout),e
    check(before==2, "No restoration")
    if controller=='guard':
        check(len(events)<=2, "Excess loan")


def sumo_group(data, labels, paired_by, region=False):
    result = {}
    baseline = [data[k]['fixed'] for k in labels]
    def totals(group):
        return [float(r['total_s']) for r in group]
    for p in data[labels[0]]:
        rows = [data[k][p] for k in labels]
        count = sum(int(r['requested']) for r in rows)
        changes = sum(int(r['changes']) for r in rows)
        stats = result[p] = dict(n=count,mean=sum(totals(rows))/count,
            wait=sum(int(r['requested'])*float(r['entry_wait_s']) for r in rows)/count,
            changes=changes,change_runs=sum(int(r['changes'])>0 for r in rows),
            vs_fixed=pair(totals(baseline),totals(rows),paired_by))
        for alt in ("clock","local"):
            if p in ("region","guard","live") and alt in data[labels[0]]:
                alt_rows = [data[k][alt] for k in labels]
                stats["vs_"+alt] = pair(totals(alt_rows),totals(rows),paired_by)
        if region:
            def driving(group):
                return [float(r['total_s'])-sum(float(r[d+'_entry_s']) for d in 'ARC') for r in group]
            on_road=driving(rows)
            stats['wait']=(sum(totals(rows))-sum(on_road))/count
            stats['after_entry']=sum(on_road)/count
            stats['after_entry_vs_fixed']=pair(driving(baseline),on_road,paired_by)
            for field in ('A_p95','R_p95','C_p95','C_s','b_busy_s','b_stopped_s','c_stopped_s',
                          'max_b','peak_pending','borrowed'):
                stats[field] = st.mean(float(r[field]) for r in rows)
            stats['side_mean'] = stats["C_s"]/int(rows[0]['C_n'])
            keys = ['R_p95','C_p95']
        else:
            keys = ['in_p95_s','out_p95_s']
        tails = [max(float(r[k])/float(b[k]) for k in keys) for r,b in zip(rows,baseline)]
        stats['tail_over'] = sum(t>1.1+1e-10 for t in tails)
        stats['worst'] = (max(tails)-1)*100
        stats['worst_id'] = str(labels[tails.index(max(tails))])
    return result


if __name__=='__main__':
    summary = compute()
    with (OUT / 'summary.json').open('w', encoding='utf-8', newline='\n') as f:
        json.dump(summary,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    for section in ("main","profiles","gap12","gap27","native","merge","lights","loads"):
        print(section,summary[section]['counts'])
    print("All game records and SUMO summaries verified.")
