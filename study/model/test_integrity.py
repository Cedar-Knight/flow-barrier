"""Fault injection on copies of archived measurements. No game or simulator required."""
import copy
import csv
from pathlib import Path
import re
import unittest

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
