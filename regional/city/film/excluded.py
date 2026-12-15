"""Measure a completed but mistimed recording without publishing a clip."""
import argparse
from review import RUNS,EVID,rows,check,digest,write_csv,to_json,sequence,visible,decode,film_clock

def rejected(name):
    check(name.isalnum(),'Run name')
    folder=RUNS/name
    out=EVID/'film'/name
    frames=list(rows(folder/'live.csv'))
    fps=int((folder/'film.txt').read_text(encoding='utf-8-sig').splitlines()[0])
    note=(folder/'survey.log').read_text(encoding='utf8')
    check(f'Recorded live images={len(frames)} fps={fps}' in note and
          'Exit dedicated survey' in note and 'ERROR' not in note,'Incomplete run')
    timing=film_clock.write(folder,out,frames)
    check(not timing['passed'] and not (out/'film.json').exists(),'Use the regular capture review')
    check((folder/'rail.txt').exists(),'Rail test required')
    targets=visible.projected(folder,frames)
    observations=[]
    movie=folder/'street.mp4'
    checks=decode(movie,frames,fps,targets,observations)
    evidence=visible.movement_test(frames,observations,True)
    if observations:
        write_csv(out/'excluded-samples.csv',list(observations[0]),(r.values() for r in observations))
    try:
        sequence(folder,frames)
        issues=None
    except ValueError as e:
        issues=str(e)
    result=dict(run=name,admitted=False,reason='Unsynchronised annotation and joint pose',
                sha256=digest(movie),clock=digest(out/'clock.json'),projections=digest(folder/'tabs.csv'),
                frames=len(frames),fps=fps,stills=len(checks),max_mae=max(r['mae'] for r in checks),
                visibility=evidence,sequence_error=issues)
    to_json(out/'excluded.json',result)
    print(timing)
    print(result)

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('run')
    rejected(args.parse_args().run)
