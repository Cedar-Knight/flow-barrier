"""Negative checks for hidden input, invalid signals and unverifiable trip ledgers."""
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
import os
import unittest
import numpy as np

from audit import gates,trips,selected,replay
from messages import Local
from corridor import HERE
from records import rows,digest
from pipeline import Pipe,Readout
from placement import order,measure


class Sensors(unittest.TestCase):
    def test_conservation_and_side(self):
        p=Pipe(60,30.,60,10,10,False,0)
        self.assertEqual(p.push(Readout(9,1,1,5,0,3,1))[0],6)
        self.assertEqual(p.push(Readout(2,0,1,1,0,0,3))[0],4)
        self.assertEqual(p.push(Readout(0,0,1,7,0,0,0))[0],0)

    def test_no_unique_outflow(self):
        a=Pipe(60,120,40,8,8,False,0)
        b=Pipe(60,120,40,8,8,False,0)
        x,e1=a.push(Readout(7,4,1,4))
        y,e2=b.push(Readout(7,4,1,0))
        self.assertEqual(e1,e2)
        self.assertEqual(y-x,4)

    def test_measure_is_sparse(self):
        x=np.array([1,2,3,4,5,6],float)
        weight=np.ones_like(x)*11
        selected=set(order(x,weight)[:3])
        seen=set()
        def read(k):
            seen.add(k)
            return np.array([5.,4.,2.])
        result=measure(x,weight,list(selected),read)
        self.assertEqual(seen,selected)
        np.testing.assert_allclose(result,[30.,24.,12.])


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=Path(os.environ.get('TIDAL_DEV_RESULT',HERE.parent/'build/regional/dev8'))/'fix'
        cls.schedule=Path(os.environ.get('TIDAL_DEV_DEMAND',HERE.parent/'build/regional/dev'))/'fix'
        cls.tag='commute-101'
        cls.rule='topo2'
        cls.r=next(a for a in rows(cls.folder/'runs.csv') if a['case']==cls.tag and a['policy']==cls.rule)
        cls.c=next(a for a in rows(cls.schedule/'cases.csv') if a['case']==cls.tag)
        cls.events=[a for a in rows(cls.folder/'changes.csv') if a['case']==cls.tag and a['policy']==cls.rule]
        cls.book=cls.folder/(cls.tag+'.'+cls.rule+'.bin.gz')
        cls.demand=np.loadtxt(cls.schedule/(cls.tag+'.txt'),dtype=np.int32,delimiter=',')
        p=HERE/'inputs/fix'
        cls.net=json.loads((p/'layout.json').read_text())
        cls.cells={int(r['id']):r for r in rows(p/'cells.csv')}
        cls.nominal=np.array([sum(int(cls.cells[int(q)]['travel_s']) for q in r['cells'].split())
                              for r in rows(p/'routes.csv')])

    def test_valid_trace(self):
        gates(self.r,self.events)
        trips(self.r,self.c,self.book,self.demand,self.nominal)
        self.assertEqual(set(selected(self.net,self.c,self.rule)),{5,8})

    def test_nonempty(self):
        seq=[dict(x) for x in self.events]
        next(a for a in seq if a['phase']=='move')['occupied']='1'
        with self.assertRaises(ValueError):gates(self.r,seq)

    def test_unverified_reopening(self):
        seq=[x for x in self.events if x['phase']!='check']
        with self.assertRaises(ValueError):gates(self.r,seq)

    def test_incomplete_restore(self):
        with self.assertRaises(ValueError):gates(self.r,self.events[:-1])

    def test_fabricated_saving(self):
        altered=dict(self.r,waiting=str(int(self.r['waiting'])-1))
        with self.assertRaisesRegex(ValueError,'Trip mismatch'):
            trips(altered,self.c,self.book,self.demand,self.nominal)

    def test_deleted_trip(self):
        with TemporaryDirectory() as tmp:
            q=Path(tmp)/'cut.gz'
            q.write_bytes(gzip.compress(gzip.decompress(self.book.read_bytes())[:-9]))
            with self.assertRaisesRegex(ValueError,'Trip header'):
                trips(dict(self.r,trip_sha=digest(q)),self.c,q,self.demand,self.nominal)

    def test_extra_site(self):
        with TemporaryDirectory() as tmp,Local() as server:
            q=Path(tmp)
            for k in ('observations','decisions'):
                n=self.tag+'.'+self.rule+'.'+k+'.csv'
                data=(self.folder/n).read_bytes()
                if k=='observations':data+=b'15,3,1,0,0,1,0,0\n'
                (q/n).write_bytes(data)
            with self.assertRaisesRegex(ValueError,'Unselected'):
                replay(q,self.r,self.c,self.net,server,self.cells)


if __name__=='__main__':unittest.main(verbosity=2)
