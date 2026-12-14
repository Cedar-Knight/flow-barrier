"""Regression and rejection tests on the actual development city."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check import HERE, check_export
from records import read_vehicles, validate
from roadnet import Graph


class ReadOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=HERE/'data'/'fix'
        cls.g=Graph(cls.path)
        cls.internal=next(n for n,r in cls.g.node_rule.items() if r=='merged')

    def test_split(self):
        h=Graph(self.path,[self.internal])
        self.assertIn(self.internal,h.pin)
        self.assertGreater(len(h.edges),len(self.g.edges))
        self.assertEqual(set(h.lanes),set(self.g.lanes))

    def test_changes_protected(self):
        n=self.internal
        g=Graph(self.path)
        v=g.nodes[n]
        g.nodes[n]=v._replace(lights=1)
        self.assertEqual(g._candidate(n)[0],'signal')
        g.nodes[n]=v._replace(junction=1)
        self.assertEqual(g._candidate(n)[0],'junction_or_end')
        g.nodes[n]=v
        t=g.via[n][0]
        g.via[n][0]=t._replace(kind='Relaxed')
        self.assertEqual(g._candidate(n)[0],'turn_or_exception')
        g.via[n][0]=t
        g.lanes[t.source]=g.lanes[t.source]._replace(speed=31.234)
        self.assertEqual(g._candidate(n)[0],'capacity_or_rule')

    def test_no_duplicate_lane(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            self.g.dump(d)
            check_export(self.g,d)
            rows_file=d/'lane-map.csv'
            clean=rows_file.read_bytes()
            rows_file.write_bytes(clean+clean.splitlines(keepends=True)[1])
            with self.assertRaisesRegex(ValueError,'duplicated'):check_export(self.g,d)

    def test_bad_route(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            self.g.dump(d)
            route=d/'internal.csv'
            route.write_bytes(route.read_bytes().splitlines(keepends=True)[0])
            with self.assertRaisesRegex(ValueError,'transition'):check_export(self.g,d)

    def test_binary_truncation(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/'cars.bin').write_bytes(b'cut')
            with self.assertRaisesRegex(ValueError,'Unfinished'):read_vehicles(d)

    def test_vehicle_gaps(self):
        data=read_vehicles(self.path)
        with self.assertRaisesRegex(ValueError,'Census mismatch'):validate(self.path,data[1:])
        data[0]=data[1]
        with self.assertRaisesRegex(ValueError,'collision'):validate(self.path,data)


if __name__=='__main__':unittest.main(verbosity=2)
