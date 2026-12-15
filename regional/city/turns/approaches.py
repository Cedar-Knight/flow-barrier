"""Localise opposing envelopes on the test road without removing failed attempts."""
import argparse
from collections import Counter
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from prove import EVID,RUNS,check,digest,rows,rows_out

def model(folder):
    names={int(r['id']):r['name'] for r in rows(folder/'fleet.csv')}
    life={}
    for r in rows(folder/'life.csv'):
        ident=int(r['identity']);when=int(r['tick'])
        if r['kind']=='enter':
            life[ident]=[int(r['id']),when,1<<30,names[int(r['model'])]]
        elif r['kind']=='exit':life[ident][2]=when
        else:raise ValueError('Unexpected vehicle event')
    def find(slot,tick):
        entries=[(k,r[3]) for k,r in life.items() if r[0]==slot and r[1]<=tick<r[2]]
        check(len(entries)==1,'Missing or ambiguous observation lifetime')
        return entries[0]
    return find

def analyse(name):
    local=EVID/'street'/name;folder=RUNS/name
    info=json.loads((local/'account.json').read_text())
    check(info['completed'] and info['site']=='35778 5620 35006 2739' and
          info['proximity']=='all_assigned','Road or coverage differs')
    proof=json.loads((local/'audit.json').read_text())
    for item in ['life.csv','fleet.csv','footprints.csv']+(['junctions.csv'] if info['signals'] else []):
        check(digest(folder/item)==proof['files'][item],'Raw evidence changed')
    flags={int(r['tick']):int(r['permitted']) for r in rows(folder/'junctions.csv') if r['node']=='17368'} if info['signals'] else {}
    users=[];contacts=[]
    if info['opened']:
        users=[r for r in rows(local/'vehicles.csv') if r['phase']=='borrowed']
        if (local/'contacts.csv').exists():
            contacts=[r for r in rows(local/'contacts.csv') if r['state']=='3' and r['opposing']=='1'
                      and int(r['overlap_pair_samples'])]
    linked=Counter(int(v['entry']) for v in users if int(v['linked']))
    check(sum(linked.values())==int(info['linked'] or 0),'Unexplained linked crossing')
    events=[]
    if contacts:
        lookup=model(folder)
        for c in contacts:
            t=int(c['tick'])
            a,own=lookup(int(c['ego_root']),t)
            b,other=lookup(int(c['other_root']),t)
            driver=[v for v in users if int(v['identity'])==a]
            check(len(driver)<=1,'Ambiguous entry')
            r=driver[0] if driver else {}
            events.append(dict(run=name,tick=t,signal_at=t//8*8 if info['signals'] else None,
                permitted_arm=flags[t//8*8] if info['signals'] else None,
                driver=a,model=own,entry=r.get('entry'),lane=r.get('entry_lane'),linked=r.get('linked'),
                other=b,other_model=other,along_m=c['at_chord_m'],gap_m=c['gap_m'],samples=c['overlap_pair_samples'],
                first=c['first_overlap'],last=c['last_overlap']))
    check(sum(int(e['samples']) for e in events)==int(info['opposing_contact_ticks'] or 0),
          'Overlap sample accounting')
    stats=dict(run=name,manual_phases=info['signals'],turn_limit=int((folder/'turn-limit.txt').exists()),result=info['screen_result'],
        open=info['opened'],withdraw=next((int(r['tick']) for r in rows(local/'actions.csv') if r['action']=='RETURN_WITHDRAW'),None),
        linked=sum(linked.values()),straight=linked[16012],
        side=linked[16519],other=sum(n for k,n in linked.items() if k not in (16012,16519)),
        opposing_pairs=len(events),opposing_samples=sum(int(r['samples']) for r in events))
    return stats,events

def build(names):
    out=EVID/'street'
    cases=[];contacts=[]
    check(len(set(names))==len(names),'Duplicate road experiment')
    for label in names:
        check(label.isalnum(),'Unknown experiment')
        row,items=analyse(label)
        cases.append(row);contacts+=items
        print(label,row['result'],row['straight'],row['side'],row['opposing_samples'])
    rows_out(out/'approaches.csv',cases)
    rows_out(out/'approach_events.csv',contacts)
    for e in contacts:print(e)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    build(cli.parse_args().names)
