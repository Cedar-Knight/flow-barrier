"""Separate retained path units, their reference holders and occupancy at sampled ticks."""
import argparse
from collections import defaultdict
from prove import rows,check,RUNS,EVID,rows_out

def snapshots(folder):
    fleet={int(r['id']):r['name'] for r in rows(folder/'fleet.csv')}
    ends={int(r['identity']):int(r['last_tick']) for r in rows(folder/'terminals.csv')}
    lives=defaultdict(list)
    for r in rows(folder/'life.csv'):
        if r['kind']!='enter':continue
        identity=int(r['identity'])
        lives[int(r['id'])].append((int(r['tick']),ends[identity],identity,fleet[int(r['model'])]))
    held=defaultdict(list)
    for r in rows(folder/'owners.csv'):held[int(r['tick'])].append(r)
    request=int((folder/'street.txt').read_text().splitlines()[2])
    samples=[]
    for q in rows(folder/'checks.csv'):
        t=int(q['tick'])
        if t%256 and t not in (32,request):continue
        raw=held.pop(t,[])
        units={r['unit'] for r in raw}
        check(len(units)==int(q['reservations']),f'Missing path units in {folder.name} at {t}')
        kinds=defaultdict(set)
        for r in raw:
            category=r['type']
            check(category in ('vehicle','person','line','orphan'),'Unknown path holder')
            key='unit' if category=='orphan' else 'id'
            kinds[category].add(int(r[key]))
        service=[];unknown=0
        for who in sorted(kinds['vehicle']):
            life=[(i,model) for lo,hi,i,model in lives[who] if lo<=t<=hi]
            check(len(life)<=1,'Overlapping vehicle lifetimes')
            if not life:unknown+=1
            elif life[0][1] in ('Police Car','Ambulance','Fire Truck','Hearse'):
                service.append(f'{who}/{life[0][0]} {life[0][1]}')
        samples.append(dict(run=folder.name,tick=t,state=q['state'],returning=q['returning'],
            physical=q['physical'],current=q['current'],path_units=len(units),references=len(raw),
            vehicle_slots=len(kinds['vehicle']),unlinked_slots=unknown,service_lifetimes=len(service),
            person_slots=len(kinds['person']),line_slots=len(kinds['line']),unclaimed_units=len(kinds['orphan']),
            service_slot_identity=' | '.join(service)))
    check(not held,'Unexpected path snapshot')
    return samples

def analyse(folder,out):
    data=snapshots(folder)
    rows_out(out/'holders.csv',data)
    for reverse in ['0','1']:
        block=[q for q in data if q['returning']==reverse and q['state'] in ('1','2') and q['path_units']]
        if block:
            q=block[-1]
            print(folder.name,'return' if int(reverse) else 'request',q['tick'],q['path_units'],q['vehicle_slots'],q['service_slot_identity'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('names',nargs='+')
    for name in p.parse_args().names:
        check(name.isalnum(),'Run label')
        analyse(RUNS/name,EVID/'street'/name)
