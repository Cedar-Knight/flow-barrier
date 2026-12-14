"""Preflight against the separate survey archive and CPU development images."""
from trial import REG,ROOT,HERE,records,ranks,ensure,read,validate
import csv
import io
from collections import defaultdict
from optical import pair
from judge import replay


def survey_check():
    total=0
    for key in ('fix','ferry','garden','crew','dam'):
        expected=records(REG/f'vision/sites/{key}.csv')
        live=[r for r in expected if int(r['forward'])+int(r['reverse'])>0]
        actual=[list(map(str,r)) for r in ranks(REG/'data'/key) if r[2]>2]
        ensure([list(r.values()) for r in live]==actual,'inconsistent rank '+key)
        total+=len(live)
    print('Survey scores matched',total,'original populated four- or six-lane sites.')


def observations():
    dest=ROOT/'build/regional/vision'
    camera=dest/'predictions/units02-dev'
    proof=read(camera/'run.json')
    keys=[item['key'] for item in proof['captures']]
    ensure(len(keys)==5 and all(k.startswith('garden') for k in keys),'use development only')
    original=validate()
    raw=pair(dest,keys,dict(weights=original['weights'],threads=proof['threads']),camera)
    seen=defaultdict(list)
    estimates=csv.DictReader(io.StringIO(raw.decode('ascii')))
    for q in estimates:seen[q['clip']].append(q)
    older=[r for r in records(REG/'sight/shadow/motion.csv') if r['clip'] in keys]
    ensure(older==[v for key in keys for v in seen[key]],'development packet mismatch')
    score=[r for r in records(REG/'sight/shadow/alternatives.csv') if r['clip'] in keys]
    prior=[]
    for sample in proof['captures']:
        key=sample['key']
        calls,_=replay(dest,key,seen[key],ROOT/'build/regional/sight/Trace.exe',sample['frames'])
        prior.extend({k:str(r[k]) for k in score[0]} for r in calls)
    ensure(score==prior,'development poll mismatch')
    print('All',len(older),'packet pairs and',len(prior),'development votes matched.')


if __name__=='__main__':
    survey_check()
    observations()
