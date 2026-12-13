"""Fault injection on copies of archived measurements. No game or simulator required."""
import copy
import csv
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import game_audit as ga
import scores


class NativeLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ga.ARCHIVE / 'main1'
        cls.key = (1000, "on_time", "clock")
        cls.bundle = [ga.groups(folder / (file + ".csv"))[cls.key] for file in
                      ("trips","switches","decisions")]
        cls.last = int(re.search("COMPLETE trial frame ([0-9]+)",
                                 (folder / 'run.txt').read_text()).group(1))

    def setUp(self):
        self.cars, self.changes, self.votes = copy.deepcopy(self.bundle)

    def verify(self):
        return ga.verify_case(self.key,self.cars,self.changes,self.votes,self.last)

    def test_valid(self):
        self.assertEqual(len(self.verify()),4)

    def test_dropped_and_duplicate(self):
        self.cars.pop()
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.verify()
        self.cars.append(self.cars[0])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.verify()

    def test_early_removal(self):
        self.cars[0]['end_cm'] = 14999
        with self.assertRaisesRegex(ValueError,"trajectory"):
            self.verify()

    def test_cross_direction(self):
        self.cars[0]['channel'] = (self.cars[0]['channel']+3)%6
        with self.assertRaisesRegex(ValueError,"Wrong way"):
            self.verify()

    def test_old_path(self):
        # A late exit has no right to trigger a reversal.
        close = next(c for c in self.changes if c['empty'] > c['closed'])
        tr = next(t for t in self.cars if t['channel']==close['from_channel']
                  and t['retire']==close['empty'])
        tr['retire'] = close['opened'] + 1
        with self.assertRaisesRegex(ValueError,"Uncleared"):
            self.verify()

    def test_clearance_short(self):
        self.changes[0]['opened'] -= 1
        with self.assertRaisesRegex(ValueError,"Clearance"):
            self.verify()

    def test_other_track(self):
        self.changes[0]['segment2'] = 65534
        with self.assertRaisesRegex(ValueError,"identity"):
            self.verify()

    def test_stale_counter(self):
        self.votes[9]['n_out'] += 1
        with self.assertRaisesRegex(ValueError,"Decision"):
            self.verify()

    def test_missing_observation(self):
        self.votes.pop(9)
        with self.assertRaisesRegex(ValueError,"Missing decision"):
            self.verify()

    def test_replay_input_mismatch(self):
        releases = sorted((t['trip'],t['direction'],t['request']) for t in self.cars)
        releases[0] = (0,0,100)
        releases[1] = (1,1,100)
        with self.assertRaisesRegex(ValueError,"Unmatched"):
            ga.verify_case(self.key,self.cars,self.changes,self.votes,self.last,((3,1,22),releases))

    def test_peak_meter_and_quiet_direction(self):
        f=ga.proposed
        for rule in ['live','aware']:
            self.assertEqual(f(rule,1024,[12,2],[9,0],64,2,3,1),2)
            self.assertEqual(f(rule,1024,[12,2],[9,0],0,2,3,1),3)
            self.assertEqual(f(rule,1024,[2,12],[0,9],0,2,3,1),1)
            self.assertEqual(f(rule,1024,[12,11],[0,0],0,2,3,1),2)

    def test_reject_sub_length_spacing(self):
        folder = ga.ARCHIVE.parent/'rejected'/'native1'
        spacing=ga.groups(folder/'spacing.csv')
        trips=ga.groups(folder/'trips.csv')
        with self.assertRaisesRegex(ValueError,'physical spacing'):
            ga.verify_spacing(spacing,trips)
        ga.verify_spacing(spacing,trips,True)
        next(iter(spacing.values()))[0]['pair_frames']+=1
        with self.assertRaisesRegex(ValueError,'duration'):
            ga.verify_spacing(spacing,trips,True)
        with self.assertRaisesRegex(ValueError,'Rejected'):
            scores.native(['native1'])

    def test_extra_peak_schedules(self):
        schedule = {key:items for key,config,items in ga.plans.extra_cases('length1')}
        self.assertEqual(len(schedule),72)
        for (seed,scene,rule),trips in schedule.items():
            self.assertEqual(trips,schedule[seed,scene,'fixed'])
            if scene.endswith('144'):
                self.assertEqual(len(trips),352)
                self.assertEqual(trips[:280],schedule[seed,scene[:-3]+'108',rule])
                self.assertEqual(trips[:208],schedule[seed,scene[:-3],rule])


class ConnectedLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import merge
        cls.engine=merge
        cls.key = (601,'peak','clock')
        folder=merge.ARCHIVE/'merge1'
        cls.requests=dict(merge.cases('merge1'))[cls.key]
        cls.ledger=[ga.groups(folder/(f+'.csv'))[cls.key] for f in
                    ('trips','switches','decisions','spacing')]
        cls.end=int(re.search(r'COMPLETE merge frame (\d+)',(folder/'run.txt').read_text()).group(1))

    def setUp(self):
        self.cars,self.events,self.decisions,self.spacing=copy.deepcopy(self.ledger)

    def verify(self):
        return self.engine.check_case(self.key,self.requests,self.cars,self.events,
                                      self.decisions,self.spacing,self.end)

    def test_clean_exit(self):
        self.verify()
        self.assertTrue(any(r['channel']==2 for r in self.cars))

    def test_bad_exit(self):
        next(r for r in self.cars if r['channel']==5)['exit']=65534
        with self.assertRaisesRegex(ValueError,'Common exit'):
            self.verify()

    def test_bad_destination(self):
        next(r for r in self.cars if r['channel']==5)['destination_lane']=0
        with self.assertRaisesRegex(ValueError,'Exit lane'):
            self.verify()

    def test_missing_checker_frame(self):
        self.spacing[0]['pair_frames']-=1
        with self.assertRaisesRegex(ValueError,'distance checks'):
            self.verify()

    def test_close_pass(self):
        self.spacing[0]['overlap_frames']=1
        with self.assertRaisesRegex(ValueError,'Center separation'):
            self.verify()

    def test_wrong_front_gate(self):
        next(r for r in self.cars if r['ahead_cm']>=600)['ahead_cm']=599
        with self.assertRaisesRegex(ValueError,'Entry gap'):
            self.verify()

    def test_feeder_changed(self):
        self.events[-1]['feeder']=65534
        with self.assertRaisesRegex(ValueError,'Reversible strip'):
            self.verify()

    def test_unfinished_clearance(self):
        self.events[-1]['empty']-=1
        with self.assertRaisesRegex(ValueError,'Bad clearance'):
            self.verify()


class LightsLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import lights
        cls.test_module=lights
        folder=lights.ARCHIVE/'lamp'
        cls.key=(781,'on_time','aware')
        cls.bundle=[ga.groups(folder/(f+'.csv'))[cls.key] for f in ('trips','switches','signals')]
        cls.end=int(re.search(r'COMPLETE merge frame (\d+)',(folder/'run.txt').read_text()).group(1))

    def setUp(self):
        self.cars,self.events,sig=copy.deepcopy(self.bundle)
        self.row=sig[0]

    def verify(self):
        self.test_module.check_light(self.key,self.cars,self.events,self.row,self.end)

    def test_valid_light(self):
        self.verify()
        self.assertTrue(any(t['held'] for t in self.cars))

    def test_same_strip_both_ways(self):
        measure=self.test_module.strip_counts
        counts=measure(self.cars,self.events)
        self.assertEqual(counts['reused'],1)
        self.assertEqual(counts['use'],sum(t['channel']==2 for t in self.cars))
        partial=[r for r in self.cars if r['admit']<self.events[-1]['opened']]
        self.assertEqual(measure(partial,self.events)['reused'],0)
        car=next(r for r in self.cars if r['channel']==4)
        car['arm']+=1
        with self.assertRaisesRegex(ValueError,'Different reversible approach'):
            measure(self.cars,self.events)

    def test_wrong_green(self):
        self.row['main_green']+=1
        with self.assertRaisesRegex(ValueError,'timing'):
            self.verify()

    def test_signal_readback(self):
        self.row['readbacks']-=2
        with self.assertRaisesRegex(ValueError,'timing'):
            self.verify()

    def test_lost_signal(self):
        self.row['lost_flag']=1
        with self.assertRaisesRegex(ValueError,'control lost'):
            self.verify()

    def test_wrong_light(self):
        self.row['link2']=65534
        with self.assertRaisesRegex(ValueError,'connector'):
            self.verify()

    def test_early_crossing(self):
        r=next(r for r in self.cars if r['direction']==0)
        r['crossing']=r['approach']
        with self.assertRaisesRegex(ValueError,'Crossing order'):
            self.verify()

    def test_stop_during_green(self):
        r=next(r for r in self.cars if r['held_red']>0)
        r['first_hold']=r['last_hold']=r['crossing']-1
        r['held']=r['held_red']=1
        phase=(r['last_hold']-1)%256
        green=152<=phase<248 if r['direction']==2 else phase<144
        r['held_red']=1 if green else 0
        with self.assertRaisesRegex(ValueError,'Stop color'):
            self.verify()

    def test_external_source_changed(self):
        import reference
        rows=list(ga.plans.read(ga.ROOT/'study/data/speeds.csv'))
        rows[0]['speed_mph']='100'
        with patch.object(ga.plans,'read',return_value=rows):
            with self.assertRaisesRegex(ValueError,'Table 2-5'):
                reference.speeds()

    def test_nested_requests(self):
        from collections import Counter
        for i in range(1,6):
            runs=dict(self.test_module.cases('lights'+str(i)))
            loads=dict(self.test_module.cases('load'+str(i)))
            self.assertEqual((len(runs),len(loads)),(48,48))
            for (seed,scene,policy),middle in runs.items():
                if scene=='balanced' or policy=='fixed3':
                    continue
                small=loads[seed,scene+'_72',policy]
                large=loads[seed,scene+'_144',policy]
                def counts(trips):
                    return Counter((d,t) for _,d,t in trips)
                self.assertFalse(counts(small)-counts(middle))
                self.assertFalse(counts(middle)-counts(large))
                for n,rows in ((72,small),(108,middle),(144,large)):
                    self.assertEqual(rows[:132],middle[:132])
                    self.assertEqual(len(rows),132+2*(n-12))
                    for side,start in enumerate((1280,5888)):
                        start+=1024 if scene=='late' else 0
                        peaks=Counter(d for _,d,t in rows if start<=t<start+3072)
                        self.assertEqual(peaks,Counter({side:n,1-side:12,2:12}))

    def test_phase_boundaries(self):
        for side in (True,False):
            n=0
            for t in range(4*256):
                self.assertEqual(self.test_module.phase_frames(t,side),n)
                n+=int((152<=t%256<248) if side else (t%256<144))


class CityObservation(unittest.TestCase):
    def test_observation_identity(self):
        import watch
        before=(103,4,True,True,24,535,8434)
        after=(15853,4,False,False,24,535,8434)
        pair={4096:{34:before},4104:{34:after}}
        with patch.object(watch,'TIMES',(4096,4104)):
            self.assertEqual(len(watch.transitions(pair)),1)
            pair[4104][34]=(*after[:5],990,8434)
            self.assertEqual(watch.transitions(pair),[])
            pair[4104][34]=before
            self.assertEqual(watch.transitions(pair),[])
            pair[4104]={14:after}
            self.assertEqual(watch.transitions(pair),[])

    def test_city_frame_gap(self):
        import watch
        original=watch.city.read
        def skip_one(path):
            for i,row in enumerate(original(path)):
                if i==124 and path.name=='phases.csv':
                    continue
                yield row
        with patch.object(watch.city,'read',side_effect=skip_one):
            with self.assertRaisesRegex(ValueError,'sampling gap'):
                watch.snapshots(watch.HOME)

    def test_watched_lane_reversed(self):
        import watch
        lanes=list(watch.city.read(watch.HOME/'lanes.csv'))
        wrong=copy.deepcopy(lanes)
        wrong[0]['from_node'],wrong[0]['to_node']=wrong[0]['to_node'],wrong[0]['from_node']
        with patch.object(watch.city,'read',side_effect=(wrong,lanes)):
            with self.assertRaisesRegex(ValueError,'lane map'):
                watch.lane_map(watch.HOME)


class MicroLedger(unittest.TestCase):
    def setUp(self):
        with (scores.OUT/'replay.csv').open(newline='') as f:
            rows = csv.DictReader(f)
            self.base = next(rows)
            self.clock = next(rows)

    def test_valid(self):
        scores.check_row(self.clock,self.base,'clock',3600)

    def test_lost_trip(self):
        self.clock['arrived'] = '1'
        with self.assertRaises(ValueError):
            scores.check_row(self.clock,self.base,'clock',3600)

    def test_altered_demand(self):
        self.clock['demand_sha256']='1'*64
        with self.assertRaises(ValueError):
            scores.check_row(self.clock,self.base,'clock',3600)

    def test_altered_total(self):
        self.clock['total_s']='1000'
        with self.assertRaises(ValueError):
            scores.check_row(self.clock,self.base,'clock',3600)

    def test_early_open(self):
        self.clock['trace']='0>3=3|3600>3645.5=2'
        with self.assertRaises(ValueError):
            scores.check_row(self.clock,self.base,'clock',3600)

    def test_pooled_ratio(self):
        # Equal-weighted percentages would give 25%, the correct pooled result is 5%.
        r=scores.pair([10,90],[5,90],["a","a"])
        self.assertAlmostEqual(r["gain"],5)
        self.assertIsNone(r["lo"])

    def test_zone_totals(self):
        self.assertEqual(len(ga.plans.zone()),720)
        allocated=[ga.plans.allocation(s,d,h,i) for s,d,h,i,o,c in ga.plans.hours(11)]
        self.assertEqual(sum(total for total,bins in allocated),269982)
        self.assertEqual(sum(sum(bins) for total,bins in allocated),275001)
        self.assertTrue(all(len(v)==6 and min(v)>0 for _,v in allocated))

    def test_signal_seed_leakage(self):
        rows=list(ga.plans.read(scores.OUT/'signal-train.csv'))
        scores.signal_check.choose(rows)
        rows[0]['seed']='401'
        with self.assertRaisesRegex(ValueError,'training seeds'):
            scores.signal_check.choose(rows)

    def test_reference_interaction(self):
        import reference
        rows=list(ga.plans.read(reference.FILE))
        rows[0]['arrived']=rows[1]['planned']
        with patch.object(ga.plans,'read',return_value=rows):
            with self.assertRaisesRegex(ValueError,'sequence mismatch'):
                reference.summary()

    def test_wrong_side_wait(self):
        rows=iter(ga.plans.read(scores.OUT/'region.csv'))
        baseline=next(rows)
        rule=next(rows)
        rule['C_entry_s']=str(float(rule['C_entry_s'])+10)
        with self.assertRaisesRegex(ValueError,'Approach delays'):
            scores.check_row(rule,baseline,rule['rule'],1560,True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
