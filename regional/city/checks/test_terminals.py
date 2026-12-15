from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from prove import check
from terminals import replay

class CurbScreen(unittest.TestCase):
    def setUp(self):
        self.logs=[dict(tick=1,state=1,returning=0,before=45,after=45,due=1,scan=1,units=20,pending=1),
                   dict(tick=2,state=2,returning=1,before=416,after=416,due=0,scan=1,units=50,pending=3)]
        self.scans=[dict(tick=1,state=1,returning=0,step=45,units=20,path_pending=0,screen=1,terminals=1,blocked=1),
                    dict(tick=2,state=2,returning=1,step=416,units=50,path_pending=2,screen=1,terminals=1,blocked=1)]
        self.ends=[dict(tick=t,unit=311,index=4,count=5,next=0,segment=2739,slot=5,offset=74) for t in (1,2)]

    def test_log_keys_independent_of_survey_files(self):
        import re
        root=Path(__file__).resolve().parents[2]
        names={}
        # Earlier exports already reserve terminals.csv for a vehicle lifetime.
        for module in ('probe','city','vision/game','show/src'):
            for file in (root/module).rglob('*.cs'):
                for key in re.findall(r'\bOpen\("([\w-]+)"\)',file.read_text(encoding='utf8')):
                    self.assertNotIn(key,names,(key,file,names.get(key)))
                    names[key]=file
        self.assertTrue({'terminals','curb-ends','curb-screen'}<=names.keys())

    def test_both_directions(self):
        q=replay(self.logs,self.scans,self.ends)
        self.assertEqual(q['blocked'],[1,1])
        self.assertEqual(q['stopped_when_due'],[1])

    def test_nonterminal_or_other_road(self):
        for bad in (dict(slot=7),dict(next=12),dict(segment=16519),dict(index=0),dict(unit=0)):
            with self.assertRaises(ValueError):
                replay(self.logs,self.scans,[dict(self.ends[0],**bad),self.ends[1]])

    def test_missing_or_unenforced(self):
        with self.assertRaises(ValueError):replay(self.logs,self.scans,self.ends[:1])
        with self.assertRaises(ValueError):replay(self.logs,self.scans[:-1],self.ends)
        with self.assertRaises(ValueError):replay(self.logs,self.scans,self.ends+self.ends)
        for bad in (dict(pending=0),dict(after=44),dict(state=2)):
            with self.assertRaises(ValueError):
                replay([dict(self.logs[0],**bad),self.logs[1]],self.scans,self.ends)
