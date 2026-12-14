"""Supply the missing pathlib import to the byte-locked analysis entry point."""
from hashlib import sha256
import json
from pathlib import Path
import runpy


def main():
    home=Path(__file__).resolve().parent
    script=home/'analyze.py'
    info=json.loads((home/'matrix.json').read_bytes())
    expected=info['code']['regional/sight/analyze.py']
    if sha256(script.read_bytes()).hexdigest()!=expected:
        raise ValueError('Original analysis changed')
    runpy.run_path(str(script),init_globals={'Path':Path},run_name='__main__')


if __name__=='__main__':
    main()
