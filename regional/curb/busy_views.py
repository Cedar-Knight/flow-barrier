"""Static road widths and cached detections only. Never reads passage labels."""
from pathlib import Path
import argparse
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan_road import BASE,REG,OUT,read,records,ensure,digest,put,encode
IMAGES=BASE/'vision'
RUN=IMAGES/'predictions/units02-holdout'
OUTPUT=OUT/'busy-camera.csv'


def select():
    plan=read(REG/'vision/plans/manifest.json')
    groups={}
    for area in ('crew','dam'):
        f=BASE/(area+'01')/'lanes.csv'
        lanes=records(f)
        for v in plan['sequences']:
            if v['city']!=area:continue
            items=[x for x in lanes if x['segment']==v['segment'] and int(x['passenger'])]
            ensure(len(items)==v['lanes']==4 and int(v['count'])==896,'unexpected map')
            w=max(abs(float(x['lateral']))+float(x['width'])/2 for x in items)
            groups[v['key']]=dict(segment=v['segment'],width=w*2,survey=digest(f))
    ensure(len(groups)==10,'incomplete test')
    return groups


def reproduce():
    import optical
    plan=read(REG/'bridge/layout.json')
    table=select()
    csv=b''
    for key in sorted(table):
        optical.TRIAL_LIMIT=table[key]['width']/2
        block=optical.pair(IMAGES,[key],plan,RUN)
        csv+=block.split(b'\n',1)[1] if csv else block
    ensure(csv.count(b'\n')==8961,'frame count')
    return csv


if __name__=='__main__':
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument('--write',action='store_true')
    p=q.parse_args()
    signals=reproduce()
    if p.write:put(OUTPUT,signals.decode('ascii'))
    ensure(OUTPUT.read_bytes()==signals,'measurement mismatch')
    print('8,960 original exposures checked under mapped widths',digest(OUTPUT))
