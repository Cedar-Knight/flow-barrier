"""Build an offline Windows x64 inference interpreter from pinned distributions."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import sysconfig
import zipfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
WORK=BASE/'build/regional/sight'
URL='https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip'
SHA256='9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'
LIBS=['numpy','numpy.libs','scipy','scipy.libs','cv2','onnxruntime','packaging',
      'coloredlogs','humanfriendly','flatbuffers','google/protobuf','google/_upb']
DIST={'numpy':'2.2.6','scipy':'1.16.3','opencv_python_headless':'4.12.0.88',
      'onnxruntime':'1.23.2','packaging':'26.4','coloredlogs':'15.0.1',
      'humanfriendly':'10.1','flatbuffers':'26.12.11','protobuf':'7.37.0'}
MODULES='detect frames optics tracking worker'.split()


def sha(path):
    x=hashlib.sha256()
    with path.open('rb') as src:
        for data in iter(lambda:src.read(1048576),b''):x.update(data)
    return x.hexdigest()


def ship(root):
    if sys.version_info[:2]!=(3,13) or os.name!='nt':raise ValueError('Use project Python 3.13 on Windows')
    src=Path(sysconfig.get_paths()['platlib']).resolve()
    if src!=(BASE/'.venv-tidal-vision/Lib/site-packages').resolve():raise ValueError('Use the isolated training environment')
    archive=WORK/URL.rsplit('/',1)[-1]
    if sha(archive)!=SHA256:raise ValueError('CPython digest')
    root.mkdir(exist_ok=False,parents=True)
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            if item.is_dir():continue
            if Path(item.filename).name!=item.filename:raise ValueError('Expect flat embeddable runtime')
            z.extract(item,root)
    (root/'python313._pth').write_text('python313.zip\n.\nvendor\n',encoding='ascii',newline='\n')
    vendor=root/'vendor'
    for sub in LIBS+[f'{k}-{v}.dist-info' for k,v in DIST.items()]:
        folder=src/sub
        if not folder.is_dir():raise FileNotFoundError(folder)
        ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.pyo','*.pyi','tests','benchmarks','test_data',
                                      'opencv_videoio_ffmpeg*.dll','*.pdb','*.lib','*.h','*.hpp')
        shutil.copytree(folder,vendor/sub,ignore=ignore)
    # numpy.testing imports this scalar even in ordinary SciPy runtime imports.
    req=Path('numpy/_core/tests')
    (vendor/req).mkdir(parents=True,exist_ok=True)
    shutil.copy2(src/req/'_natype.py',vendor/req/'_natype.py')
    for k in ('numpy','scipy','onnxruntime','opencv_python_headless'):
        files=[p for p in vendor.glob(k+'*') if p.name.endswith('dist-info')]
        if not any('LICENSE' in f.name.upper() for p in files for f in p.rglob('*')):
            if not any('LICENSE' in f.name.upper() for f in (vendor/('cv2' if k=='opencv_python_headless' else k)).rglob('*')):
                raise ValueError('Missing notices '+k)
    detail={'url':URL,'archive_sha256':SHA256,'runtime':DIST,
            'scope':'Windows x64. Tests, development headers, video codec plugin, stubs and local caches omitted. Original license files retained.'}
    (root/'components.json').write_text(json.dumps(detail,indent=2)+'\n',encoding='ascii',newline='\n')
    totals=0
    with (root/'inventory.csv').open('w',encoding='utf8',newline='') as table:
        wr=csv.writer(table,lineterminator='\n');wr.writerow(['file','bytes','sha256'])
        for path in sorted(root.rglob('*')):
            if not path.is_file() or path.name=='inventory.csv' and path.parent==root:continue
            wr.writerow([path.relative_to(root).as_posix(),path.stat().st_size,sha(path)])
            totals+=path.stat().st_size
    print('Created',root,totals,'bytes')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--name',default='portable')
    args=ap.parse_args()
    if not args.name.isalnum():raise ValueError('Directory name')
    ship(WORK/args.name)
