"""Read-only staging check for the four original Fix the Traffic finalists."""
from pathlib import Path
import json
import sys
import numpy as np
from modules import HERE,EVID,check,rows,digest,write_csv,to_json,lateral_profile
from audit import RUNS

NETWORK=HERE.parents[1]/'data/fix'
BASE=EVID/'siting/layouts'
OUT=EVID/'siting/alignment'

def travel_order(all_lanes,segments,nodes):
    lanes=[]
    for sid,src,dst in zip(segments,nodes[:-1],nodes[1:],strict=True):
        left,right=[],[]
        for r in all_lanes[sid]:
            if abs(abs(float(r['lateral']))-4.5)>.1:continue
            a,b=map(int,(r['a'],r['b']))
            check({a,b}=={src,dst} and float(r['width'])==3 and r['passenger']=='1','Unexpected section')
            points=np.array([[float(r[k+axis]) for axis in 'xyz'] for k in 'pqrs'])
            if a==src:left.append((r,points))
            else:right.append((r,points[::-1]))
        check(len(left)==len(right)==1,'Ambiguous inner lanes')
        lanes.append((left[0],right[0]))
    return lanes

def shapes(lanes,n):
    # P,Q,R,S are already recorded in traffic order, including inverted links.
    u=np.linspace(0,1,n+1)
    weights=np.stack([(1-u)**3,3*u*(1-u)**2,3*(1-u)*u*u,u**3],1)
    lines=[]
    for side in (0,1):
        parts=[weights@pair[side][1] for pair in lanes]
        for a,b in zip(parts,parts[1:]):check(np.linalg.norm(a[-1]-b[0])<.01,'Disconnected inner geometry')
        lines.append(np.concatenate([p[:-1] for p in parts]+[parts[-1][-1:]]))
    return np.array(lines)

class Survey:
    def __init__(self,lanes):
        axis=lanes[:,-1].mean(0)-lanes[:,0].mean(0)
        axis[1]=0
        check(np.linalg.norm(axis)>1,'No horizontal span')
        axis/=np.linalg.norm(axis)
        self.axes=np.array([axis,[0,1,0],[-axis[2],0,axis[0]]])
        self.origin=lanes[:,0].mean(0)*[1,0,1]
        self.inner=(lanes-self.origin)@self.axes.T
        check(np.min(np.diff(self.inner[:,:,0],axis=1))>0,'Lane folds back')
        self.first,self.last=max(self.inner[:,0,0]),min(self.inner[:,-1,0])
        self.mid=(self.first+self.last)/2
        self.length=self.last-self.first
        check(self.length>0,'No common interval')
        mesh=np.linspace(self.first,self.last,1025)
        sep=self.section(mesh,1,2)-self.section(mesh,0,2)
        check(sep.min()>8 and sep.max()<10,'Unexpected donor orientation')
        self.lo,self.hi=sep.min(),sep.max()
        self.residual=np.abs(self.centre(mesh,2)).max()
    def section(self,x,side,k):
        return np.interp(x,self.inner[side,:,0],self.inner[side,:,k])
    def centre(self,x,k):
        return .5*(self.section(x,0,k)+self.section(x,1,k))
    def place(self,x,shift):
        return np.stack([x,self.centre(x,1),self.centre(x,2)+shift],axis=-1)
    def solve(self,links):
        shift=lateral_profile(links)
        check(links*2+56<=self.length+.02,'Approach space')
        pins=np.empty((*shift.shape,3))
        mid=links//2
        pins[:,mid]=self.place(np.full(len(shift),self.mid),shift[:,mid])
        for sign in (-1,1):
            for j in range(mid+sign,mid*(1+sign)+sign,sign):
                prev=pins[:,j-sign]
                low=np.zeros(len(shift));high=low+2.
                # Solve the rigid link constraint in world distance. Vertical
                # grade and sideways chord error both consume axial reach.
                for _ in range(30):
                    trial=(low+high)*.5
                    xyz=self.place(prev[:,0]+sign*trial,shift[:,j])
                    closer=np.sum((xyz-prev)**2,axis=-1)<4
                    low=np.where(closer,trial,low)
                    high=np.where(closer,high,trial)
                pins[:,j]=self.place(prev[:,0]+sign*(low+high)*.5,shift[:,j])
        apron=min(pins[:,:,0].min()-self.first,self.last-pins[:,:,0].max())
        check(apron>=28-.02,'Projection exceeds approach')
        final=pins[-1,:,2]-self.section(pins[-1,:,0],1,2)
        return pins@self.axes+self.origin,float(apron),float(final.min()),float(final.max())

def inspect(pins):
    links=np.diff(pins,axis=1)
    length=np.linalg.norm(links,axis=-1)
    error=np.max(np.abs(length-2))
    check(error<1e-7,'Rigid link mismatch')
    axis=links/length[:,:,None]
    angles=np.rad2deg(np.arccos(np.clip(np.sum(axis[:,:-1]*axis[:,1:],axis=2),-1,1)))
    change=np.linalg.norm(np.diff(pins,axis=0),axis=2)
    ti,qi=np.unravel_index(angles.argmax(),angles.shape)
    tk,qk=np.unravel_index(change.argmax(),change.shape)
    return dict(peak_deg=round(float(angles.max()),7),max_step_m=round(float(change.max()),8),
                angular_pose=int(ti),angular_joint=int(qi+1),step_from=int(tk),step_joint=int(qk),
                error_nm=round(float(error)*1e9,4),kinematics=int(angles.max()<10 and change.max()<.09))

def evaluate():
    candidates=[r for r in rows(HERE/'streets.csv') if r['screen']=='test']
    check(len(candidates)==4,'Shortlist changed')
    profile=[int(r['links']) for r in rows(BASE/'profiles.csv') if r['passes']=='1']
    options={frozenset(map(int,q['segments'].split())):q for q in rows(BASE/'potential.csv') if q['city']=='fix'}
    lanes={int(s):[] for item in candidates for s in item['segments'].split()}
    for lane in rows(NETWORK/'lanes.csv'):
        s=int(lane['segment'])
        if s in lanes:lanes[s].append(lane)
    geometry=[];results=[];proof=[];benchmark={}
    for site,q in enumerate(candidates):
        for sign in (1,-1):
            seg=list(map(int,q['segments'].split()))[::sign]
            ids=list(map(int,q['nodes'].split()))[::sign]
            nominal=options[frozenset(seg)]
            raw=travel_order(lanes,seg,ids)
            for link,pair in enumerate(raw):
                for side,(lane,points) in enumerate(pair):
                    geometry.append([site,sign,link,side,seg[link],lane['slot'],lane['id'],*points.flatten()])
            coarse,fine=(Survey(shapes(raw,n)) for n in (64,128))
            size=max((m for m in profile if m<=int(nominal['largest_links']) and 2*m+56<=fine.length+.02),default=0)
            for measure in ([size,size-2] if site==0 else [size]):
                check(measure==0 or measure in profile,"Invalid alternative")
                info=dict(site=site,direction=sign,segments=' '.join(map(str,seg)),nominal_m=float(nominal['length']),
                          nominal_links=int(nominal['largest_links']),overlap_m=round(float(fine.length),5),
                          links=measure,chord_residual_m=round(float(fine.residual),6),
                          min_separation_m=round(float(fine.lo),6),max_separation_m=round(float(fine.hi),6))
                if measure:
                    pins,free,low,high=fine.solve(measure)
                    error=np.linalg.norm(pins-coarse.solve(measure)[0],axis=-1)
                    info.update(apron_m=round(free,6),far_min_m=round(low,6),far_max_m=round(high,6),
                                resample_mm=round(float(error.max()*1000),5),**inspect(pins))
                    snapshots={0,104,208,312,416,info['angular_pose'],info['step_from'],info['step_from']+1}
                    for t in sorted(snapshots):
                        for i,p in enumerate(pins[t]):
                            proof.append([site,sign,measure,t,i,*(f'{v:.10f}' for v in p)])
                    if site==3 and sign==1:
                        src=RUNS/'line05/pins.csv'
                        recorded=json.loads((EVID/'street/line05/rail.json').read_text())
                        check(recorded['files']['pins.csv']==digest(src),'Shift reference')
                        source=np.loadtxt(src,delimiter=',',skiprows=1).reshape(417,137,5)
                        check(np.all(source[:,:,0]==np.arange(417)[:,None]) and
                              np.all(source[:,:,1]==np.arange(137)),'Wrong reference order')
                        residual=np.linalg.norm(source[:,:,2:]-pins,axis=2)
                        benchmark=dict(source='line05',joints=int(residual.size),max_mm=round(float(residual.max()*1000),4),
                                       p95_mm=round(float(np.percentile(residual,95)*1000),4),sha256=digest(src))
                results.append(info)
    fields=list(dict.fromkeys(k for r in results for k in r))
    write_csv(OUT/'summary.csv',fields,([r.get(k,'') for k in fields] for r in results))
    write_csv(OUT/'points.csv',['site','direction','link','donor','segment','slot','lane']+
              [k+a for k in 'pqrs' for a in 'xyz'],geometry)
    write_csv(OUT/'exposures.csv','site direction links pose joint x y z',proof)
    sources=[HERE/'alignment.md',HERE/'streets.csv',NETWORK/'lanes.csv',BASE/'potential.csv',BASE/'profiles.csv']
    to_json(OUT/'audit.json',dict(sources={s.name:digest(s) for s in sources},reference=benchmark,
            files={p.name:digest(p) for p in sorted(OUT.glob('*.csv'))}))
    for r in results:
        print(*(r.get(k,'-') for k in ('site','direction','nominal_links','links','overlap_m','apron_m',
              'chord_residual_m','peak_deg','max_step_m','resample_mm','kinematics')))
    print(benchmark)

if __name__=='__main__':evaluate()
