"""Isolated interpreter entry point for archived camera-only checks.

The embedded interpreter omits the script directory from sys.path. Only add
the local directory that owns the selected study. No game access is needed.
"""
from pathlib import Path
import runpy
import sys

root=Path(__file__).resolve().parents[1]
targets={'survey':('confirm','census.py'),'curb':('curb','pixel.py'),'confirm':('curb','pixel.py'),
         'bridge':('bridge','pick.py'),'check-sixth':('bridge','pick.py')}
if len(sys.argv)!=2 or sys.argv[1] not in targets:
    raise SystemExit('Specify curb, confirm, bridge, check-sixth or survey')
key=sys.argv[1]
area,script=targets[key]
src=root/area/script
sys.path.insert(0,str(src.parent))
sys.argv=[str(src),{'check-sixth':'confirm','survey':'--geometry'}.get(key,key)]
runpy.run_path(str(src),run_name='__main__')
