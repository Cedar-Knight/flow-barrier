"""Cross-check side-turn restrictions against TM:PE snapshots and traffic."""
from audit import check,rows

ORIGINAL={95003,78764,90235,209497}
UTURN=20697
SOURCE=45197
FIRST=39395
THROUGH=53007
NODE=17368

def transitions(table):
    return {(int(r['lane']),int(r['target'])) for r in table if int(r['node'])==NODE}

def review(journal,actions,original,borrowed,restored,passages):
    opened=int(actions['OPEN'])
    withdrawn=int(actions['RETURN_WITHDRAW'])
    expected=[(0,'BASE'),(opened,'ON')]+[(t,'SAMPLE') for t in range(opened+32,withdrawn+1,32)]+[(withdrawn,'OFF')]
    check(withdrawn>opened and [(int(r['tick']),r['event']) for r in journal]==expected,'Turn coverage')
    check(len({int(r['uturn_rule']) for r in journal})==1,'U-turn rule changed')
    for r in journal:
        check(tuple(int(r[k]) for k in ('node','source','borrow'))==(NODE,SOURCE,FIRST),'Unknown turn')
        linked=r['event'] in ('ON','SAMPLE')
        check(int(r['connected'])==int(linked) and int(r['owned'])==4*int(linked),'Unexpected connector ownership')
        if linked:check(int(r['targets'])==4 and not int(r['into_loan']),'Unexpected turn readback')
    def targets(edges):
        return {b for a,b in edges if a==SOURCE}
    old=targets(original)
    check(old==ORIGINAL|{UTURN} and targets(restored)==old,'Changed default turns')
    during=targets(borrowed)
    eligible={a for a,b in borrowed if b==FIRST}
    people=[r for r in passages if r['phase']=='borrowed']
    side_users=sum(int(r['entry_lane'])==SOURCE for r in people)
    through_users=sum(int(r['entry_lane'])==THROUGH and int(r['linked']) for r in people)
    unassigned=sum(not int(r['entry_lane']) for r in people)
    graph=THROUGH in eligible and SOURCE not in eligible and ORIGINAL<=during<=old
    return dict(scans=len(expected)-3,source=SOURCE,blocked_target=FIRST,targets_before=sorted(old),
        targets_during=sorted(during),targets_after=sorted(targets(restored)),entries_during=sorted(eligible),
        explicit_side_uturn_during=UTURN in during,observed_side_users=side_users,linked_straight_users=through_users,
        unknown_approach=unassigned,snapshot_passed=graph,
        verified=bool(graph and side_users==0 and through_users>0 and unassigned==0))

def side_turn(folder,individual):
    opt=folder/'turn-limit.txt'
    log=folder/'side-turn.csv'
    if not opt.exists():
        check(not log.exists(),'Undeclared connector test')
        return None
    check(opt.read_text().strip()=='side-v1' and log.is_file(),'Incomplete connector test')
    times={r['action']:int(r['tick']) for r in rows(folder/'actions.csv')}
    check('OPEN' in times and 'RETURN_WITHDRAW' in times,'Missing connector interval')
    stages=[transitions(rows(folder/('turns'+suffix+'.csv'))) for suffix in ('','-borrowed','-end')]
    return review(list(rows(log)),times,*stages,individual)
