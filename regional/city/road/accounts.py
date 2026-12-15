"""Keep censored, refused, and successful attempts separate, including their vehicle fates."""
import argparse
import csv
from pathlib import Path
from collections import Counter,defaultdict
from prove import traversals,rows_out,check,rows,safety
from audit import audit,digest,RUNS,EVID,to_json,sound,isolation,inspect_log
from spacing import screen
from frontage import query_audit
from phases import validate_phases
from admission import admission
from conditions import weather

def policy(folder):
    if not ((folder/'repath.txt').exists() or (folder/'shadow.txt').exists()):return 'none'
    setting=folder/'eligibility.txt'
    if setting.is_file():
        name=setting.read_text().strip()
        check(name in ('Strict','Moving','Verified','Civil','Stable'),'Eligibility setting')
        return name
    # Before the policy became configurable it was fixed at compilation.
    source=next(r['sha256'].upper() for r in rows(folder/'versions.csv') if r['name']=='Repath.cs')
    if source=='BE9F311CDED7D6DABE2282A111B7CA23E414058D2A386B8B3E6AE36002326982':return 'Strict'
    if source=='EB0A92A3E6C407758EEB7F35DAE53F4D0D788257A8F305267850ED88FEC7FD48':return 'pilot'
    if source=='730AC5BE632A44DD0A6394D658CA6D7CD2EBD4FC040E30CF9E84407B26878BEC':return 'original'
    raise ValueError('Unknown eligibility implementation '+source)

def account(folder,output):
    shadow=(folder/'shadow.txt').is_file()
    log=(folder/'survey.log').read_text(encoding='utf8')
    control=list(rows(folder/'actions.csv'))
    checks=list(rows(folder/'checks.csv'))
    events={r['action']:int(r['tick']) for r in control}
    params=(folder/'street.txt').read_text(encoding='utf8').splitlines()
    planned=int((folder/'survey.txt').read_text().splitlines()[1])
    observed=int(checks[-1]['tick'])
    complete=('COMPLETE tick='+str(planned)+' ') in log and planned==observed
    if shadow:check(complete and not events and all(x['state']=='0' for x in checks),'Invalid control')
    original=complete and int(checks[-1]['state'])==0
    if original:proof=audit(folder)
    else:
        proof=dict(run=folder.name,complete=complete,restored=False,sound=sound(folder),desktop=isolation(folder),
            diagnostics=dict(inspect_log(folder)),files={p.name:digest(p) for p in folder.iterdir() if p.suffix in ('.csv','.txt','.bin','.log')})
    route=folder/'reroutes.csv'
    terminals={int(x['identity']):x for x in rows(folder/'terminals.csv')}
    actors=defaultdict(list)
    fleet=folder/'fleet.csv'
    special={r['id'] for r in rows(fleet) if r['name'] in ('Ambulance','Fire Truck','Police Car','Hearse')} if fleet.exists() else set()
    if route.is_file():
        for x in rows(route):actors[int(x['identity']),int(x['requested'])].append(x)
    status=[]
    for (ident,t),readings in sorted(actors.items()):
        item=readings[0]
        check(item['action']==('SHADOW' if shadow else 'REQUEST') and int(item['tick'])==t,'Response type')
        follow=readings[1:]
        full=len(follow)==8 and [int(row['tick'])-t for row in follow]==list(range(32,257,32))
        still=full and all(x['same']=='1' for x in follow)
        ends=terminals.get(ident)
        missing=not still and any(x['same']=='0' for x in follow)
        code='retained' if still else (ends or {}).get('status','lost') if missing else 'censored'
        dist='' if not ends or int(ends['distance10'])<0 or still else int(ends['distance10'])/10
        record=dict(requested=t,identity=ident,vehicle=item['vehicle'],initial_path=item['original'],
            service=int(item['model'] in special or bool(int(item['flags'])&192)),
            initial_target=item['target'],initial_distance=item['distance'],full=int(full),track=code,
            terminal_if_lost_m=dist,failed_samples=sum(x['same']=='1' and x['failed']=='1' for x in follow),
            od_changes=sum(x['same']=='1' and (x['new_target']!=item['target'] or x['new_source']!=item['source'] or
                x.get('current_ai_target')!=item.get('ai_target')) for x in follow),
            path_ready_at_256=int(still and follow[-1]['ready']=='1'),
            booked_at_256=int(still and follow[-1]['still_uses']=='1'))
        status.append(record)
    baseline='signal_control' if (folder/'signals.txt').is_file() else 'eligibility_only'
    service=sum(r['service'] for r in status)
    if policy(folder) in ('Stable','Civil'):check(not service,'Service vehicle on the reroute list')
    result=dict(run=folder.name,mode=baseline if shadow else 'repath' if (folder/'repath.txt').exists() else 'natural_drain',
        eligibility=policy(folder),service_vehicles=service if fleet.exists() else None,
        planned=planned,scanned_to=observed,completed=int(complete),original_at_end=int(original),
        end_state=int(control[-1]['new']) if control else int(checks[-1]['state']),
        drain=int((folder/'drain.txt').is_file()),
        dry=int((folder/'weather.txt').is_file()),reverse=int((folder/'reverse.txt').is_file()),
        request=int(params[2]),drop=int(params[4]),opened=events.get('OPEN'),restored=events.get('RESTORED'),
        cancelled=events.get('CANCEL_SAME_DIRECTION'),first_hold=next((int(e['tick']) for e in control if e['action']=='PROTECTED_HOLD'),None),
        no_signal_checks=sum(r['action']=='NO_SIGNAL' for r in control),checks=len(checks),
        requests=len(status),retained_256=sum(q['track']=='retained' for q in status),
        censored=sum(q['track']=='censored' for q in status),untracked=sum(q['track']=='untracked' for q in status),
        released=sum(q['track']=='released' for q in status),bookings_256=sum(q['booked_at_256'] for q in status),
        failed=sum(q['failed_samples']>0 for q in status),changed_target=sum(q['od_changes']>0 for q in status))
    result.update(gap=int((folder/'gap.txt').is_file()),withdrawn=events.get('WITHDRAW'),
        return_requested=events.get('ASK_RETURN'),return_withdrawn=events.get('RETURN_WITHDRAW'),
        actual_hold=(events['RETURN_WITHDRAW']-events['OPEN']) if 'RETURN_WITHDRAW' in events else None)
    if 'OPEN' in events:
        data=dict(request=events['WITHDRAW'],opened=events['OPEN'],hold=events.get('RETURN_WITHDRAW',observed)-events['OPEN'],
                  restored=events.get('RESTORED',planned+1))
        traces=[];ends=[]
        usage,witness=traversals(folder,list(rows(folder/'strip.csv')),data,traces,ends)
        rows_out(output/'endpoints.csv',ends)
        rows_out(output/'vehicles.csv',witness)
        rows_out(output/'samples.csv',traces)
        result.update(borrowed_moving=usage['borrowed']['moving'],borrowed_through=usage['borrowed']['through'],
            borrowed_connections=usage['borrowed']['connected'],linked=usage['borrowed']['linked'],opposed=usage['borrowed']['opposed'])
    else:result.update(borrowed_moving=None,borrowed_through=None,borrowed_connections=None,linked=None,opposed=None)
    rows_out(output/'followup.csv',status)
    rows_out(output/'actions.csv',control)
    rows_out(output/'strip.csv',list(rows(folder/'strip.csv')))
    result.update(site=' '.join(params[0].split()),hold=int(params[3]),
                  through=int((folder/'through.txt').exists()),curb=int((folder/'curb.txt').exists()),
                  separate=int((folder/'separate.txt').exists()),
                  signals=int((folder/'signals.txt').exists()),local_events=sum(q['interior'] for q in ends) if 'OPEN' in events else None,
                  proximity='unavailable',opposing_contact_ticks=None,opposing_contact_pairs=None)
    access=query_audit(folder)
    if access is not None:to_json(output/'access.json',access)
    if complete:
        matched=weather(folder)
        if matched:to_json(output/'conditions.json',matched)
        gate=admission(folder)
        if gate:
            to_json(output/'drain.json',gate)
            for f in ('drain.csv','admission.csv'):
                rows_out(output/f,list(rows(folder/f)))
        phases=validate_phases(folder)
        if phases is not None:to_json(output/'junctions.json',phases)
    if (folder/'footprints.csv').exists():
        spacing,contacts,coverage=screen(folder)
        result.update(proximity=coverage['scope'],opposing_contact_ticks=spacing.get(3,{}).get('opposing_overlap_pairs',0),
                      opposing_contact_pairs=spacing.get(3,{}).get('opposing_overlap_root_pairs',0))
        to_json(output/'proximity.json',spacing)
        to_json(output/'coverage.json',coverage)
        rows_out(output/'contacts.csv',contacts)
    if original and not shadow and 'WITHDRAW' in events:
        validated=safety(folder,allow_cancel=True)
        to_json(output/'guard.json',validated)
    to_json(output/'audit.json',proof)
    to_json(output/'account.json',result)
    return result

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--out',type=Path,default=EVID/'street')
    opt=cli.parse_args()
    reports=[]
    for name in opt.names:
        check(name.replace('-','').replace('_','').isalnum(),'Run label')
        result=account(RUNS/name,opt.out/name)
        reports.append(result)
        print(name,*(result[k] for k in ('completed','original_at_end','opened','restored','requests','retained_256','borrowed_connections')))
    rows_out(opt.out/'attempts.csv',reports)
if __name__=='__main__':main()
