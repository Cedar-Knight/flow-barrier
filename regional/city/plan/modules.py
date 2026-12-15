"""Length screen for a straight six-metre shift. No access to vehicle histories."""
from pathlib import Path
import os
import csv
import subprocess
import sys
import io
import tempfile
import numpy as np
from layouts import EVID,HERE,digest,rows,to_json,check,write_csv
sys.path.insert(0,str(HERE.parent/'spine'))
from build import configure,SOURCE

def lateral_profile(links):
    check(links>=2 and links%2==0,'Even link count required')
    u=1-np.abs(np.linspace(-1,1,links+1))
    t=np.arange(417)[:,None]/416
    def smooth(v):
        x=np.clip(v,0,1)
        return (10-15*x+6*x*x)*x*x*x
    return 6*(.92*smooth((t-.585*u*(1+u-u*u))/.415)+.08*smooth(t))

def geometry(links):
    z=lateral_profile(links)
    dz=np.diff(z,axis=1)
    if np.max(abs(dz))>=2:return False,None,None
    dx=np.sqrt(4-dz**2)
    x=np.column_stack([np.zeros(len(dx)),np.cumsum(dx,axis=1)])
    x-=x[:,[links//2]].copy()
    angle=float(np.max(np.abs(np.diff(np.degrees(np.arctan2(dz,dx)),axis=1))))
    travel=float(np.max(np.hypot(np.diff(x,axis=0),np.diff(z,axis=0))))
    check(np.max(abs(np.hypot(np.diff(x,axis=1),dz)-2))<1e-6 and
          np.max(abs(x+x[:,::-1]))<1e-6 and np.min(np.diff(z,axis=0))>=-1e-6,'Broken module geometry')
    return angle<10 and travel<.09,angle,travel

def compiled(sizes):
    # Compile isolated copies of the original solver. Only size, static bounds
    # and type names differ. Each Confirm() still runs on every pose.
    body=configure((SOURCE/'Articulation.cs').read_text(encoding='utf-8-sig'),6)
    check(body.startswith('using System;'),'Solver preamble changed')
    types=[];tests=[]
    for n in sizes:
        name='Link'+str(n)
        code=body.replace('using System;','').replace('Articulation',name)
        check(code.count('Count=136')==1 and code.count('136.000001')==2,'Solver size')
        types.append(code.replace('Count=136',f'Count={n}').replace('136.000001',f'{n}.000001'))
        tests.append(f'''try {{ Test{n}(); }}
            catch(TypeInitializationException e) {{
                if(e.InnerException==null || (e.InnerException.Message!="Motion envelope" &&
                   e.InnerException.Message!="Impossible hinge displacement")) throw;
                Console.WriteLine("{n},0,,");
            }}''')
        types.append(f'''partial class Lab {{
             [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
             static void Test{n}(){{
                var data=TidalBarrier.{name}.Table;
                double a=0,b=0;
                for(int i=0;i<=416;i++){{
                    data.Confirm(i);
                    a=Math.Max(a,data.JointAngle[i]); b=Math.Max(b,data.PeakTravel[i]);
                }}
                Console.WriteLine("{n},1,"+a.ToString("R")+","+b.ToString("R"));
             }}
        }}''')
    head='using System;\n'
    main='\npartial class Lab {static void Main(){System.Threading.Thread.CurrentThread.CurrentCulture=System.Globalization.CultureInfo.InvariantCulture;\n'
    source=head+'\n'.join(types)+main+'\n'.join(tests)+'\n}}'
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    with tempfile.TemporaryDirectory(prefix='tidal-modules-',dir=HERE.parents[2]/'build/regional/city') as d:
        path=Path(d)
        (path/'test.cs').write_text(source,encoding='utf8')
        cmd=[str(compiler),'/nologo','/target:exe','/out:test.exe','test.cs']
        subprocess.run(cmd,cwd=path,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        captured=subprocess.check_output([str(path/'test.exe')],cwd=path,creationflags=subprocess.CREATE_NO_WINDOW)
        return {int(n):(bool(int(p)),a,b) for n,p,a,b in csv.reader(io.StringIO(captured.decode('ascii')))}

def run():
    base=EVID/'siting/layouts'
    sizes=list(range(2,137,2))
    actual=compiled(sizes)
    results=[]
    for n in sizes:
        ok,a,t=geometry(n)
        valid,angle,travel=actual[n]
        check(valid==ok,'Disagreement at '+str(n))
        if valid:
            check(abs(a-float(angle))<1e-8 and abs(t-float(travel))<1e-8,'Plan and solver disagree')
        results.append(dict(links=n,length_m=2*n,required_m=2*n+56,passes=int(valid),
            peak_angle_deg=round(a,7) if a is not None else '',max_step_m=round(t,8) if t is not None else ''))
    choices=[i for i,(valid,a,t) in actual.items() if valid]
    minimum=min(choices)
    print('Minimum passing size',minimum,'links, lengths',minimum*2,minimum*2+56)
    streets=list(rows(base/'chains.csv'))
    recommendations=[]
    for r in streets:
        if r['candidate']!='1':continue
        available=float(r['length'])
        fit=[n for n in choices if 2*n+56<=available+.02]
        recommendations.append(dict(city=r['city'],segments=r['segments'],length=available,
            largest_links=max(fit,default=0),shortest_links=minimum if fit else 0,
            fits_136_links=int(136 in fit),fits_68_links=int(68 in fit),fits_any=int(bool(fit))))
    for name,data in [('profiles',results),('potential',recommendations)]:
        write_csv(base/(name+'.csv'),list(data[0]),(list(r.values()) for r in data))
    for k in ('fits_136_links','fits_68_links','fits_any'):print(k,sum(r[k] for r in recommendations))
    to_json(base/'solver.json',dict(solver=digest(SOURCE/'Articulation.cs'),links=sizes,
            minimum=minimum,step_count=416,apron_each_m=28,shift_m=6,independent_crosscheck=len(actual),
            interpretation='Straight pinned links in plan view only. Survey alignment, road access, rendering and traffic separately.'))

if __name__=='__main__':run()
