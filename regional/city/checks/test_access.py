import csv
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import io
import shutil
from access_ledger import describe,gate_counts,table,windows
from incident_ledger import verify_incident


class AccessExamples(unittest.TestCase):
    def setUp(self):
        work=TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.temp=Path(work.name)
        self.src=Path(__file__).resolve().parents[1]/'evidence/street/railF3'

    def part(self,leaf):
        shutil.copyfile(self.src/leaf,self.temp/leaf)

    def write(self,leaf,data):
        with (self.temp/leaf).open('w',newline='') as f:
            export=csv.DictWriter(f,fieldnames=list(data[0]))
            export.writeheader()
            export.writerows(data)

    def test_incident_missing_synchronization(self):
        for f in ('departure_body.csv','departure_samples.csv','departure_case.json','rail.json',
                  'audit.json','rail_contacts.csv','vehicles.csv'):self.part(f)
        with redirect_stdout(io.StringIO()):verify_incident(self.temp)
        f='departure_samples.csv'
        history=table(self.temp/f)
        next(r for r in history if r['t']=='44048')['z10']='-2600'
        self.write(f,history)
        root=self.temp/'departure_case.json'
        s=json.loads(root.read_bytes())
        s[f]=sha256((self.temp/f).read_bytes()).hexdigest()
        root.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError,'position streams'):verify_incident(self.temp)

    def test_access_scope(self):
        for f in ['arrivals.csv','actions.csv']:self.part(f)
        data=table(self.temp/'arrivals.csv')
        self.assertEqual(gate_counts(self.temp),(2936,None))
        data[18]['ok']='0'
        self.write('arrivals.csv',data)
        with self.assertRaisesRegex(ValueError,'Curb readback'):gate_counts(self.temp)

    def test_mutually_exclusive_clocks(self):
        log=[dict(tick=32*(i+1),pending=i//2,reservations=i%2,physical=0,parked=0,current=0,unknown=0,
                  available=1) for i in range(4)]
        ends=[dict(tick=r['tick'],path_pending=0,terminals=r['pending']) for r in log]
        self.assertEqual(windows(log,ends,0,128),dict(polls=4,curb_without_other_lane_veto=1,
                         neither=1,route_only=1,curb_only=1,both=1))
        log[2]['physical']=1
        self.assertEqual(windows(log,ends,0,128)['curb_without_other_lane_veto'],0)
        with self.assertRaises(ValueError):windows(log,ends[:-1],0,128)
        with self.assertRaises(ValueError):windows(log[:-1],ends,0,128)
        log[2]['pending']=0
        with self.assertRaises(ValueError):windows(log,ends,0,128)

    def test_prior_donor(self):
        v=describe(self.src)
        self.assertEqual(v['earlier_donor'],[9619,9698])
        self.assertEqual(v['earlier_donor'],v['went_west_outside'])
        self.assertEqual(v['outside_on_first'],[5093,9698])
