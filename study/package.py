"""Package only shareable study records and scripts. Never include game assets or paths from Unity."""
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'output/Tidal-Evidence.zip'
START = """TIDAL   |   SIMULATION STUDY

Open output/pdf/Tidal-Lane-Study.pdf to read the English report.
Open study/results/key-results.csv for paired comparisons, including adverse outcomes.
See study/README.md for sources, field definitions, exclusions, software and rerun steps.
The SHA256SUMS file fingerprints everything in this package except itself.

To audit the entire package locally with Python 3.10 or newer, run this from this folder.

python -BS study/verify.py

The check uses the standard library, requires no account and does not start a game.
Travel times are simulated. Observed traffic counts come from MTA and NYC DOT.
"""


def sources():
    yield 'README.txt',START.encode()
    yield 'output/pdf/Tidal-Lane-Study.pdf',(ROOT/'output/pdf/Tidal-Lane-Study.pdf').read_bytes()
    pilot = ROOT / 'docs/evidence/sumo-pilot'
    for filename in ('pilot.py','requirements.txt','road.nod.xml','road.edg.xml','runs.csv','summarize.py'):
        path = pilot / filename
        yield path.relative_to(ROOT).as_posix(),path.read_bytes()
    folder = ROOT / 'study'
    for path in sorted(folder.rglob('*')):
        if path.is_dir() or '__pycache__' in path.parts:
            continue
        if path.is_symlink() or path.suffix not in {'.csv','.txt','.md','.json','.xml','.ps1','.py','.cs'}:
            raise ValueError(f"Unexpected file {path.name}")
        file = path.relative_to(ROOT).as_posix()
        if path.suffix == '.txt' and path.name != 'run.txt':
            raise ValueError("Unreviewed log")
        raw = path.read_bytes()
        if any(phrase in raw.lower() for phrase in (b'c:'+b'\\users\\',b'c:'+b'/users/',b'steam'+b'login')):
            raise ValueError(f"Review {file}")
        yield file, raw


def main():
    data = dict(sources())
    hashes = ''.join(hashlib.sha256(raw).hexdigest()+'  '+name+'\n' for name,raw in data.items())
    data['SHA256SUMS'] = hashes.encode()
    with zipfile.ZipFile(DEST,'w',compression=zipfile.ZIP_DEFLATED, compresslevel=7) as z:
        for name,raw in sorted(data.items()):
            z.writestr(name,raw)
    with zipfile.ZipFile(DEST) as z:
        if z.testzip() is not None or len(data)!=len(z.namelist()):
            raise ValueError("ZIP validation failed")
        for k,v in data.items():
            if z.read(k)!=v:
                raise ValueError("File mismatch "+k)
    print("Archive",len(data),"files",DEST.stat().st_size,"bytes")


if __name__ == '__main__':
    main()
