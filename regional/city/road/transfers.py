"""Audit mid-corridor lane changes independently of full passage qualification.

Use either orientation of the four links. A transfer is a consecutive pair
of eight-tick lane assignments through a junction inside the divider span.
It is not evidence of a collision.
"""
import argparse
import json
import numpy as np
from prove import rows,rows_out,read_vehicles,check,digest,EVID,RUNS
from inside import SEG

def detect(data,start,stop,loan=7):
    check(loan in (6,7),'Unsuitable inner slot')
    mask=(data['t']>start)&(data['t']<=stop)&np.isin(data['segment'],SEG)
    z=data[mask]
    # Sort on lifetime and observation time. Vehicle slots may be reused.
    z=z[np.lexsort((z['t'],z['identity']))]
    left=z[:-1];right=z[1:]
    def interior(r):return (r['x10']>=-7110)&(r['x10']<=-4390)
    valid=(left['identity']==right['identity'])&((right['t']-left['t'])==8)&(left['slot']!=right['slot'])
    pair=valid&((left['slot']==loan)|(right['slot']==loan))&(interior(left)|interior(right))
    pair&=np.isin(left['slot'],[4,5,6,7])&np.isin(right['slot'],[4,5,6,7])
    return zip(left[pair],right[pair])

def account(name):
    p=EVID/'street'/name
    run=RUNS/name
    info=json.loads((p/'account.json').read_text())
    west=(run/'reverse.txt').is_file()
    loan,donor=(6,4) if west else (7,5)
    order=tuple(map(int,info['site'].split()))
    check(order==(SEG[::-1] if west else SEG) and info['completed'] and info['opened'],'Wrong road or phase')
    check(bool(info.get('reverse',False))==west and
          all(int(r['slot'])==loan for r in rows(run/'strip.csv')),'Loan orientation')
    until=next((int(r['tick']) for r in rows(run/'actions.csv') if r['action']=='RETURN_WITHDRAW'),info['planned'])
    check('return_withdrawn' not in info or (info['return_withdrawn'] or info['planned'])==until,'End of loan')
    audit=json.loads((p/'audit.json').read_text())
    for k in ('cars.bin','life.csv','fleet.csv'):
        check(audit['files'][k]==digest(run/k),'Source mismatch '+k)
    models={int(r['id']):r['name'] for r in rows(run/'fleet.csv')}
    lives={int(r['identity']):models[int(r['model'])] for r in rows(run/'life.csv') if r['kind']=='enter'}
    observed=read_vehicles(run)
    details=[]
    for prior,later in detect(observed,int(info['opened']),int(until),loan):
        ident=int(prior['identity'])
        check(ident>0 and prior['vehicle']==later['vehicle'],'Invalid lifetime')
        details.append(dict(run=name,identity=ident,model=lives[ident],vehicle=int(prior['vehicle']),t=prior['t'],end=later['t'],
            approach=int(prior['segment']),slot_a=int(prior['slot']),departure=int(later['segment']),slot_b=int(later['slot']),
            x0=prior['x10']/10,z0=prior['z10']/10,x1=later['x10']/10,z1=later['z10']/10,
            path_before=prior['path'],path_after=later['path']))
    evidence=p/'verification.json'
    if evidence.exists():
        result=json.loads(evidence.read_text())
        if 'internal_access' in result:
            check(result['internal_access']['traffic']['loan_transfers']==len(details),'Transfer checks disagree')
    users=[r for r in rows(p/'vehicles.csv') if r['phase']=='borrowed']
    drivers={r['identity'] for r in details}
    summary=dict(run=name,loan_slot=loan,reverse=int(west),turn_limit=int((run/'turn-limit.txt').exists()),channel=info.get('channel',0),result=info['screen_result'],
        opened=info['opened'],last=until,touched=len(users),linked=info['linked'],
        transfers=len(details),lifetimes=len(drivers),into_loan=sum(r['slot_b']==loan for r in details),
        from_loan=sum(r['slot_a']==loan for r in details),involving_opposite=sum(donor in (r['slot_a'],r['slot_b']) for r in details))
    return summary,details

def build(labels):
    summaries=[];transfers=[]
    for name in labels:
        check(name.isalnum(),'Invalid name')
        stats,events=account(name)
        summaries.append(stats);transfers+=events
        print(name,stats['linked'],stats['lifetimes'],stats['involving_opposite'])
    rows_out(EVID/'street/transfers.csv',summaries)
    rows_out(EVID/'street/transfer_events.csv',transfers)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    build(cli.parse_args().names)
