"""Adversarial fixtures for existing signal takeover and paired-arm calendars."""
from test_guard import Temp,write,mutate
from phases import validate_phases
from windows import calendar,periods
from audit import rows
import shutil

class Heads(Temp):
    def make(self,side):
        for name,contents in [
          ('signals','one-approach-at-a-time'),('survey','fixture\n1800'),('street','101 102\n10 15 20')]:
            (self.f/(name+'.txt')).write_text(contents+'\n')
        self.initial=self.f/'nodes.csv'
        self.after=self.f/'nodes-end.csv'
        nodes=[10,20]
        table=[dict(node=n,lights=int(k==side),junction=1) for k,n in enumerate(nodes)]
        write(self.initial,table)
        write(self.after,table)
        self.journal=self.f/'junctions.csv'
        arms=[[103,104,101],[102,105,106]][side]
        n=nodes[side]
        (self.f/'survey.log').write_text(
            f'Unsignalised end untouched {nodes[1-side]}\nManual signal {n} arms=3 at=256\nReleased manual signal {n}\n')
        write(self.f/'segments.csv',[dict(segment=a,a=b,b=c) for a,b,c in [
            (101,10,15),(102,15,20),(103,10,30),(104,10,40),(105,20,50),(106,20,60)]])
        ledger=[]
        for t in range(256,1801,8):
            relative=(t-256)%1504
            go=0
            for a,start in zip(arms,[96,512,928]):
                if start<=relative<start+320:go=a
            for i,s in enumerate(arms):
                ledger.append(dict(tick=t,node=n,side=side,approach=101+side,arm=s,order=i,degree=3,cycle=1504,
                    permitted=go,vehicles=int(s==go),pedestrians=int(relative>=1344),heads=1,changed=0))
        write(self.journal,ledger)
    def test_control_only_signalised_end(self):
        for side in (0,1):
            with self.subTest(side=side):
                self.make(side)
                one,=validate_phases(self.f)
                self.assertEqual((one['node'],one['complete_cycles'],one['walk_phase_samples']),(10+side*10,1,20))
                self.assertEqual(one['through_approach_greens'],40)
    def test_same_physical_schedule_when_reversed(self):
        self.make(0)
        (self.f/'street.txt').write_text('102 101\n20 15 10\n')
        (self.f/'reverse.txt').write_text('reverse-chain\n')
        mutate(self.journal,lambda r:True,side=1)
        row,=validate_phases(self.f)
        self.assertEqual((row['node'],row['through_approach_greens']),(10,40))
        (self.f/'reverse.txt').unlink()
        with self.assertRaises(ValueError):validate_phases(self.f)
    def test_oncoming_green(self):
        self.make(1)
        mutate(self.journal,lambda r:r['tick']=='352' and r['arm']=='105',vehicles=1)
        with self.assertRaisesRegex(ValueError,'Signal conflict'):validate_phases(self.f)
    def test_pedestrian_conflict(self):
        self.make(0)
        mutate(self.journal,lambda r:r['tick']=='1600',vehicles=1)
        with self.assertRaisesRegex(ValueError,'Signal conflict'):validate_phases(self.f)
    def test_unexpected_intervention(self):
        self.make(1)
        mutate(self.journal,lambda r:r['tick']=='256',side=0,node=10)
        with self.assertRaisesRegex(ValueError,'Signal scope'):validate_phases(self.f)
    def test_missing_head(self):
        self.make(0)
        write(self.journal,list(rows(self.journal))[1:])
        with self.assertRaisesRegex(ValueError,'Missing signal'):validate_phases(self.f)
    def test_left_signal_behind(self):
        self.make(1)
        mutate(self.after,lambda r:r['node']=='10',lights=1)
        with self.assertRaisesRegex(ValueError,'Changed endpoint'):validate_phases(self.f)
    def test_no_signal_built(self):
        self.make(1)
        mutate(self.initial,lambda r:True,lights=0)
        with self.assertRaisesRegex(ValueError,'Original signals'):validate_phases(self.f)
    def test_nominal_slots(self):
        spans=periods(dict(request=128,opened=256,hold=128,restored=512,frames=768))
        self.assertEqual([(p,q) for _,p,q in spans],[(0,128),(128,256),(256,384),(384,512),(512,768),(0,768)])
    def test_daylight(self):
        other=self.f/'other'
        other.mkdir()
        write(self.f/'cost.csv',[dict(tick=t,day_frame=t,game_frame=t+2,night=0,rain=0,fog=0,
          cloud=0.2,game_time='2026-12-15T07:00:00') for t in (0,128)])
        shutil.copyfile(self.f/'cost.csv',other/'cost.csv')
        self.assertEqual(calendar(self.f,other)['checkpoints'],2)
        mutate(other/'cost.csv',lambda r:r['tick']=='128',day_frame=129)
        with self.assertRaisesRegex(ValueError,'Clock mismatch'):calendar(self.f,other)
