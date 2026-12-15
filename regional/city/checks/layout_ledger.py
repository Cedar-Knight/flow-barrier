"""Review the topology screen and reconstruct the hinge limits in plain Python."""
from pathlib import Path
from math import asin,degrees,sqrt,hypot
from depth_ledger import rows,value,check,digest

def peaks(n):
    check(n>=2 and n%2==0,'Use pairs of links')
    a=b=0.
    last=None
    def S(x):
        if x<0:return 0.
        if x>1:return 1.
        return x**3*(10-15*x+6*x*x)
    delays=[.585*(q+q*q-q**3) for q in [1.-2*j/n for j in range(n//2+1)]]
    for step in range(417):
        t=step/416
        z=[6*(.92*S((t-delay)/.415)+.08*S(t)) for delay in delays]
        x=[0.];prior=None
        for left,right in zip(z,z[1:]):
            dz=right-left
            if abs(dz)>=2:return None,None
            angle=degrees(asin(.5*dz))
            a=max(a,2*abs(angle) if prior is None else abs(angle-prior))
            x.append(x[-1]+sqrt(4-dz*dz))
            prior=angle
        if last is not None:
            b=max(b,max(hypot(x0-x1,y0-y1) for x0,x1,y0,y1 in zip(x,last[0],z,last[1])))
        last=x,z
    return a,b

def verify(folder):
    summary=value(folder/'solver.json')
    source=value(folder/'sources.json')
    check(all(digest(folder/n)==h for n,h in source['digests'].items()),'Screen record has changed')
    profiles=list(rows(folder/'profiles.csv'))
    check([int(p['links']) for p in profiles]==summary['links']==list(range(2,137,2)) and
          summary['step_count']==416 and summary['shift_m']==6 and summary['apron_each_m']==28,'Profile list')
    valid=set()
    for r in profiles:
        n=int(r['links'])
        check(int(r['length_m'])==2*n and int(r['required_m'])==2*n+56,'Required length')
        a,b=peaks(n)
        feasible=a is not None and a<10 and b<.09
        if feasible:valid.add(n)
        check(feasible==bool(int(r['passes'])),'Incorrect screen')
        if a is None:check(r['peak_angle_deg']==r['max_step_m']=='','Impossible link')
        else:check(abs(float(r['peak_angle_deg'])-a)<1e-7 and abs(float(r['max_step_m'])-b)<1e-8,'Wrong kinematics')
    check(min(valid)==summary['minimum'],'Minimum size')
    cities=list(rows(folder/'cities.csv'))
    streets=list(rows(folder/'chains.csv'))
    check({r['city'] for r in cities}==set(source['inputs'])==set('fix garden dam crew ferry'.split()),'City coverage')
    for c in cities:
        group=[s for s in streets if s['city']==c['city']]
        check(len(group)==int(c['chains']) and
              all(sum(int(r[key]) for r in group)==int(c[key]) for key in ('candidate','long_enough','shape','trial')),
              'Geometry totals')
    by={(r['city'],r['segments']):r for r in streets if r['candidate']=='1'}
    options=list(rows(folder/'potential.csv'))
    for opt in options:
        road=by.pop((opt['city'],opt['segments']))
        length=float(road['length'])
        check(abs(length-float(opt['length']))<.0001 and 2<=len(road['segments'].split())<=6 and
              road['shape']==road['two_donors_at_4_5m']==road['standard']=='1','Unscreened potential road')
        fit={n for n in valid if 2*n+56<=length+.02}
        check(tuple(int(opt[k]) for k in ('largest_links','shortest_links','fits_136_links','fits_68_links','fits_any'))==
              (max(fit,default=0),min(fit,default=0),int(136 in fit),int(68 in fit),int(bool(fit))),'Module fit')
    check(not by,'Missing road')
    print('Length check',len(cities),'maps',len(streets),'chains',len(options),'candidates',
          sum(int(r['fits_any']) for r in options),'long enough for some profile')

if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence/siting/layouts')
