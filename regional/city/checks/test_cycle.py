"""Reject clocks, crops and colors that could create a false before/after."""
from pathlib import Path
import struct
import bisect
import unittest
import cycle_ledger as ledger


class Timeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Compose a fixture from static camera poses and the immutable map
        # inputs. Never treated as a recording.
        view=Path(__file__).resolve().parents[1]/'evidence/view'
        cls.home=view/'long04-shadow05'
        cameras=ledger.table(view/'whole02/images.csv')
        credits=ledger.table(cls.home/'link_counts.csv')
        windows=ledger.table(cls.home/'timeline.csv')
        data=list(struct.iter_unpack('<1222h',(cls.home/'overlay.bin').read_bytes()))
        cls.seq=[]
        for block in range(4):
            detail,side=divmod(block,2)
            for j in range(256):
                i=256*block+j
                r=dict(cameras[3*detail+side],image=str(i),unity=str(2000+2*i),overlay_frame=str(2000+2*i),
                       rect_x='0',rect_y='.105',rect_w='1',rect_h='.895',pooled=str(int(j==255)))
                if j==255:
                    colors=[int(d['color']) for d in credits[side*1222:(side+1)*1222]]
                else:
                    k=j+side*255
                    colors=data[k]
                    d=windows[k]
                    r.update(tick=d['t'],source_frame=d['frame'],observed=d['colored'])
                phase=bisect.bisect_left([2048,4608,17344,24000,28640,29248],int(r['tick']))
                r.update(phase='全程' if j==255 else ledger.HUD[phase] if side else '未借道  2 + 2',
                         paint32=str(ledger.signature(colors)))
                cls.seq.append(r)

    def test_coverage(self):
        mapping,proof=ledger.rebuild(self.home,self.seq)
        self.assertEqual(proof['link_values'],1251328)
        self.assertEqual(mapping[0][5:7],[1,256])
        self.assertEqual(mapping[-2][5:7],[32513,32768])
        self.assertEqual(mapping[-1][5:7],[1,32768])
        frames=[]
        for row in mapping:
            for start,count in (row[-4:-2],row[-2:]):
                if start!='':frames.extend(range(start,start+count))
        self.assertEqual(sorted(frames),list(range(1500)))
        states={row[6]:row[8] for row in mapping[:-1]}
        self.assertEqual([states[t] for t in (2048,4608,4736,17408,24064,28672,29312)],
                         ['base','request','drain','borrow','no_bookings','return','restored'])

    def wrong(self,**change):
        seq=self.seq.copy()
        seq[773]=dict(seq[773],**change)
        with self.assertRaises(ValueError):ledger.rebuild(self.home,seq)

    def test_clock(self):
        self.wrong(source_frame='731102',tick='257')
        self.wrong(pooled='1')
        self.wrong(phase='全程')
        self.wrong(overlay_frame='35')

    def test_palette(self):
        self.assertNotEqual(ledger.signature([-1,0,2]),ledger.signature([0,-1,2]))
        self.assertEqual(ledger.signature([-1]),ledger.signature([65535]))
        self.wrong(paint32=self.seq[772]['paint32'])

    def test_camera(self):
        self.wrong(x='-556')
        self.wrong(x0='.190')
        self.wrong(rect_y='0')
        self.wrong(background_frame='150')
