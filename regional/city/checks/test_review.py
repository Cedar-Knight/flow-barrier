"""Exercise the offline player joins without starting the game or opening the films."""
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'view')]
import passage
import storage
import theatre


class ReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames=passage.table(passage.E/'film/railF2/frame_map.csv')
        cls.film=passage.make(cls.frames)

    def test_three_car_time(self):
        data=self.film
        self.assertEqual(data['focus'],657)
        self.assertEqual(data['counts'],[98,94,88])
        self.assertEqual(data['active']['657'],[39984,165.2,159.2,146.2])
        self.assertEqual(sum(sum(x is not None for x in row[1:]) for row in data['active'].values()),747)

    def test_keep_missing_observations_blank(self):
        rows=self.film['active']
        self.assertNotIn('520',rows)
        self.assertEqual(rows['521'],[39576,5.2,None,None])
        self.assertNotIn('809',rows)
        for n,(tick,*_) in rows.items():
            delay=float(self.frames[int(n)]['tick'])-tick
            self.assertTrue(0<=delay<8)

    def test_frame_moved_inside_sampling_slot(self):
        frames=self.frames.copy()
        frames[657]=dict(frames[657],tick='39986.9')
        with self.assertRaisesRegex(ValueError,'clock mismatch'):
            passage.make(frames)

    def test_deleted_frame(self):
        with self.assertRaises(ValueError):
            passage.make(self.frames[:-1])

    def test_wrong_open_state(self):
        frames=self.frames.copy()
        frames[657]=dict(frames[657],state='0')
        with self.assertRaisesRegex(ValueError,'outside open'):
            passage.make(frames)

    def test_witness_tampering(self):
        road=passage.E/'street/railF2'
        record=passage.table(road/'linked_witness.csv')[0]
        positions={(q['vehicle'],int(q['t'])):q for q in passage.table(road/'linked_paths.csv')}
        legs={'35778':(0,(-738.9864,-315.8123),86.0079,0,'39395')}
        self.assertEqual(len(passage.match(legs,[record],positions)),1)
        for changes in (dict(lane_id='1'),dict(distance='-1'),dict(distance='nan'),dict(path='0'),
                        dict(slot='8'),dict(x='101.7')):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                passage.match(legs,[dict(record,**changes)],positions)
        self.assertFalse(passage.match(legs,[dict(record,distance='1.36')],positions))
        self.assertFalse(passage.match(legs,[dict(record,assigned='0')],positions))
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            passage.match(legs,[record,record],positions)

    def test_pooled_comparison(self):
        folder=passage.E/'view/cycle01'
        stages=passage.table(folder/'mapping.csv')
        windows=theatre.comparison(folder,stages)
        self.assertEqual(len(windows),256)
        self.assertEqual(windows[0][:2],[1,256])
        self.assertEqual(windows[-2][:2],[32513,32768])
        self.assertEqual(windows[-1][:2],[1,32768])
        a,b=windows[-1][2:]
        for i,difference in enumerate([.733,8.052]):
            self.assertEqual(round(100*(b[i][1]/b[i][0]-a[i][1]/a[i][0]),3),difference)
        for _,_,before,after in windows:
            for _,road,x,y in (before,after):
                self.assertEqual(road,tuple(m+n for m,n in zip(x,y)))
        stages[51]['end']='32768'
        with self.assertRaisesRegex(ValueError,'Window drift'):
            theatre.comparison(folder,stages)

    def test_compression_scope(self):
        for mode,rel in [('View','view.rgb'),('Street','cars.bin'),('Camera','truth-4/atlas.raw')]:
            self.assertTrue(storage.eligible(mode,Path(rel)))
        for mode,rel in [('View','save.crp'),('Street','view.rgb'),('Street','../cars.bin'),
                         ('Camera','truth-5/id.raw'),('Camera','truth-1/nested/id.raw'),
                         ('Camera','truth-3/other.raw'),('Base','survey.log'),('Unknown','cars.bin')]:
            self.assertFalse(storage.eligible(mode,Path(rel)))


if __name__=='__main__':unittest.main()
