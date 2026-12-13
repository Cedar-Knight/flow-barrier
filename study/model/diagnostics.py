"""Read geometry and lane-use diagnostics from the commissioning runs. No timing scores."""
from pathlib import Path
import argparse
import csv
import re
import shutil
from game_audit import ROOT, groups, require

FOLDER = ROOT/'study/data/diagnostics'
DEV = {'path_loss':('probe-rejected01',()),'overlap':('probe-rejected02',(581,)),
       'geometry1':('diagnose1',(581,582,583,584)), 'baseline_error':('diagnose2',()),
       'geometry2':('diagnose3',(585,586,587,588))}


def plans(folder):
    from merge import cases
    folder.mkdir(exist_ok=True,parents=True)
    for name in ('geometry1','geometry2'):
        _,labels=DEV[name]
        with (folder/(name+'.csv')).open('x',encoding='ascii',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(('seed','scene','rule','trip','direction','request'))
            for label in labels:
                for (_,scene,policy),rows in cases('probe'):
                    writer.writerows((label,scene,policy)+r for r in rows)


def freeze():
    for name,(raw,keys) in DEV.items():
        src=ROOT/'build/study'/raw
        dst=FOLDER/name
        require('Simulation terminated' in (src/'player.log').read_text(errors='replace'),'Active run')
        dst.mkdir(parents=True,exist_ok=False)
        with (dst/'run.txt').open('x',encoding='utf8',newline='\n') as f:
            for line in (src/'run.txt').read_text(encoding='utf-8-sig').splitlines():
                print(line.rstrip(),file=f)
        if keys:
            shutil.copyfile(src/'spacing.csv',dst/'spacing.csv')
            shutil.copyfile(src/'trips.csv',dst/'trips.csv')


def summarize():
    from merge import cases
    result={}
    for name,(raw,keys) in DEV.items():
        folder=FOLDER/name
        record=(folder/'run.txt').read_text(encoding='utf8')
        if not keys:
            failure='t=1360' if name=='path_loss' else 'Inconsistent origin after reversal'
            require('Bench FAILED' in record and failure in record and 'COMPLETE merge' not in record,
                    'Missing failed switch log')
            continue
        tag=re.findall(r'COMPLETE merge frame (\d+) checked trips (\d+)',record)
        require('FAILED' not in record and len(tag)==1 and int(tag[0][1])==len(keys)*2412,'Bad diagnostic record')
        measurements=groups(folder/'spacing.csv')
        trips=groups(folder/'trips.csv')
        require(len(measurements)==12*len(keys) and set(measurements)==set(trips),'Diagnostic coverage')
        for label in keys:
            rows=[]
            use=0
            for (_,scene,rule),requests in cases('probe'):
                k=label,scene,rule
                require(len(measurements[k])==1,'Missing spacing check')
                measured=measurements[k][0]
                require(measured['length_cm']==435 and measured['pair_frames']>0,'Car size or sampling')
                require(sorted((r['trip'],r['direction'],r['request']) for r in trips[k])==requests,
                        'Diagnostic demand')
                if scene=='peak' and rule=='aware':
                    use=sum(r['channel']==2 for r in trips[k])
                if len(keys)>1:
                    values=re.findall(f'Contact {label},{scene},{rule} '+r'same (\d+) other (\d+) approach (\d+) exit (\d+)',record)
                    require(len(values)==1,'Missing conflict trace')
                    same,other,start,end=map(int,values[0])
                    require(same+other==measured['overlap_frames'] and start+end<=same+other,'Conflict count')
                rows.append(measured)
            result[name+'_'+str(label)]=dict(min_cm=min(r['min_cm'] for r in rows),
                pairs=sum(r['pair_frames'] for r in rows), short=sum(r['overlap_frames'] for r in rows),
                failures=sum(r['overlap_frames']>0 for r in rows), peak_use=use)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    cmd=ap.add_mutually_exclusive_group()
    cmd.add_argument('--plans',type=Path)
    cmd.add_argument('--freeze',action='store_true')
    args=ap.parse_args()
    if args.plans:
        plans(args.plans)
    elif args.freeze:
        freeze()
    if not args.plans:
        print(summarize())
