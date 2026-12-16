"""Bind the local player to the verified replay. No network or game launch."""
import argparse
import json
from review import EVID,RUNS,rows,to_json,check,digest

def publish(rehearsal,clip,overview=None):
    path=EVID/'view'
    study=json.loads((EVID/'street/selection.json').read_text())
    a,b=study['control'],study['trial']
    check(all(x.isalnum() for x in (a,b,clip,rehearsal)),'Bad run identifier')
    pair=path/(b+'-'+a)
    spec=json.loads((pair/'maps.json').read_text())
    check(spec['names']==[a,b] and spec['comparison']['control']==a and spec['comparison']['trial']==b,'Wrong study pair')
    for name in (rehearsal,clip):
        proof=json.loads((path/name/'view.json').read_text())
        check(proof['group']=='A/B' and proof['sources']==[a,b] and proof['anchor']==spec['comparison']['middle'] and
              proof['study']==spec['comparison']['segments'] and proof['max_outside']==0,'Wrong or cropped view')
        check(proof['rehearsed_transport']==(name==rehearsal) and proof['renders']==(6 if name==rehearsal else 576),'Wrong capture class')
        check(proof['change_cells']==spec['shape'][1]*spec['shape'][2] and
              digest(RUNS/name/'changes.bin')==proof['changes_sha256'],'Missing change-layer audit')
        check(proof['max_position_m']<=.03 and proof['max_aim_delta']<=.0002,'Camera drift')
        for file,sha in spec['files'].items():
            check(digest(pair/file)==sha==digest(RUNS/name/file),'Inputs changed')
        check(digest(pair/'maps.json')==digest(RUNS/name/'maps.json'),'Metadata changed')
    movie=json.loads((path/clip/'video.json').read_text())
    check(movie['group']=='A/B' and movie['run']==clip and movie['decoded']==576 and
          digest(EVID.parents[2]/'output/Tidal-City-AB.mp4')==movie['video_sha256'],'Wrong video')
    manifest=dict(trial=b,control=a,rehearsal=rehearsal,clip=clip,maps_sha256=digest(pair/'maps.json'))
    if overview:
        check(overview.isalnum() and overview not in (rehearsal,clip),'Invalid overview label')
        receipt=json.loads((path/overview/'view.json').read_text())
        check(receipt['anchor']==32768 and receipt['sources']==[a,b] and receipt['rehearsed_transport'] and
              receipt['renders']==6 and receipt['max_outside']==0 and receipt['max_position_m']<=.03 and
              receipt['max_aim_delta']<=.0002 and receipt['overview']==digest(pair/'overview.json') and
              receipt['whole_map']==digest(RUNS/overview/'whole.bin') and
              receipt['changes_sha256']==digest(RUNS/rehearsal/'changes.bin'),'Whole-run proof')
        spec=json.loads((pair/'overview.json').read_text())
        for file,sha in spec['files'].items():
            check(digest(pair/file)==sha==digest(RUNS/overview/file),'Whole-run data changed')
        manifest.update(overview=overview,overview_sha256=receipt['overview'])
        if 'breakdown' in receipt:
            check(len(receipt['breakdown'])==2 and all(r['counts']==[spec['fewer'],spec['same'],spec['more']]
                  and min(r['match'])>.98 for r in receipt['breakdown']),'Breakdown player')
            direction=receipt['directions']
            check(direction['cells']==1024 and direction['faintest_ink_pixels']>=30 and
                  direction['file']==digest(pair/'directions.csv') and direction['details']==digest(pair/'directions.json')
                  and direction['display']==digest(path/overview/'direction-check.csv'),'Reader lost a direction cell')
            manifest.update(breakdown=True,directions_sha256=direction['file'],direction_spec=direction['details'])
        if 'intervention' in receipt:
            check(receipt['action_source']==digest(EVID/'street'/b/'actions.csv') and
                  [int(v) for v in (RUNS/overview/'intervention.txt').read_text().split()]==receipt['intervention'],
                  'Phase test changed')
            manifest.update(intervention=receipt['intervention'],action_source=receipt['action_source'])
        if 'scene' in receipt:
            scene=receipt['scene']
            check(scene['run'].isalnum() and scene['run'] not in (a,b) and scene['return_to_road'] and
                  scene['video_sha256']==digest(EVID.parents[2]/'output/Tidal-City-Street.mp4') and
                  len(scene['stills'])==5 and len(scene['chapters'])==3 and
                  scene['chapters']==[r['index'] for r in scene['first_after_seek']],'Invalid scene viewer evidence')
            manifest.update(scene=scene['run'],scene_sha256=scene['video_sha256'])
    to_json(path/'current.json',manifest)
    print(manifest)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('rehearsal');cli.add_argument('clip')
    cli.add_argument('--overview')
    a=cli.parse_args()
    publish(a.rehearsal,a.clip,a.overview)
