"""Freeze the three checked game sessions. Never copy player logs or recorded pixels."""
from pathlib import Path
import csv
import hashlib
import json
import re
import sys

DEMO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEMO))
from verify import KINDS, audit, check, load, verify_film


def put(file, data):
    file.parent.mkdir(parents=True, exist_ok=True)
    if file.exists() and file.read_bytes() != data:
        raise FileExistsError('Choose a new evidence folder for new observations: ' + str(file))
    if not file.exists():
        file.write_bytes(data)


def engine(folder):
    session = (folder/'session.log').read_text(encoding='utf-8-sig')
    player = (folder/'player.log').read_text(encoding='utf-8-sig', errors='replace')
    before, split, after = player.partition('Waiting for simulation to quit')
    check(split and 'Simulation terminated' in after, 'game still running')
    check('Exit dedicated session' in session and 'ERROR ' not in session and 'TEST TIMEOUT' not in session,
          'demo did not exit cleanly')
    failures = ('Path find error:', 'Simulation error:', 'NullReferenceException', 'InvalidOperationException',
                'ArgumentOutOfRangeException', 'IndexOutOfRangeException', 'MissingReferenceException')
    check(not any(key in before for key in failures), 'engine errors during simulation')
    check('Unknown prefab: HighwayRamp' not in before and 'Unknown prefab: Sedan' not in before,
          'demo road or required car missing')
    return {
        'game': re.search(r'TidalShow ([^ ]+) fromMenu',session).group(1),
        'display': re.search(r'Display (\d+x\d+)',session).group(1),
        'traffic_manager':re.search(r'Assembly TrafficManager, Version=([^,]+)',before).group(1),
        'old_missing_prefabs':before.count('Unknown prefab:'),
        'errors_before_quit':{k:before.count(k) for k in failures},
        'errors_after_quit':{k:after.count(k) for k in failures},
        'completed_rounds':len(re.findall(r'COMPLETE round=', session)),
        'aborted_rounds':len(re.findall(r'CANCEL round=',session)),
        'clock_recoveries':session.count('Released private scenario clock'),
        'clean_exit':True,
    }


def playback(folder):
    session=(folder/'session.log').read_text(encoding='utf-8-sig')
    checks=('MENU button ', 'fromMenu=True', 'CHECK pause, camera, clean HUD, exit cancel, pace and resume passed',
            'CHECK requesting replay during transfer', 'CHECK injected engine pause at ', 'forced=True',
            'Released private scenario clock', 'CHECK completed suite including a mid-transfer reset')
    check(all(k in session for k in checks), 'playback checks incomplete')
    stopped=folder/'run-04-Morning'
    check(not (stopped/'result.csv').exists(), 'cancelled run published a result')
    with (stopped/'changes.csv').open(encoding='utf8',newline='') as f:
        a,b=list(csv.DictReader(f))
    check(a['new']==b['old']=='3' and a['old']==b['new']=='2' and
          all(a[k]==b[k] for k in ('seg1','seg2','seg3')), 'reset failed')
    at=int(re.search(r'CANCEL round=4 frame=(\d+)',session).group(1))
    check(int(a['empty']) < at < int(a['inverted']), 'replay test missed movement')
    return [line for line in session.splitlines() if any(k in line for k in (
        'MENU button ','fromMenu=','CHECK ','CANCEL round=','Clock held','Released private','COMPLETE round=',
        'START round=', 'Exit dedicated session'))]


def recording(folder, data):
    session=(folder/'session.log').read_text(encoding='utf-8-sig')
    size,count,fresh,fps=re.search(r'RECORD (\d+x\d+) frames=(\d+) unique=(\d+) fps=(\d+)',session).groups()
    count,fresh,fps=int(count),int(fresh),int(fps)
    n,chapters=verify_film(folder/'frames.csv',data)
    check(n==count==fresh,'recording contains repeated sample times')
    return dict(resolution=size,frames=count,distinct_reads=fresh,fps=fps,chapters=chapters,
                final_still_extra_frames=max(0,6*fps-(count-chapters[-1][1])))


def collect(suite, movie, release, dest):
    for candidate in (movie,release):
        check((candidate/'run-01-Morning'/'result.csv').exists(),'missing morning result')
    sessions={'suite':engine(suite),'recorded':engine(movie),'release':engine(release)}
    check(sessions['suite']['completed_rounds']==4 and sessions['suite']['aborted_rounds']==1,
          'unexpected suite length')
    entries = {
        'recorded':movie/'run-01-Morning','evening':movie/'run-02-Evening',
        'evening-repeat':suite/'run-02-Evening',
        'balanced':suite/'run-03-Balanced','morning':suite/'run-01-Morning',
        'replay':suite/'run-05-Morning','release':release/'run-01-Morning'
    }
    sha = lambda b: hashlib.sha256(b).hexdigest()
    results={}
    for name,folder in entries.items():
        raw = load(folder)
        print(name,audit(raw))
        data={k:(folder/(k+'.csv')).read_bytes() for k in KINDS}
        results[name]={k:sha(v) for k,v in data.items()}
    report={'sessions':sessions,'playback':playback(suite),
            'video':recording(movie,[load(entries['recorded']),load(entries['evening'])]),
            'sha256':results}
    for name,folder in entries.items():
        for k in KINDS:
            put(dest/name/(k+'.csv'),(folder/(k+'.csv')).read_bytes())
    put(dest/'frames.csv',(movie/'frames.csv').read_bytes())
    put(dest/'checks.json',(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode())


if __name__=='__main__':
    if len(sys.argv)!=5:
        sys.exit('Usage: collect.py SUITE MOVIE RELEASE NEW_OUTPUT_DIR')
    collect(*(Path(p) for p in sys.argv[1:]))
