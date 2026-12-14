"""Seal each completed optical sequence once its last frame is flushed.

Run alongside batches.ps1 from the repository root. Incomplete sequences
cannot become training examples, predictions or reference tables.
"""
from pathlib import Path
import re
import sys
import time
from labels import WORK,run


def active(deadline):
    if time.monotonic()>deadline:raise TimeoutError('Capture did not finish')
    time.sleep(3)


def check_batch(src,out,deadline):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',src):raise ValueError('Batch identifier')
    root=WORK/src
    log=root/'capture.log'
    while not log.is_file():active(deadline)
    fmt=(root/'batch.txt').read_text(encoding='ascii').splitlines()[1:]
    for row in fmt:
        key=row.split(',')[0]
        while True:
            msg=log.read_text(encoding='utf8',errors='replace')
            if 'ERROR' in msg:raise RuntimeError(msg[-640:])
            if 'Recorded '+key+' count=' in msg:break
            active(deadline)
        run(root,out,[key])
    while 'Simulation terminated' not in (root/'player.log').read_text(encoding='utf8',errors='replace'):
        active(deadline)
    run(root,out,[],True)
    print('FINAL',src,flush=True)


if __name__=='__main__':
    if not sys.argv[1:]:raise SystemExit('Supply one or more capture directories under build/regional/vision')
    for case in sys.argv[1:]:
        check_batch(case,WORK/'corpus',time.monotonic()+4000)
