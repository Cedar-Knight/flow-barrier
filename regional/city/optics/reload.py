"""Use an independent full reload after the original milestone stall."""
import json
import sparse

OLD='rank02'
NEW='rank02r'
def main():
    root=sparse.ROOT
    frozen=root/'frozen.json'
    origin=sparse.RUNS/OLD
    repeat=sparse.RUNS/NEW
    guard=sparse.digest(frozen)
    log=(origin/'survey.log').read_text()
    rows=[s for s in log.splitlines() if 'Progress check tick=' in s or 'ERROR' in s or 'Exit dedicated' in s]
    sparse.check(any('tick=20498' in s and 'modal=UnlockingPanel' in s and 'forced=True' in s for s in rows)
                 and any('No simulation progress for 70 seconds' in s for s in rows),'Missing original fault')
    sparse.check(not list(root.glob(OLD+'_*.csv')),'No scoring on partial run')
    settings=('survey.txt','lab.txt','lens.txt','tracker.txt','poses.csv','optics.txt','device.txt','layout.txt',
              'capture.txt','workers.txt','worker.json')
    for filename in settings:
        sparse.check(sparse.digest(origin/filename)==sparse.digest(repeat/filename),'Repeat mismatch '+filename)
    sparse.check(sparse.TEST==OLD and sparse.TRAIN=='rank01','Unexpected scoring source')
    sparse.TEST=NEW
    try:sparse.run('test')
    finally:sparse.TEST=OLD
    result=json.loads((root/'holdout.json').read_text())
    sparse.check(guard==sparse.digest(frozen)==result['frozen'] and result['run']==NEW,'Changed ranking')
    sparse.to_json(root/'reload.json',dict(failed=OLD,scored=NEW,original_log=sparse.digest(origin/'survey.log'),
                 stop=rows,same_files=settings,scored_ticks=result['end']-result['begin_exclusive'],
                 procedure='Independent complete replacement after static game milestone. No partial-window score.'))

if __name__=='__main__':main()
