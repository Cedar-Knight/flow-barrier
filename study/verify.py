"""Read-only audit for a checked-out project or its extracted evidence package."""
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True


def manifest():
    path=ROOT/'SHA256SUMS'
    if not path.is_file():
        print('Source checkout. No archive manifest here.',flush=True)
        return
    seen=set()
    for line in path.read_text(encoding='utf8').splitlines():
        sha,name=line.split('  ',1)
        target=(ROOT/name).resolve()
        if not target.is_relative_to(ROOT) or target in seen or target.is_symlink():
            raise ValueError('Invalid relative file or duplicate '+name)
        if hashlib.sha256(target.read_bytes()).hexdigest()!=sha:
            raise ValueError('Digest mismatch '+name)
        seen.add(target)
    for name in ('study/results/summary.json','study/verify.py','output/pdf/Tidal-Lane-Study.pdf'):
        if ROOT/name not in seen:
            raise ValueError('Missing file '+name)
    print('Matched',len(seen),'SHA-256 digests',flush=True)


def compare(a,b,section='summary'):
    if type(a) is not type(b):
        raise ValueError('Type mismatch '+section)
    if isinstance(a,dict):
        if a.keys()!=b.keys():
            raise ValueError('Section mismatch '+section)
        for name in a:
            compare(a[name],b[name],section+'.'+name)
    elif isinstance(a,list):
        if len(a)!=len(b):
            raise ValueError('Length mismatch '+section)
        for j,(x,y) in enumerate(zip(a,b)):
            compare(x,y,section+f'[{j}]')
    elif isinstance(a,float):
        # Summation changed between Python 3.10 and 3.12.
        if not math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-10):
            raise ValueError('Numerical mismatch '+section)
    elif a!=b:
        raise ValueError('Value mismatch '+section)


def main():
    manifest()
    sys.path.insert(0,str(ROOT/'study/model'))
    import check_inputs
    import check_signals
    import test_integrity
    import scores
    suite=unittest.defaultTestLoader.loadTestsFromModule(test_integrity)
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)
    check_inputs.check()
    print('Reconstructing paired results and checking trip records...',flush=True)
    reference=json.loads((scores.OUT/'summary.json').read_text(encoding='utf8'))
    rebuilt=scores.compute(export=False)
    compare(reference,rebuilt)
    check_signals.check()
    print('Verified all summary sections',', '.join(sorted(reference)))


if __name__=='__main__':
    main()
