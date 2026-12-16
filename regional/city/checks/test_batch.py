"""Offline tests. No game, shell or playback process starts here."""
import csv
from io import BytesIO,StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
import batch
import launch_batch as lb
import batch_metrics as metrics
import usage
import numpy as np


class Scratch(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)

    def text(self,name,body):
        p=self.folder/name
        p.write_text(body,encoding='utf8')
        return p


class LaunchTests(Scratch):
    params={'Mode':'Base','Player':'Headless','Frames':512}

    def parse(self,value,mode='replay'):
        return lb.plan(self.text('plan.json',json.dumps(value)),mode)

    def test_no_interactive_or_override(self):
        for key,value in [('Mode','View'),('Game','D:/tmp'),('Capture','Watch'),('CompileOnly',False),
                          ('Name','x'),('Frames',True),('Layout','-Capture Watch'),('foo',32)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                lb.arguments('ok',dict(self.params,**{key:value}),False)
        for label in ('','-File','../other','one/test','NUL','name.ps1','A'*41):
            with self.assertRaises(ValueError):lb.arguments(label,self.params,False)
        self.assertIn('-CompileOnly',lb.arguments('ok',self.params,True))
        self.assertNotIn('-CompileOnly',lb.arguments('ok',self.params,False))

    def test_duplicates(self):
        jobs,pairs,_=self.parse({'runs':['A','B','B'],'pairs':[['A','B'],['A','B']]})
        self.assertEqual(list(jobs),['A','B'])
        self.assertEqual(pairs,[('A','B')])
        for v in ({'runs':['A','a']},{'runs':['A','B'],'pairs':[['B','A'],['A','B']]},
                  {'runs':['A'],'pairs':[['A','missing']]},{'runs':['A'],'extra':2}):
            with self.assertRaises(ValueError):self.parse(v)
        with self.assertRaises(ValueError):lb.plan(self.text('bad','{"runs":["A"],"runs":["B"]}'),'replay')

    def test_compilation_is_separate(self):
        with patch.object(lb,'RUNS',self.folder),patch.object(lb.subprocess,'run') as build, \
                patch.object(lb.subprocess,'Popen') as game:
            lb.launch('new',self.params,self.folder,True)
            self.assertIn('-CompileOnly',build.call_args.args[0])
            game.assert_not_called()
            self.text('new','existing')
            with self.assertRaises(ValueError):lb.launch('new',self.params,self.folder,False)
            game.assert_not_called()

    def test_no_replay_launch_and_no_flag_leak(self):
        for args in (['run','plan.json'],['replay','plan.json','--live'],['review','--live']):
            with patch.object(sys,'argv',['batch.py']+args),patch.object(batch,'launch') as game, \
                patch.object(sys,'stderr',StringIO()),self.assertRaises(SystemExit):
                try:batch.main()
                finally:game.assert_not_called()

    def test_mismatched_pairs(self):
        job=lambda label,**kw:dict(name=label,params=dict(self.params,Mode='Street',**kw))
        with patch.object(lb,'RUNS',self.folder):
            for a,b in ((job('A'),job('B',Shadow=True)),(job('A',Shadow=True),job('B',Frames=1024)),
                        (job('A',Shadow=True),job('B',Dry=True))):
                with self.assertRaises(ValueError):self.parse({'runs':[a,b],'pairs':[['A','B']]},'run')

    def test_lock_held(self):
        with patch.object(batch,'OPS',self.folder):
            with batch.serial_launch('compile'):
                with self.assertRaises(FileExistsError),batch.serial_launch('run'):pass
            self.assertFalse((self.folder/'launch.lock').exists())

    def test_partial_or_temporarily_locked_log(self):
        log=self.text('survey.log','tick=0 n=12\ntick=1')
        lines,offset=lb.read_more(log,0)
        self.assertEqual(lines,['tick=0 n=12'])
        with log.open('a') as f:f.write('024 n=15\n')
        with patch.object(Path,'open',side_effect=[PermissionError(),BytesIO(log.read_bytes())]),patch.object(lb.time,'sleep'):
            extra,_=lb.read_more(log,offset)
        self.assertEqual(extra,['tick=1024 n=15'])

    def test_clock_and_errors(self):
        self.text('survey.txt','Fix the Traffic\n1024')
        for tag in ('clock only','identities=112'):
            self.text('survey.log',f'COMPLETE tick=1024 {tag}\nExit dedicated survey')
            self.assertTrue(lb.status(self.folder)['exit'])
        for bad in ('ERROR startup','Optics fault','INTERRUPTED','tick=512 n=3'):
            self.text('survey.log',f'COMPLETE tick=1024 identities=12\n{bad}\nExit dedicated survey')
            with self.assertRaises(ValueError):lb.status(self.folder)

    def test_timeout_requests_only_dedicated_stop(self):
        class Sim:
            returncode=None
            def wait(self,timeout):
                if not (root/'stop.txt').exists():raise subprocess.TimeoutExpired('test',timeout)
                self.returncode=0
        root=self.folder
        with self.assertRaisesRegex(ValueError,'timeout'):
            lb.monitor(Sim(),root,-1,StringIO())
        self.assertEqual((root/'stop.txt').read_text(),'stop')

    def test_unknown_errors_retained_then_continue_offline(self):
        path=self.text('source.json','{"runs":["A","B"]}')
        data={}
        with patch.object(batch,'analyse',side_effect=[RuntimeError('failure'),{'mode':'Base','muted':1}]), \
                patch.object(batch,'launch') as game,patch.object(metrics,'verify_frozen',return_value={}), \
                patch.object(sys,'stderr',StringIO()):
            batch.execute('replay',path,self.folder,data)
            self.assertEqual(list(data['runs']),['B'])
            self.assertEqual(data['errors'][0]['error'],'failure')
            game.assert_not_called()

    def test_live_failure_stops_next_job(self):
        entries=[dict(name=label,params=self.params) for label in ('newA','newB')]
        path=self.text('source.json',json.dumps({'runs':entries}))
        with patch.object(lb,'RUNS',self.folder),patch.object(batch,'launch',side_effect=ValueError('sound')) as game, \
                patch.object(sys,'stderr',StringIO()):
            with self.assertRaisesRegex(ValueError,'sound'):batch.execute('run',path,self.folder,{})
            game.assert_called_once()


    def test_preflight_exit_cannot_count_as_confirmed_mute(self):
        path=self.text('source.json',json.dumps({'runs':[dict(name='newA',params=self.params)]}))
        d={}
        def broken(*args):
            (self.folder/'newA').mkdir()
            raise ValueError('unexpected session end')
        with patch.object(lb,'RUNS',self.folder),patch.object(batch,'RUNS',self.folder), \
                patch.object(batch,'launch',side_effect=broken),patch.object(sys,'stderr',StringIO()):
            with self.assertRaises(ValueError):batch.execute('run',path,self.folder,d)
            self.assertIn('guard unconfirmed',d['errors'][0]['error'])

    def test_no_reordering_or_repeated_completion(self):
        for lines in (['Exit dedicated survey','COMPLETE tick=512 clock only'],
                      ['COMPLETE tick=512 clock only']*2,['Exit dedicated survey']*2):
            with self.assertRaises(ValueError):lb.observe(lines,{})

    def test_warnings_rank_contacts_ahead_of_missing_vehicle(self):
        data=dict(runs={'A':dict(screen_result='traffic_or_route'),'B':dict(screen_result='rail_flag',
              rail_contacts=32),'C':dict(screen_result='passed'),'D':dict(screen_result='control')})
        self.assertEqual([r['run'] for r in batch.alerts(data)],['B','A'])


    def test_parallel_contacts_count_distinct_time(self):
        where=self.folder/'street/A'
        where.mkdir(parents=True)
        self.text('street/A/rail_contacts.csv','begin,end,samples\n9,11,3\n10,12,3\n')
        data=dict(runs={'A':dict(screen_result='rail_flag',rail_contacts=6)})
        r,=batch.alerts(data,self.folder)
        self.assertEqual((r['rail_vehicle_samples'],r['distinct_rail_ticks']),(6,4))
        self.assertIsNone(r['opposing_pair_samples'])
        self.text('street/A/rail_contacts.csv','begin,end,samples\n9,12,3\n')
        with self.assertRaisesRegex(ValueError,'Discontinuous'):batch.alerts(data,self.folder)


class MetricsTests(Scratch):
    def prepare(self):
        self.text('survey.txt','Fix the Traffic\n16')
        self.text('census.csv','tick,vehicles,seen\n0,2,2\n8,2,3\n16,2,4\n')
        self.text('life.csv','tick,kind\n0,enter\n0,enter\n1,exit\n6,enter\n9,exit\n13,enter\n')
        self.text('terminals.csv','status\nreleased\nreplaced\npresent\npresent\n')
        self.text('strip.csv','segment\n11\n')
        cars=np.zeros(6,dtype=metrics.DTYPE)
        cars['t']=[0,0,8,8,16,16]
        cars['identity']=[1,2,2,3,3,4]
        cars['segment']=[11,0,11,11,88,11]
        cars.tofile(self.folder/'cars.bin')

    def test_separate_origin_and_boundary_counts(self):
        self.prepare()
        r=metrics.conservation(self.folder,self.folder)
        self.assertEqual([r[k] for k in ('from_unknown','from_outside','to_outside','appeared','disappeared')],[1,0,1,2,2])
        self.assertEqual((r['generated'],r['ended'],r['max_abs_residual']),(2,2,0))

    def test_balanced_totals_cannot_hide_lost_tick(self):
        self.prepare()
        f=self.folder/'life.csv'
        f.write_text(f.read_text().replace('1,exit','10,exit'))
        with self.assertRaisesRegex(ValueError,'City stock'):metrics.conservation(self.folder,self.folder)

    def test_wrong_or_missing_exposure(self):
        common=dict(usable=1,ref_vote=0,rgb_vote=1,run='A',block=1,site=0,end=512,truth_stock=2,rgb_stock=0)
        pair=[dict(common,side=x) for x in ('f','b')]
        source={(1,0,512):dict(frame=19,t=500,complete_tick=505)}
        example=dict(block=1,slot=0,frame=19,time=500,source='digest')
        self.assertEqual(metrics.vision_queue(pair,source,[])[0]['exact_rgb'],'')
        self.assertEqual(metrics.vision_queue(pair,source,[example])[0]['cause'],'false_request')
        with self.assertRaises(ValueError):metrics.vision_queue(pair,source,[dict(example,time=499)])
        source[1,0,512]['complete_tick']=514
        with self.assertRaises(ValueError):metrics.vision_queue(pair,source,[])


    def test_protected_contact_reels(self):
        from delivery import incident_frames
        # Unit tests also run from a fresh checkout where movies are absent.
        files=[HERE.parents[2]/'output'/('Tidal-City-'+s+'.mp4') for s in ('Inspection','Refusal')]
        if not all(f.exists() for f in files):self.skipTest('Local media omitted')
        self.assertEqual(incident_frames(self.folder),dict(episodes=3,matched_frames=16,unobserved=0))
        table=list(metrics.rows(self.folder/'contact_frames.csv'))
        self.assertEqual([float(r['seconds']) for r in table],[46.85,47.4,14.0])
        self.assertEqual(sum(int(r['contact_ticks']) for r in table),48)

    def test_recheck_refuses_incomplete_batch(self):
        self.text('summary.json','{"state":"checked","mode":"replay","errors":[],"runs":{},"depth":{}}')
        self.text('plan.json','{"runs":["A"]}')
        with self.assertRaisesRegex(ValueError,'Missing replay'):metrics.recheck(self.folder)


class UsageTests(Scratch):
    def test_cached_tokens_and_reasoning_not_added_twice(self):
        def sample(t,n):
            c=dict(zip(usage.FIELDS,[n*100,n*75,n*22,n*7]))
            return json.dumps(dict(type='event_msg',timestamp='2026-12-16T00:00:0%dZ'%t,
                       payload=dict(type='token_count',info=dict(total_token_usage=c)))).encode()+b'\n'
        a=list(usage.events([sample(0,1),sample(1,1),sample(2,2),sample(3,3)]))
        x=usage.between(a,'2026-12-16T08:00:00+08:00',a[-1]['utc'])
        self.assertEqual((x['calls'],x['uncached_input'],x['output_tokens'],x['combined']),(2,50,44,94))
        with self.assertRaises(ValueError):list(usage.events([sample(0,5),sample(1,2)]))
        b=usage.between(a,a[1]['utc'],a[-1]['utc'])
        d={'state':'checked','begin':'2026-12-16T00:00:02.1Z','finish':'2026-12-16T00:00:02.9Z'}
        self.text('summary.json',json.dumps(d))
        self.assertEqual(usage.receipt_interval(a,self.folder),b)
        with self.assertRaises(ValueError):usage.receipt_interval(a[:-1],self.folder)
        self.assertEqual(usage.compare(x,b,1)['reduction_pct']['combined'],50.0)


if __name__=='__main__':unittest.main()
