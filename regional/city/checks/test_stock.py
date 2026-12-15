import unittest
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/k) for k in ('road','.')]
import stock

class ParkedStock(unittest.TestCase):
    def setUp(self):
        self.actions=[];self.rows=[]
        for j,(a,b) in enumerate(zip([0,1,2,3,2,1],[1,2,3,2,1,0])):
            t=1024*(j+1)
            self.actions.append(dict(tick=t,old=a,new=b,action='change'))
            for k in [0,1,32]:
                for number in [25,33,0]:
                    self.rows.append(dict(tick=t+k,state=a if k==0 else b,offset=k,
                       id=number,model=99,owner=number+13,x=-571,y=284,z=-304,count=0 if number else 2))
    def test_same(self):
        proof,changes=stock.evaluate(self.actions,self.rows)
        self.assertEqual((proof['baseline_observations'],len(changes),proof['verified']),(12,12,True))
    def test_reused_slot(self):
        self.rows[3]['owner']=44
        proof,_=stock.evaluate(self.actions,self.rows)
        self.assertEqual((proof['verified'],proof['lost_next_tick'],proof['added_next_tick']),(False,1,1))
    def test_changed(self):
        self.rows[4]['x']+=1
        self.assertFalse(stock.evaluate(self.actions,self.rows)[0]['verified'])
    def test_delayed(self):
        self.rows[7]['x']+=1
        proof,changes=stock.evaluate(self.actions,self.rows)
        self.assertTrue(proof['verified'])
        self.assertEqual(changes[1]['moved_10cm'],1)
    def test_cancel(self):
        self.assertFalse(stock.evaluate(self.actions[:2],self.rows[:18])[0]['verified'])
    def test_missing(self):
        with self.assertRaises(ValueError):stock.evaluate(self.actions,self.rows[:-1])
    def test_duplicate(self):
        self.rows[4]['id']=25
        with self.assertRaises(ValueError):stock.evaluate(self.actions,self.rows)
