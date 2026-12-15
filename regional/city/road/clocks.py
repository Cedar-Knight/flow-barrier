"""Separate physical closure from the prohibition on new loan routes."""
from pathlib import Path
import json
from itertools import pairwise
from csv import DictReader,DictWriter

BASE=Path(__file__).resolve().parents[1]/'evidence/street'
KEYS=('ASK','WITHDRAW','OPEN','ASK_RETURN','RETURN_WITHDRAW','RESTORED')

def check(ok,why):
    if not ok:raise ValueError(why)

def split(stages,end,verified):
    events=[(r['action'],int(r['tick'])) for r in stages if r['action'] in KEYS]
    check(events and len(dict(events))==len(events),'Expected one exchange or attempt')
    check(all(0<t<=end for _,t in events) and all(a<b and KEYS.index(k)<KEYS.index(j)
          for (k,a),(j,b) in pairwise(events)),'Event ordering')
    d=dict(events)
    ask,withdraw,opened,drain,second,restored=[d.get(k) for k in KEYS]
    check(not (opened and not withdraw or drain and not opened or second and not opened or restored and not second),
          'Incomplete transition history')
    def interval(a,b):return b-a if a and b else None
    closed=interval(withdraw,opened)
    inbound=interval(opened,drain) if verified else None
    waiting=interval(drain,second) if verified else None
    closing=interval(second,restored)
    total=interval(withdraw,restored)
    if total and verified:
        check(None not in (inbound,waiting) and total==closed+inbound+waiting+closing,'Duty cycle partition')
    active=interval(opened,second)
    if total:check(total==closed+active+closing,'Physical clock')
    return dict(ask=ask,withdraw=withdraw,open=opened,asked_back=drain,close=second,restored=restored,
        scheduled_wait=interval(ask,withdraw),start_to_open=interval(ask,opened),closed_out=closed,
        observed_open=active,accepting=inbound,drain=waiting,closed_back=closing,
        total_closed=(closed+closing) if total else None,cycle=total,
        accepting_pct=round(100*inbound/total,3) if total and inbound else None,
        closed_over_accepting=round((closed+closing)/inbound,4) if total and inbound else None,
        end=end,after=interval(restored,end),censored=int(not restored))

def analyse(path):
    load=lambda f:json.loads((path/f).read_text(encoding='utf-8-sig'))
    def rows(file):
        with (path/file).open(encoding='utf-8-sig',newline='') as f:return list(DictReader(f))
    account=load('account.json')
    stages=rows('actions.csv')
    if not any(r['action'] in KEYS for r in stages):return None
    proof=load('verification.json') if (path/'verification.json').is_file() else {}
    gate=proof.get('search_gate') or {}
    timing=split(stages,account['scanned_to'],gate.get('verified',False))
    if gate.get('verified'):
        check((gate['requested'],gate['until'])==(timing['asked_back'],timing['close']),'Admission clock mismatch')
    linked=[]
    if (path/'vehicles.csv').is_file():
        linked=[(int(r['first']),int(r['last'])) for r in rows('vehicles.csv') if r['phase']=='borrowed' and r['linked']=='1']
        check(all(timing['open']<=a<b<=(timing['close'] or timing['end']) for a,b in linked),'Trip outside operating interval')
    return dict(run=path.name,screen=account['screen_result'],confirmed_gate=int(bool(gate.get('verified'))),
        **timing,linked=account['linked'],first_linked=min((a for a,b in linked),default=None),
        last_linked=max((b for a,b in linked),default=None))

def main(root):
    data=[analyse(file.parent) for file in sorted(root.glob('*/actions.csv')) if (file.parent/'account.json').exists()]
    records=[r for r in data if r]
    with (root/'exchange_times.csv').open('w',encoding='utf8',newline='') as f:
        out=DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(records)
    for r in records:
        if r['accepting'] is not None:
            print(r['run'],r['closed_out'],r['accepting'],r['drain'],r['closed_back'],r['accepting_pct'],r['screen'])

if __name__=='__main__':main(BASE)
