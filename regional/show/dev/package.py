"""Stage an unpackable release with a byte-for-byte manifest. No game assets."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]


def package(destination, extracted):
    if extracted.exists() or destination.exists():
        raise FileExistsError('Choose unused output paths')
    dll = ROOT / 'build/regional/show/Release/TidalBarrier.dll'
    inputs = {'启动分节护栏.cmd': ROOT/'启动分节护栏.cmd', '使用说明.md': HERE/'使用说明.md',
              'regional/show/TidalBarrier.dll': dll}
    for file in ('Launch.ps1','Install.ps1','Uninstall.cmd'):
        inputs['regional/show/'+file] = HERE/file
    payloads = {name: path.read_bytes() for name,path in inputs.items()}
    manifest = ''.join(sha256(raw).hexdigest()+'  '+key+'\n' for key,raw in payloads.items())
    payloads['SHA256.txt'] = manifest.encode('utf-8')
    destination.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(destination, 'x', compression=ZIP_DEFLATED) as z:
        for name,raw in payloads.items():
            z.writestr(name,raw)
    with ZipFile(destination) as z:
        if z.testzip() or set(z.namelist()) != set(payloads):
            raise IOError('Unexpected archive contents')
        extracted.mkdir(parents=True)
        z.extractall(extracted)
    for name,raw in payloads.items():
        if (extracted/name).read_bytes() != raw:
            raise IOError('Unpack mismatch in '+name)
    print(sha256(destination.read_bytes()).hexdigest(), destination)
    print(manifest)


if __name__ == '__main__':
    app = ArgumentParser()
    app.add_argument('destination',type=Path)
    app.add_argument('extracted',type=Path)
    args = app.parse_args()
    package(args.destination,args.extracted)
