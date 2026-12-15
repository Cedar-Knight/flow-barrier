from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import film_clock as clock

class FilmClock(unittest.TestCase):
    def setUp(self):
        self.track=[dict(tick=32,before=0,after=1),dict(tick=33,before=1,after=2),
                    dict(tick=59,before=2,after=1)]
        self.a=clock.series(self.track,64)
        self.frame=dict(frame=0,time=32.25,reference=32.25,completed=33,
                        read_at=32,newest=33,clock=35,stroke='MOVE',pose=1.25)

    def test_interval(self):
        self.assertEqual(self.a,[0]*32+[1]+[2]*26+[1]*6)
        self.assertTrue(clock.compare([self.frame],self.a)['passed'])
        for faulty in ([self.track[0]]*2,self.track[1:],self.track+[dict(tick=61,before=1,after=3)]):
            with self.assertRaises(ValueError):clock.series(faulty,64)

    def test_clamped(self):
        timed=dict(self.frame,time=32,reference=35.25,completed=32,newest=32,pose=1)
        q=clock.compare([timed],self.a)
        self.assertEqual((q['passed'],q['limited_frames'],q['max_limit_ticks']),(True,1,3.25))
        old={k:v for k,v in timed.items() if k not in ('reference','completed')}
        q=clock.compare([dict(old,time=32.25)],self.a)
        self.assertFalse(q['passed'])
        self.assertEqual((q['peak_error_steps'],q['display_ahead'],q['latest_mismatch']),(.25,1,0))
        self.assertFalse(clock.compare([dict(timed,read_at=0)],self.a)['passed'])

    def test_refusal(self):
        for edit in (dict(newest=31),dict(completed=36),dict(time=31),dict(reference='nan'),
                     dict(pose=417),dict(completed=''),dict(clock=26),dict(frame=2)):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                clock.compare([dict(self.frame,**edit)],self.a)
        with self.assertRaises(ValueError):clock.compare([self.frame,dict(self.frame,frame=1)],self.a)
