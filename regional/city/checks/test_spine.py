import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
import articulated as rail

class RailProof(unittest.TestCase):
    @staticmethod
    def records():
        state=0;since=0;arm=False;back=False;pose=0
        ledger=[];protected={};scheduled={};events={}
        # Two 416 tick dwells, two full strokes, 128 tick end stops.
        gates={
            32:('WITHDRAW',1),96:('CLEAR_WAIT',1),928:('INVERT_CLOSED',2),
            1056:('OPEN',3),1152:('RETURN_WITHDRAW',2),1216:('CLEAR_WAIT',2),
            2048:('INVERT_CLOSED',1),2176:('RESTORED',0)}
        for tick in range(1,2209):
            move=513<=tick<=928 or 1633<=tick<=2048
            scan=move or tick%32==0
            new=pose+(-1 if back else 1)*move
            r=dict.fromkeys(rail.LABELS,0)
            r.update(tick=tick,state=state,returning=int(back),armed=int(arm),entered=since,before=pose,
                after=new,due=int(move),scan=int(scan),signal=1,units=9000*scan)
            pose=new
            ledger.append(r)
            if state in (1,2):protected[tick]=r.copy()
            if tick%32==0:scheduled[tick]=dict(**r,available=1)
            if tick in gates:
                action,future=gates[tick]
                events[tick]=[dict(action=action,old=state,new=future)]
                state=future;since=tick
                if action=='CLEAR_WAIT':arm=True
                if action in ('RESTORED','OPEN'):arm=False
                if action=='RETURN_WITHDRAW':back=True
        return ledger,protected,scheduled,events

    def test_centre_stroke(self):
        q=np.arange(417)[:,None]/416
        s=1-np.abs(np.linspace(-1,1,137))
        def curve(t):
            x=np.clip(t,0,1)
            return 6*x**5-15*x**4+10*x**3
        z=6*(.92*curve((q-.585*(s+s*s-s**3))/.415)+.08*curve(q))
        x=np.column_stack([np.zeros(417),np.sqrt(4-np.diff(z,axis=1)**2).cumsum(axis=1)])
        x-=x[:,68:69].copy()
        chain=np.stack([x-575,np.full_like(x,286),z-320.3123],axis=2)
        links=[dict(segment=j,slot=7,positive=0,ax=-657+82*i,bx=-739+82*i,az=-315.8123,bz=-315.8123)
               for i,j in enumerate((35778,5620,35006,2739))]
        self.assertEqual(rail.geometry(chain,links,6)['shift_m'],6)
        with self.assertRaises(ValueError):rail.geometry(chain,links,5)
        with self.assertRaises(ValueError):rail.geometry(chain,links,6,True)
        home=.60*np.sin(np.pi*np.linspace(-136,136,137)/42)**2
        arc=home+(1-home/6)*z
        bends=np.column_stack([np.zeros(417),np.sqrt(4-np.diff(arc,axis=1)**2).cumsum(axis=1)])
        bends-=bends[:,[68]].copy()
        curved=np.stack([bends-575,chain[:,:,1],arc-320.3123],axis=2)
        self.assertLess(rail.geometry(curved,links,6,True)['max_articulation_deg'],10)
        with self.assertRaises(ValueError):rail.geometry(curved,links,6)
        r=np.random.default_rng(100)
        where=r.uniform(-140,140,size=1024)
        along=r.uniform(.2,7,size=len(where))
        side=r.uniform(-6,6,size=len(where))
        size=r.uniform(.01,4,size=len(where))
        estimate=rail.arc_margin(where,side,along,size,bends[0],arc[0])
        for j,(q,d) in enumerate(zip(where,along)):
            tags=set()
            for k in range(136):
                if bends[0,k]<=q+d+.12 and bends[0,k+1]>=q-d-.12:tags.update((k,k+1))
            picked=home[list(tags or {0 if q<0 else 136})]
            self.assertAlmostEqual(estimate[j],max(picked.min()-side[j],side[j]-picked.max())-size[j]-.12)

    def test_opposite_stroke(self):
        # Solve the nominal flat 5 m configuration independently, then rotate.
        base=np.linspace(-1,1,137)
        q=np.arange(417)[:,None]/416
        s=1-np.abs(base)
        delay=.585*(s+s*s-s**3)
        def curve(t):
            x=np.maximum(0,np.minimum(1,t))
            return 6*x**5-15*x**4+10*x**3
        z=5*(.92*curve((q-delay)/.415)+.08*curve(q))
        dx=np.sqrt(4-np.diff(z,axis=1)**2)
        x=np.column_stack([np.zeros(417),dx.cumsum(axis=1)])
        x-=x[:,68:69].copy()
        nominal=np.stack([x-575,np.full_like(x,286),z-319.3123],axis=2)
        mirrored=nominal*[-1,1,-1]+[-1150,0,-640.6246]
        links=[dict(segment=j,slot=6,positive=1,ax=-411-82*i,bx=-493-82*i,az=-324.8123,bz=-324.8123)
               for i,j in enumerate((2739,35006,5620,35778))]
        result=rail.geometry(mirrored,links,5)
        self.assertEqual(result['apron_m'],28)
        with self.assertRaises(ValueError):rail.geometry(nominal,links,5)
        with self.assertRaises(ValueError):rail.geometry(mirrored,links,4)
        log=[dict(before=208,boxes=1,contacts=0,swept_live=0,swept_parked=0)]
        use=(abs(x[208])<=2.1)
        gap=7-z[208,use].max()-1-.12
        sample=np.array([[1,12,208,0,7,1,1,gap]])
        self.assertEqual(rail.exposure(sample,log,mirrored,shift=5)['boxes'],1)

    def test_stroke(self):
        result=rail.timing(*self.records())
        self.assertEqual([result['on_ticks'],result['extra_path_scans']],[832,806])
        self.assertEqual(result['spans'],[[513,928,0,416],[1633,2048,416,0]])

    def test_bad_step(self):
        for key in ('physical','parked','current','reservations','unknown','pending','signal','scan','contacts','due','after','armed','entered'):
            data=self.records()
            a=data[0][524];a[key]=int(not a[key]);data[1][525][key]=a[key]
            with self.subTest(reason=key),self.assertRaises(ValueError):rail.timing(*data)

    def test_early_or_missing_movement(self):
        for k,v in [(309,1),(513,0),(929,415),(1203,0),(2081,1)]:
            data=self.records()
            data[0][k-1]['after']=v
            with self.assertRaises(ValueError):rail.timing(*data)
        ledger,*context=self.records()
        with self.assertRaises(ValueError):rail.timing(ledger[1:],*context)

    def test_inset_end_stop_and_width(self):
        log=[dict(before=416,boxes=2,contacts=1,swept_live=1,swept_parked=0)]
        samples=np.array([[1,101,416,0,4.75,3,.25,-.12],[1,-9,416,6,9.1,3,.4,3.58]])
        r=rail.exposure(samples,log,None,shift=5)
        self.assertEqual((r['contacts'],r['closest_vehicle']),(1,101))
        for shift in (4,6):
            with self.assertRaises(ValueError):rail.exposure(samples,log,None,shift=shift)

    def test_profile_marks(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'rail.txt').write_text('centre-v3')
            with self.assertRaises(ValueError):rail.profile(Path(d))
            (Path(d)/'end-guard.txt').write_text('terminal-v1')
            for item,width in [('bow-v4',6),('centre-v3',6),('inset-v2',5),('surveyed-v1',4),('v3',None)]:
                (Path(d)/'rail.txt').write_text(item)
                if width:self.assertEqual(rail.profile(Path(d)),width)
                else:
                    with self.assertRaises(ValueError):rail.profile(Path(d))

    def test_cars_and_parked(self):
        log=[dict(before=0,boxes=2,contacts=1,swept_live=1,swept_parked=1)]
        samples=np.array([[1,101,0,0,1.5,3,1,.38],[1,-9,0,6,-1,3,1,-.12]])
        self.assertEqual(rail.exposure(samples,log,None)['closest_vehicle'],-9)
        for a,b in ((0,.1),(1,0),(2,1),(7,.5)):
            copy=samples.copy()
            copy[0,a]=b
            with self.assertRaises(ValueError):rail.exposure(copy,log,None)
