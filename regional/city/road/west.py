"""Replicate the turn and passage checks at the inlet to the westbound loan."""
from audit import check,rows

JUNCTION=24701
SOURCE=43794
OUTER=136221
FIRST=65336
ORDINARY={208320,102673,25061,155095}

def review(log,events,graphs,passages):
    start,stop,end=(int(events[k]) for k in ('OPEN','ASK_RETURN','RETURN_WITHDRAW'))
    check(start<stop<end and start%32==stop%32==end%32==0,'Inlet phase clocks')
    expected=[(0,'BASE'),(start,'ON')]+[(t,'SAMPLE') for t in range(start+32,stop+1,32)]
    expected+=[(stop,'OFF')]+[(t,'DRAIN') for t in range(stop+32,end+1,32)]
    check([(int(r['tick']),r['event']) for r in log]==expected,'Inlet observation schedule')
    check(len({r['uturn'] for r in log})==1,'Inlet U-turn permission')
    for r in log:
        check(tuple(int(r[k]) for k in ('node','source','loan'))==(JUNCTION,SOURCE,FIRST),'Inlet geometry')
        on=r['event'] in ('SAMPLE','ON')
        check(int(r['inner'])==int(r['owned'])==int(on) and int(r['outer'])==0 and
              (not on or int(r['connected'])==1),'Missing single-lane assignment')
    def turns(edges,key):return {target for lane,target in edges if lane==key}
    a,b,c=graphs
    check(a and a==c and turns(a,SOURCE)==turns(a,OUTER)==ORDINARY,'Inlet not restored')
    target=turns(b,SOURCE)
    outer=turns(b,OUTER)
    approach={lane for lane,goal in b if goal==FIRST}
    eligible=target=={FIRST} and outer==ORDINARY and approach.intersection({SOURCE,OUTER})=={SOURCE}
    users=[r for r in passages if r['phase']=='borrowed']
    linked=sum(int(r['linked']) for r in users if int(r['entry_lane'])==SOURCE)
    unknown=sum(int(r['entry_lane'])!=SOURCE for r in users)
    return dict(start=start,stop=stop,end=end,reads=(stop-start)//32,drain_reads=(end-stop)//32,
                inner_during=sorted(target),outer_during=sorted(outer),entries_during=sorted(approach),
                ordinary=sorted(ORDINARY),linked_inner=linked,other_or_unknown=unknown,
                snapshot_passed=eligible,verified=eligible and linked>0 and unknown==0)

def inlet(folder,passages):
    opt=folder/'west-inlet.txt'
    log=folder/'west.csv'
    if not opt.exists():
        check(not log.exists(),'Undeclared inlet')
        return None
    check(opt.read_text().strip()=='inner-v1' and (folder/'reverse.txt').exists(),'Wrong inlet profile')
    def snapshot(suffix):
        return {(int(r['lane']),int(r['target'])) for r in rows(folder/('turns'+suffix+'.csv'))
                if int(r['node'])==JUNCTION}
    times={r['action']:int(r['tick']) for r in rows(folder/'actions.csv')}
    return review(list(rows(log)),times,[snapshot(k) for k in ('','-borrowed','-end')],passages)
