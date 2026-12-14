"""Reuse the frozen two-view image capture postprocessing and inference."""
import argparse
import re
from plan_road import AREA,STAGE,PLAN,frozen,ensure
import observe

if __name__=='__main__':
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument('name')
    q.add_argument('--detect-only',action='store_true')
    a=q.parse_args()
    ensure(re.fullmatch(r'[A-Za-z0-9_-]{1,28}',a.name),'capture id')
    cfg=frozen()
    observe.WORK,observe.LOCK,observe.STAGE=AREA,PLAN,STAGE
    observe.RUNROOT=AREA/'captures'
    if not a.detect_only:observe.seal(a.name,cfg)
    observe.replay(a.name,cfg)
