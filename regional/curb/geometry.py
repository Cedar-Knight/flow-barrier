"""Reconstruct the Alpine selection from raw vehicle and street data, including geometry."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan_road import PROBE,CANDIDATES,OUT,ensure,read,trial,frozen
import census
from records import read_vehicles,validate


def check():
    census.RANK=CANDIDATES
    census.locked=frozen
    recorded=read(OUT/'selection.json')
    ensure(census.reproduce(PROBE)==recorded['survey'],'different survey')
    ensure(trial.render_positions(PROBE).encode('utf8')==CANDIDATES.read_bytes(),'candidate list changed')
    ensure(validate(PROBE,read_vehicles(PROBE))==recorded['lifecycle'],'changed lifecycle')
    print('Alpine Villages',recorded['survey']['candidates'],'candidates checked',recorded['survey']['top'])


if __name__=='__main__':
    check()
