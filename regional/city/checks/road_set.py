"""Rebuild a complete street ledger, including cancellations and truncated trials."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from prove import check,rows,rows_out,to_json,RUNS,EVID,examine
from accounts import account
import holds,stock,inside,articulated

def result(folder,out):
    x=account(folder,out)
    actions={q['action']:int(q['tick']) for q in rows(folder/'actions.csv')}
    probes=sorted({int(q['tick']) for q in rows(folder/'routes.csv')})
    restored=actions.get('RESTORED')
    x['after_return_ticks']=x['scanned_to']-restored if restored else None
    x['rail_contacts']=None
    x['rail_approved']=None
    x['unknown_approach']=None
    x['probes']=len(probes)
    x['lane_refresh']=int((folder/'refresh.txt').is_file())
    x['parked_lost_next']=x['curb_lost_32']=None
    if x['completed'] and (x['cancelled'] or x['restored'] and x['after_return_ticks']>=32):
        if x['lane_refresh']:
            item=stock.review(folder,out)
            x['parked_lost_next']=item['lost_next_tick']
        if (folder/'curb-freeze.txt').exists():
            records=list(rows(folder/'curb.csv'))
            states={int(v['tick']):int(v['state']) for v in rows(folder/'checks.csv')}
            info=inside.parking(records,states,actions['WITHDRAW'],x['restored'] or x['cancelled'])
            x['curb_lost_32']=info['first_32_removals']
            rows_out(out/'curb.csv',records)
            to_json(out/'curb.json',info)
    x['return_probe']=int((restored+128) in probes) if restored else None
    if x['completed'] and (folder/'owners.csv').is_file() and (folder/'fleet.csv').exists():
        holds.analyse(folder,out)
    if x['mode'] in ('eligibility_only','signal_control'):
        status='control'
    elif not x['completed']:
        status='truncated'
    elif not x['original_at_end']:
        if (folder/'rail.txt').exists():
            item=articulated.review(folder,out,list(rows(folder/'strip.csv')),x['planned'],True)
            x['rail_contacts']=item['body']['contacts']
            x['rail_approved']=0
            if x['end_state']==3:
                access=inside.audit(folder,out,dict(frames=x['planned']),True)
                if 'parking' in access:x['curb_lost_32']=access['parking']['first_32_removals']
                to_json(out/'partial_access.json',access)
        status='ended_borrowed' if x['end_state']==3 else 'ended_closed'
    elif x['cancelled']:
        if (folder/'rail.txt').exists():
            item=articulated.cancelled(folder,out,list(rows(folder/'strip.csv')),x['planned'])
            rows_out(out/'routes.csv',list(rows(folder/'routes.csv')))
            if (folder/'arrivals.txt').exists():
                import arrivals
                policy=arrivals.review(folder,out,inside.SEG)
                check(policy['restored'],'Access policy still active after cancellation')
                to_json(out/'cancelled_curb.json',policy)
            x['rail_contacts']=item['body']['contacts']
            x['rail_approved']=0
        status='cancelled'
    elif not x['opened']:
        status='never_opened'
    elif not x['restored']:
        status='not_returned'
    elif not x['return_probe'] and x['after_return_ticks']<128:
        status='short_followup'
    else:
        verification=examine(folder,out)
        if 'rail' in verification:
            x['rail_contacts']=verification['rail']['body']['contacts']
            x['rail_approved']=int(verification['rail']['verified'])
        if 'side_turn' in verification:
            x['unknown_approach']=verification['side_turn']['unknown_approach']
        if verification['mechanism_verified']:
            status='passed'
        elif not verification['mechanical_sequence_and_traffic']:
            status='traffic_or_route'
        elif not verification['expanded_screen']:
            status='earlier_screen'
        elif not verification['movement_screen_passed']:
            status='movement_flag'
        elif not verification['upstream_followup_passed']:
            status='lost_followup'
        elif not verification['search_gate_passed']:
            status='admission_flag'
        elif verification.get('side_turn',{}).get('verified') is False:
            status='turn_flag'
        elif verification.get('west_inlet',{}).get('verified') is False:
            status='inlet_flag'
        elif verification.get('rail',{}).get('verified') is False:
            status='rail_flag'
        elif verification.get('internal_access',{}).get('verified') is False:
            status='crossing_flag'
        elif verification.get('parked_retention',{}).get('verified') is False:
            status='parked_flag'
        else:raise ValueError('Missing refusal code')
    x['screen_result']=status
    x['turn_limit']=int((folder/'turn-limit.txt').is_file())
    x['west_inlet']=int((folder/'west-inlet.txt').is_file())
    x['rail']=int((folder/'rail.txt').is_file())
    x['rail_profile']=(folder/'rail.txt').read_text().strip() if x['rail'] else ''
    x['end_guard']=int((folder/'end-guard.txt').is_file())
    x['arrival_gate']=int((folder/'arrivals.txt').is_file())
    x['departure_gate']=int((folder/'departures.txt').is_file())
    x['film']=int((folder/'film.txt').is_file())
    x['channel']=int((folder/'channel.txt').is_file())
    x['curb_freeze']=int((folder/'curb-freeze.txt').is_file())
    if x['rail_profile']=='bow-v4':
        from cache_bypass import archive
        archive(folder,out.parents[1])
    to_json(out/'account.json',x)
    return x

def discover(base,names=()):
    for folder in sorted(base.iterdir()):
        if names and folder.name not in names:continue
        spec=folder/'lab.txt'
        if not spec.is_file() or spec.read_text().splitlines()[0]!='Street':continue
        check((folder/'save-check.txt').is_file(),folder.name+' has not exited')
        yield folder

def build(base,out,names):
    data=[]
    for folder in discover(base,names):
        item=result(folder,out/folder.name)
        print(item['run'],item['screen_result'],item['linked'],flush=True)
        data.append(item)
    check(data and (not names or {x['run'] for x in data}==set(names)),'Missing street trials')
    if not names:rows_out(out/'attempts.csv',data)
    print('Street runs',len(data),'passes',[x['run'] for x in data if x['screen_result']=='passed'])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('names',nargs='*',help='Recheck a subset without rewriting the full index')
    parser.add_argument('--runs',type=Path,default=RUNS)
    parser.add_argument('--out',type=Path,default=EVID/'street')
    args=parser.parse_args()
    build(args.runs,args.out,args.names)
