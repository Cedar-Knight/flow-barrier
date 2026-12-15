"""Failure-injection fixtures. These are tests, never evidence for a game run."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'road'))
import prove
import spacing
from audit import rows,sound

def write(file,records):
    with file.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(records)

def mutate(file,test,**changes):
    data=list(rows(file))
    targets=[q for q in data if test(q)]
    if not targets:raise AssertionError('Fixture missed target')
    for row in targets:row.update(changes)
    write(file,data)

def fixture(folder):
    (folder/'survey.txt').write_text('fixture\n2048\n')
    (folder/'street.txt').write_text('101 102\n1 2 3\n256\n256\n128\n')
    schedule={
        256:[('WITHDRAW',1),('DROP',1)],
        288:[('NO_SIGNAL',1)],320:[('NO_SIGNAL',1)],352:[('NO_SIGNAL',1)],
        416:[('CLEAR_WAIT',1)],832:[('INVERT_CLOSED',2)],960:[('OPEN',3)],
        1216:[('RETURN_WITHDRAW',2)],1280:[('CLEAR_WAIT',2)],
        1696:[('INVERT_CLOSED',1)],1824:[('RESTORED',0)]}
    checks=[];protected=[];events=[]
    state=0;streak=0
    for t in range(1,2049):
        status=dict(tick=t,physical=0,parked=0,current=0,unknown=0,pending=0,reservations=0)
        enabled=int(not 256<t<384)
        screen=dict(**status,state=state,returning=int(t>1216))
        if state in [1,2]:
            protected.append(dict(**screen,signal=enabled,armed=int(416<t<=960 or 1280<t<=1824),scan=int(t%32==0)))
        if t%32==0:
            streak=streak+1 if state in (1,2) and enabled else 0
            checks.append(dict(**screen,available=enabled,units=10,disputed_positions=0,consecutive=streak))
        for msg,target in schedule.get(t,[]):
            events.append(dict(**status,action=msg,old=state,new=target,consecutive=streak))
            if state!=target:streak=0
            state=target
    for label,records in [('checks',checks),('protection',protected),('actions',events)]:
        write(folder/(label+'.csv'),records)

class Temp(unittest.TestCase):
    def setUp(self):
        home=TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.f=Path(home.name)

class Sequence(Temp):
    def setUp(self):
        super().setUp()
        fixture(self.f)
    def test_positive(self):
        x=prove.safety(self.f)
        self.assertEqual((x['opened'],x['restored'],x['missing_signal_ticks']),(960,1824,127))

    def arm_gaps(self):
        (self.f/'gap.txt').write_text('empty-return\n')
        (self.f/'street.txt').write_text('101 102\n1 2 3\n224\n192\n128\n')
        actions=list(rows(self.f/'actions.csv'))
        for action,t,state in [('ASK',224,'0'),('ASK_RETURN',1152,'3')]:
            actions.append(dict(actions[0],tick=str(t),action=action,old=state,new=state,
                                reservations='1' if state=='3' else '0'))
        write(self.f/'actions.csv',sorted(actions,key=lambda r:int(r['tick'])))
        mutate(self.f/'checks.csv',lambda r:r['tick']=='1152',reservations=1)
    def test_waits_for_final_booking(self):
        self.arm_gaps()
        result=prove.safety(self.f)
        self.assertEqual((result['scheduled'],result['request'],result['minimum_hold'],result['hold'],
            result['return_wait_ticks']),(224,256,192,256,64))
    def test_no_live_withdrawal(self):
        self.arm_gaps()
        mutate(self.f/'checks.csv',lambda r:r['tick']=='256',current=1)
        with self.assertRaises(ValueError):prove.safety(self.f)
    def test_no_outstanding_booking_on_return(self):
        self.arm_gaps()
        mutate(self.f/'checks.csv',lambda r:r['tick']=='1184',reservations=1)
        with self.assertRaises(ValueError):prove.safety(self.f)
    def test_no_unscheduled_delay(self):
        self.arm_gaps()
        mutate(self.f/'checks.csv',lambda r:r['tick']=='1152',reservations=0)
        mutate(self.f/'actions.csv',lambda r:r['tick']=='1152',reservations=0)
        with self.assertRaisesRegex(ValueError,'borrowed bookings'):prove.safety(self.f)
    def test_incursion_between_scans(self):
        for field in ('physical','current','parked','unknown','pending','reservations'):
            with self.subTest(field=field):
                fixture(self.f)
                mutate(self.f/'protection.csv',lambda r:r['tick']=='523',**{field:1})
                with self.assertRaisesRegex(ValueError,'immediate abort'):prove.safety(self.f)
    def test_missing_body_sample(self):
        f=self.f/'protection.csv'
        write(f,[r for r in rows(f) if r['tick']!='557'])
        with self.assertRaisesRegex(ValueError,'Body record coverage'):prove.safety(self.f)
    def test_missing_scan(self):
        f=self.f/'checks.csv'
        write(f,[r for r in rows(f) if r['tick']!='800'])
        with self.assertRaisesRegex(ValueError,'Missing reservation scan'):prove.safety(self.f)
    def test_missing_signal_ack(self):
        f=self.f/'actions.csv'
        write(f,[r for r in rows(f) if r['tick']!='320'])
        with self.assertRaisesRegex(ValueError,'Fault acknowledgement'):prove.safety(self.f)
    def test_wrong_action(self):
        mutate(self.f/'actions.csv',lambda r:r['action']=='OPEN',new=0)
        with self.assertRaisesRegex(ValueError,'Illegal action'):prove.safety(self.f)
    def test_closed_lane_still_reserved(self):
        for key in ['checks','protection','actions']:
            mutate(self.f/(key+'.csv'),lambda r:r['tick']=='1696',reservations=1)
        with self.assertRaises(ValueError):prove.safety(self.f)

class Shapes(unittest.TestCase):
    @staticmethod
    def shape(idx,x,z,fx=1,fz=0,root=None,affected=0):
        return dict(vehicle=idx,root=root or idx,x=x,z=z,y=0,fx=fx,fz=fz,width=2,length=5,height=2,
                    affected=str(affected),target=str(int(idx==1)),tick=1,state=3)
    def test_separation(self):
        a=spacing.Body.read(self.shape(1,0,0,affected=1))
        for x,z,fx,fz,expected in [(5,0,1,0,0),(6,0,-1,0,1),(3,0,0,1,-.5),(0,4,1,0,2)]:
            b=spacing.Body.read(self.shape(2,x,z,fx,fz))
            self.assertAlmostEqual(spacing.gap(a,b),expected)
            self.assertEqual(spacing.gap(a,b),spacing.gap(b,a))
    def test_articulated_and_multiple_ticks(self):
        data=[self.shape(1,0,0,affected=1),self.shape(3,-4,0,root=1,affected=1),self.shape(4,3,0,-1)]
        report,close=spacing.analyse(data+[dict(r,tick=2) for r in data])
        self.assertEqual((report[3]['opposing_overlap_pairs'],len(close),close[0]['overlap_pair_samples']),(2,1,2))
    def test_missing_target(self):
        with self.assertRaises(ValueError):spacing.analyse([self.shape(3,0,0)])
    def test_reject_malformed(self):
        with self.assertRaises(ValueError):spacing.Body.read(self.shape(2,float('nan'),0))

class Sound(Temp):
    def setUp(self):
        super().setUp()
        write(self.f/'isolation.csv',[dict(pid=845)])
        write(self.f/'quiet-end.txt',[dict(checks=36,failed=0,paused=1,volume=0,mixer_checks=34)])
        write(self.f/'notices.csv',[dict(listeners=1,wakeups=2)])
        self.log=self.f/'sound.csv'
        records=[('attach',0,0,1),('sample',0,0,1),('attach',1,1,1),('sample',1,1,1),
                 ('process_exit',-1,-1,-1),('restore',0,0,0),('restore',1,1,1),('end',2,-1,-1)]
        write(self.log,[dict(ms=i*100+80,pid=845,action=a,session=s,original_muted=o,muted=m,
                            session_level=0.7,peak=0) for i,(a,s,o,m) in enumerate(records)])
    def test_preserve_original_mutes(self):
        data=sound(self.f)
        self.assertEqual(data['initial_mutes'],['0','1'])
        self.assertEqual(data['restored'],2)
    def test_ownership(self):
        mutate(self.log,lambda r:r['action']=='attach',pid=98)
        with self.assertRaises(ValueError):sound(self.f)
    def test_reset_on_second_device(self):
        mutate(self.log,lambda r:r['session']=='1' and r['action']=='sample',muted=0)
        with self.assertRaises(ValueError):sound(self.f)
    def test_wrong_restore(self):
        mutate(self.log,lambda r:r['session']=='1' and r['action']=='restore',muted=0)
        with self.assertRaises(ValueError):sound(self.f)
    def test_early_restore(self):
        mutate(self.log,lambda r:r['action']=='restore',ms=90)
        with self.assertRaises(ValueError):sound(self.f)
    def test_no_session(self):
        write(self.log,[r for r in rows(self.log) if r['action']=='end'])
        with self.assertRaises(ValueError):sound(self.f)

if __name__=='__main__':unittest.main()
