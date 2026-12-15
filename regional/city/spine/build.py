"""Prepare a private city configuration of the existing pin solver and mesh library."""
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[3]
SOURCE=ROOT/'regional/show/src'
STAGE=ROOT/'build/regional/city/spine'

def configure(src, shift=4, bow=False):
    if shift not in (4,5,6):raise ValueError('Unsurveyed stroke')
    # Stop if a future demo solver no longer matches the reviewed configuration.
    for old,new in (('Count=68, Steps=416','Count=136, Steps=416'),
                    ('Shift=5.0,Tire=.323',f'Shift={shift}.0,Tire=.09'),
                    ('x>=-68.000001&&x<=68.000001','x>=-136.000001&&x<=136.000001')):
        if src.count(old)!=1:raise ValueError('Articulation source changed at '+old)
        src=src.replace(old,new)
    if bow:
        key='Z[f,j]=Shift*('
        if shift!=6 or src.count(key)!=1:raise ValueError('Unsurveyed lamp bypass')
        src=src.replace(key,'double home=.30*(1-Math.Cos(Math.PI*(j-half)*Link/21.0));\n'
                          '                    Z[f,j]=home+(Shift-home)*(')
    return src

if __name__=='__main__':
    if len(sys.argv)>3 or (len(sys.argv)==3 and sys.argv[2]!='bow'):raise ValueError('Profile')
    STAGE.mkdir(exist_ok=True,parents=True)
    (STAGE/'LinkSolver.cs').write_text(configure((SOURCE/'Articulation.cs').read_text(encoding='utf-8-sig'),
                                                int(sys.argv[1]) if len(sys.argv)>1 else 4,len(sys.argv)==3),
                                      encoding='utf-8')
    shutil.copyfile(SOURCE/'MeshKit.cs',STAGE/'MeshKit.cs')
