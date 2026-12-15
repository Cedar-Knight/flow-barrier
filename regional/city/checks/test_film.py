"""Render-clock fixtures with changed labels, signs and outdated readbacks."""
from test_guard import Temp,write
from film.review import sequence
from study import choose

class Film(Temp):
    def setUp(self):
        super().setUp()
        (self.f/'street.txt').write_text('1 2\n4 5 6\n32\n128\n32\n')
        write(self.f/'actions.csv',[dict(tick=32,action='WITHDRAW',new=1),dict(tick=64,action='OPEN',new=3)])
        write(self.f/'checks.csv',[dict(tick=t,physical=int(t==32),parked=0,reservations=4 if t==32 else 0,
                                         pending=0,unknown=0) for t in (32,64)])
        self.images=[]
        for n,(tick,action,state,sign) in enumerate([(0,'BASE',0,-1),(32,'WITHDRAW',1,0),(64,'OPEN',3,1)]):
            self.images.append(dict(frame=n,unity=n+7,overlay=n+7,time=tick+.1,action_t=tick,action=action,
                  state=state,returning=0,u0=.2,u1=.8,v0=.5,v1=.4,displayed=action,heading=sign,
                  read_at=tick,bodies=int(tick==32),units=4*int(tick==32),unresolved=0))
    def test_frame_alignment(self):
        self.assertEqual(len(sequence(self.f,self.images)),3)
    def test_stale(self):
        self.images[-1]['read_at']=32
        with self.assertRaisesRegex(ValueError,'Stale'):sequence(self.f,self.images)
    def test_opposite(self):
        self.images[-1]['heading']=-1
        with self.assertRaisesRegex(ValueError,'guide'):sequence(self.f,self.images)
    def test_value(self):
        self.images[1]['bodies']=2
        with self.assertRaisesRegex(ValueError,'displayed'):sequence(self.f,self.images)
    def test_frame_order(self):
        self.images[2]['unity']=self.images[2]['overlay']=8
        with self.assertRaisesRegex(ValueError,'Frame order'):sequence(self.f,self.images)
    def test_unpaired_weather(self):
        pilot=dict(result='passed',weather='natural',city_pp=-4.0)
        bad=dict(result='movement_flag',weather='dry-v1',city_pp=-3.1)
        first=dict(result='passed',weather='dry-v1',city_pp=1.5)
        second=dict(result='passed',weather='dry-v1',city_pp=-2.4)
        self.assertIs(choose([pilot,bad,first,second]),first)
        self.assertIs(choose([pilot,bad]),pilot)
        with self.assertRaises(ValueError):choose([bad])
