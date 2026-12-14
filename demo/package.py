"""Assemble only the demo, the project modules it uses and public-facing evidence."""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from verify import audit, load

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'output/Tidal-Show.zip'
BINARY = ROOT / 'build/demo/Release/TidalShow.dll'
RUNS = ('recorded', 'evening', 'balanced', 'morning', 'evening-repeat', 'replay', 'release')
CONTENT = """# Tidal / 潮汐车道

1. 先解压整个文件夹，保留 demo 子目录。关闭已打开的游戏并登录 Steam。
2. 双击根目录的“启动潮汐车道.cmd”。专用场景自动加载。看到潮汐车道首页时按空格。
3. 上方为固定车道，下方为潮汐车道。按 C 换镜头，H 隐藏或恢复面板，Esc 退出。

首次启动会在本机安装 TidalShow 1.0。需要 Windows 版 Cities: Skylines 一代与 Mass Transit。
默认游戏路径为 D:\\steam\\steamapps\\common\\Cities_Skylines，也会检查 Steam 主目录。
其他目录及卸载方式见 [操作说明](demo/README.md)。演示不加载已有城市。

[English results](output/pdf/Tidal-Show-Results.pdf) · [Reproduction](demo/README.md)

The DLL is built from the supplied mod sources. No game libraries or models are included.
To audit the included runs with Python 3.10 or later, use python -BS demo/verify.py.
"""


def files():
    yield 'README.md', CONTENT.encode('utf-8')
    yield 'demo/TidalShow.dll', BINARY.read_bytes()
    for name in ('启动潮汐车道.cmd', 'demo/README.md', 'demo/Build.ps1', 'demo/Launch.ps1',
                 'demo/Install.ps1', 'demo/Uninstall.cmd', 'demo/verify.py', 'demo/report.py',
                 'demo/package.py', 'study/report/render.py', 'output/pdf/Tidal-Show-Results.pdf',
                 'demo/evidence/README.md', 'demo/evidence/checks.json', 'demo/evidence/frames.csv'):
        yield name, (ROOT/name).read_bytes()
    for mask in ('demo/src/*.cs', 'demo/dev/*.cs', 'demo/dev/*.ps1','demo/dev/*.py'):
        for path in sorted(ROOT.glob(mask)):
            yield path.relative_to(ROOT).as_posix(), path.read_bytes()
    for run in RUNS:
        folder = ROOT / 'demo/evidence' / run
        audit(load(folder))
        for name in ('trips', 'changes', 'samples', 'decisions', 'result'):
            item = folder / (name + '.csv')
            yield item.relative_to(ROOT).as_posix(), item.read_bytes()


def package():
    contents = dict(files())
    if len(contents['demo/TidalShow.dll'])<1000 or any(
            key in contents['demo/TidalShow.dll'] for key in (b'ReadPixels', b'CheckPlayback', b'RecordGame')):
        raise RuntimeError('Need a release build')
    for name, body in contents.items():
        if name.endswith('.cmd'):
            contents[name] = body.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        if name.endswith('.csv') and not body:
            raise ValueError(name)
    digest = '\n'.join(f'{sha256(contents[name]).hexdigest()}  {name}' for name in sorted(contents))
    contents['SHA256SUMS.txt'] = (digest+'\n').encode()
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(TARGET, 'w') as z:
        for name, body in sorted(contents.items()):
            info = ZipInfo('Tidal-Show/'+name, (2026,12,14,0,0,0))
            info.compress_type=ZIP_DEFLATED
            z.writestr(info, body)
    with ZipFile(TARGET) as z:
        if z.testzip() or len(z.namelist()) != len(contents):
            raise ValueError('Invalid zip')
        for name, body in contents.items():
            if z.read('Tidal-Show/'+name)!=body:
                raise ValueError(name)
    print(f'{len(contents)} files, {TARGET.stat().st_size:,} bytes, {sha256(TARGET.read_bytes()).hexdigest()}')


if __name__=='__main__':
    package()
