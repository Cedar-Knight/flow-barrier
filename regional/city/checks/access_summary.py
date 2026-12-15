"""Concise access counts. Read the independent audit before writing the table."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from access_ledger import verify,read,check
ROOT=Path(__file__).resolve().parents[1]/'evidence'
FILE=ROOT/'street/access.md'


def page(root):
    verify(root)
    names=[v.parent.name for v in sorted((root/'street').glob('*/cohort.json'))]
    check(names[:3]==['long04','railF2','railF3'],'Unexpected primary records')
    access=[]
    waiting=[]
    path=[]
    for name in names:
        part=root/'street'/name
        data=read(part/'cohort.json')['summary']
        if name=='long04':
            check(data['through']==4 and not data['earlier_donor'],'Check pilot')
        a=data['arrival_steps']
        d=data['departure_steps']
        access.append(f"| {name} | {data['exposure']:,} | {a if a is not None else 'off'} | {d if d is not None else 'off'} | {data['first_within_8']:,} | {data['slot5_first']} | {len(data['outside_on_first'])} |")
        s=data['opening']
        if name!='long04':
            label=read(part/'terminal_matches.json')['summary']
            waiting.append(f"| {name} | {s['polls']:,} | {s['route_only']} | {s['curb_only']} | {s['both']} | {s['neither']} | {label['sole_scans']} |")
        path.append(f"| {name} | {data['through']} | {len(data['earlier_donor'])} | {len(data['went_west_outside'])} |")
    text=[
        '# Street access costs',
        '',
        'Each row covers a fresh game load. The paths changed between runs. A declined search step can occur repeatedly for the same trip. Counts cannot tell us how many residents lost access, found parking or saved time.',
        '',
        '## Path search and observed starts',
        '',
        '| Run | Ticks | Arrival steps declined | Departure steps declined | New observed | Slot 5 | Beyond road edge |',
        '|---|---:|---:|---:|---:|---:|---:|',*access,'',
        'The interval starts after the first lane withdrawal and includes restoration or cancellation. Unfinished runs stop at the last frame. New observed counts lifetimes first sampled within eight ticks of activation, with both ticks inside this interval. Slot 5 counts those first assigned to the four links on the side losing a lane. The last column also requires a position beyond the 32 m road width within the length of the rail. A sampled position can be off the carriageway during a manoeuvre.',
        '',
        '## Before opening',
        '',
        '| Run | Polls | Route only | Curb only | Both | Neither | Curb without other lane veto |',
        '|---|---:|---:|---:|---:|---:|---:|',*waiting,'',
        'There is one poll per 32 ticks from first withdrawal through opening or cancellation. The four centre columns partition the polls. Route means an existing reservation on the changing lane. Curb means a terminal in adjacent slot 5. The last column is the subset of Curb only with live data, no outstanding search, no unresolved positions and no current or parked body on the changing lane. Separate sweep or timing requirements may still delay the move. The pilot had no curb screen.',
        '',
        '## Prior use of the opposite direction',
        '',
        '| Run | Linked passages | Earlier in slot 5 | Then west of the site |',
        '|---|---:|---:|---:|','\n'.join(path),'',
        'A linked passage follows the actual lane connections across all four segments. We checked each vehicle lifetime before the first recorded loan position. The last column requires a point beyond the west end by at least 16 m, outside the four links, after a slot 5 sample. A loop can be a normal part of a trip. Only a matched trip study could quantify excess distance.',
        '',
        '## Traceability',
        '',
        'For each row see cohort.json, first_positions.csv, linked_paths.csv and opening_checks.csv.gz inside the run directory. The terminal_matches files link a curb unit at the same tick to a sampled current or next path unit. Deeper or missing matches are left unresolved. Vehicle IDs are for independent evaluation. They are unavailable to the demand estimator.',
        '',
        'Recompute with Python 3.10 or newer using `python -I -B regional/city/checks/access_summary.py`.',
    ]
    if 'railF4' in names:
        part=root/'street/railF4'
        match=read(part/'terminal_matches.json')['summary']
        h=match['farthest']
        if h:
            i=text.index('## Prior use of the opposite direction')
            text[i:i]=[f"In railF4, {match['unique_sole']} terminal observations in that last column had a single observed vehicle match. Of those, {match['unique_over_250m']} were over 250 m away. The farthest was a {h['model']} on {h['road']} at tick {h['tick']:,}, {h['distance_m']:.1f} m from the nearest point of the lane in plan view. Repeated observations can refer to the same vehicle.",'']
    return '\n'.join(text).rstrip()+'\n'


def verify_page():
    check(FILE.read_text(encoding='utf8')==page(ROOT),'Access table differs')


if __name__=='__main__':
    if sys.argv[1:]==['--write']:
        FILE.write_text(page(ROOT),encoding='utf8',newline='\n')
    verify_page()
