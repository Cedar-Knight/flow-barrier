"""Weather, first-callback and road-orientation checks using generated fixtures."""
from test_guard import Temp,write,mutate
from conditions import weather,pairing
from configure import orientation
from audit import rows
import shutil

class Dry(Temp):
    def setUp(self):
        super().setUp()
        (self.f/'weather.txt').write_text('dry-v1\n')
        (self.f/'survey.txt').write_text('fixture\n512\n')
        (self.f/'survey.log').write_text('Initial fleet before warmup frame=321\nMatched weather active\nMatched weather restored corrections=1\n')
        write(self.f/'initial.csv',[dict(frame=321,id=3,model=82,source=7,target=16,x=5,y=4,z=7,vx=1,vy=0,vz=0,path=12,pos=0)])
        write(self.f/'census.csv',[dict(tick=0,population=222,vehicles=132,tracked=131,stationary=4)])
        write(self.f/'cost.csv',[dict(tick=t,game_frame=1345+t,rain=0,fog=0,cloud=0) for t in (0,256,512)])
        self.file=self.f/'weather.csv'
        write(self.file,[dict(tick=t,rain=0,fog=0,cloud=0,wet=0,planned_rain=int(t==30),planned_fog=0,planned_cloud=0,
            corrected=int(t==30),after_rain=0,after_fog=0,after_cloud=0,after_wet=0) for t in range(-1024,513)])
    def test_calendar(self):
        a=weather(self.f)
        self.assertEqual(a['samples'],1537)
        self.assertEqual(a['weather_corrections'],1)
        self.assertEqual(a['physical_nonzero_before_clamp'],0)
    def test_pre_clamp_residual(self):
        mutate(self.file,lambda r:r['tick']=='30',rain=.01)
        a=weather(self.f)
        self.assertEqual(a['first_nonzero_before_clamp'],30)
        self.assertEqual(a['max_before_clamp']['rain'],.01)
    def test_warmup_break(self):
        write(self.file,[r for r in rows(self.file) if int(r['tick'])!=-900])
        with self.assertRaisesRegex(ValueError,'sample gap'):weather(self.f)
    def test_weather_leak(self):
        mutate(self.file,lambda r:r['tick']=='5',after_wet=.001)
        with self.assertRaisesRegex(ValueError,'Nonzero'):weather(self.f)
    def test_untracked_correction(self):
        mutate(self.file,lambda r:r['tick']=='30',corrected=0)
        with self.assertRaisesRegex(ValueError,'correction'):weather(self.f)
    def test_cost_drift(self):
        mutate(self.f/'cost.csv',lambda r:r['tick']=='256',rain=.02)
        with self.assertRaisesRegex(ValueError,'disagrees'):weather(self.f)
    def test_repeat_slot_after_load(self):
        data=list(rows(self.f/'initial.csv'))
        write(self.f/'initial.csv',data*2)
        with self.assertRaisesRegex(ValueError,'vehicle audit'):weather(self.f)
    def test_pairing(self):
        other=self.f/'copy'
        files=list(self.f.iterdir())
        other.mkdir()
        for f in files:shutil.copyfile(f,other/f.name)
        self.assertTrue(pairing(self.f,other)['loaded_fleet']['all_vehicle_fields_identical'])
        mutate(other/'initial.csv',lambda r:True,x=2)
        obs=pairing(self.f,other)['loaded_fleet']
        self.assertEqual(obs['same_model_and_od'],1)
        self.assertEqual(obs['same_model_od_position_and_velocity'],0)
        self.assertFalse(obs['all_vehicle_fields_identical'])
    def test_orientation_roundtrip(self):
        a=dict(nodes='913 2 5 11 39',segments='8 34 19 50',length='300')
        b=orientation(a,True)
        self.assertEqual(b['nodes'],'39 11 5 2 913')
        self.assertEqual(b['segments'],'50 19 34 8')
        self.assertEqual(orientation(b,True),a)
        self.assertEqual(orientation(a,False),a)
