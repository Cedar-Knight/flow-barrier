"""Rebuild the split-screen clock and every rendered link value from the two arms.

This offline check uses no game, image codec or third-party packages. The full
readback and video checks in view/cycle.py run on the recording machine.
"""
import bisect
import csv
import hashlib
import json
import math
import struct
from pathlib import Path


def require(ok,reason):
    if not ok:raise ValueError(reason)


def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()


def signature(values):
    # Same unsigned 16-bit word order as EndOverlay. SHA-256 separately
    # identifies the recorded files. This fast check detects stale layer draws.
    h=2166136261
    for value in values:
        h=((h^(int(value)&65535))*16777619)&4294967295
    return h


def bounds(r):
    rx,ry,rw,rh=[float(r['rect_'+s]) for s in 'xywh']
    require(0<=rx<=1 and 0<=ry<=1 and 0<rw<=1 and 0<rh<=1 and rx+rw<=1.00001 and ry+rh<=1.00001,'Camera rect')
    x0,x1,y0,y1=[float(r[s]) for s in ('x0','x1','y0','y1')]
    require(0<=x0<x1<=1 and 0<=y0<y1<=1,'Extent')
    return (1600*(rx+rw*x0),1600*(rx+rw*x1),900*(1-ry-rh*y1),900*(1-ry-rh*y0))


EVENTS=('ASK','WITHDRAW','OPEN','ASK_RETURN','RETURN_WITHDRAW','RESTORED')
STATES=('base','request','drain','borrow','no_bookings','return','restored')
HUD=('原向  2 + 2','等待封口','封闭排空','已借道  3 + 1','停止新路径','归还排空','已恢复  2 + 2')


def actions(home):
    source=home.parents[1]/'street/long04'
    checks=json.loads((source/'verification.json').read_text())['search_gate']
    events=[r for r in table(source/'actions.csv') if r['action'] in EVENTS]
    ticks=[int(r['tick']) for r in events]
    require([r['action'] for r in events]==list(EVENTS) and ticks==[2048,4608,17344,24000,28640,29248] and
            checks['verified'] and ticks[3:5]==[checks['requested'],checks['until']],'Loan admission clock')
    return ticks


def rebuild(home,seq):
    spec=json.loads((home/'maps.json').read_text())
    source=spec['comparison']
    transitions=actions(home)
    require(spec['names']==['shadow05','long04'] and spec['shape']==[2,255,1222],'Cycle sources')
    require(source['stages']==[4608,17344,28640,29248],'Phase clock')
    require(source['middle']==22912 and len(seq)==1024,'Cycle length')
    clock=table(home/'timeline.csv')
    horizon=table(home/'total.csv')
    data=table(home/'link_counts.csv')
    overlay=list(struct.iter_unpack('<1222h',(home/'overlay.bin').read_bytes()))
    require(len(overlay)==len(clock)==510 and len(data)==2444 and len(horizon)==2,'Color table lengths')
    expect={}
    for i,row in enumerate(clock):
        side,j=divmod(i,255)
        tick=256+128*j
        require([int(row[k]) for k in ('run','t')]==[side,tick],'Clock data')
        expect[side,j]=(tick,int(row['frame']),int(row['colored']),signature(overlay[i]))
    for side,row in enumerate(horizon):
        colors=[int(r['color']) for r in data[side*1222:side*1222+1222]]
        expect[side,255]=(int(row['ticks']),int(row['frame']),int(row['eligible']),signature(colors))
    require(len({r['background_frame'] for r in seq})==1,'Unpaused replay')
    require(len({tuple(r['rect_'+k] for k in 'xywh') for r in seq})==1,'Viewport moved')
    clearance=9999
    for i,r in enumerate(seq):
        block,j=divmod(i,256)
        zoom,side=divmod(block,2)
        require([int(r[k]) for k in ('image','run','zoom','pooled','drawn','width','height','outside','points')]==
                [i,side,zoom,int(j==255),1222,1600,900,0,2 if zoom else 1248],f'Draw coverage {i}')
        require(tuple(int(r[k]) for k in ('tick','source_frame','observed','paint32'))==expect[side,j],
                f'Wrong frame or link colors {i}')
        step=bisect.bisect_left(transitions,int(r['tick']))
        label='全程' if j==255 else HUD[step] if side else '未借道  2 + 2'
        require(r['phase']==label,'Wrong intervention phase')
        require(r['mode']=='TrafficRoutes' and int(r['clicks'])>=6 and r['overlay_frame']==r['unity'] and
                (i==0 or int(r['unity'])>int(seq[i-1]['unity'])),'Stale layer')
        x0,x1,y0,y1=bounds(r)
        gap=min(x0-320,1598-x1,y0-110,646-y1) if zoom else min(x0-320,1278-x1,y0,804-y1)
        clearance=min(clearance,gap)
        require(gap>4,f'Crop cuts study area {i}')
    mapping=[]
    worst_pos=worst_aim=0
    for j in range(256):
        indices=[j+n*256 for n in range(4)]
        group=[seq[i] for i in indices]
        t=int(group[0]['tick'])
        require(len({(r['tick'],r['source_frame']) for r in group})==1,'Four clocks diverged')
        for a,b in ((group[0],group[1]),(group[2],group[3])):
            pos,aim=[math.dist([float(a[k]) for k in fields],[float(b[k]) for k in fields])
                     for fields in ('xyz',('fx','fy','fz'))]
            worst_pos=max(worst_pos,pos)
            worst_aim=max(worst_aim,aim)
            require(pos<=.03 and aim<=.0002,'Camera mismatch')
        pooled=j==255
        phase=STATES[bisect.bisect_left(transitions,t)]
        mapping.append([j,*indices,1 if pooled else t-255,t,int(group[0]['source_frame']),
                        'pooled' if pooled else phase,0 if pooled else 100+5*j,100 if pooled else 5,
                        1375 if pooled else '',125 if pooled else ''])
    return mapping,dict(matched_views=512,link_values=1024*1222,max_position_m=round(worst_pos,7),
                        max_aim_delta=round(worst_aim,9),crop_margin_px=round(clearance,2))


FIELDS='index wide_a wide_b road_a road_b start end source_frame phase first_frame count second_frame second_count'


def validate(view,movie,player):
    h=sha(movie)
    path,=[p for p in view.glob('*/cycle.json') if json.loads(p.read_text())['video_sha256']==h]
    info=json.loads(path.read_text())
    dest=path.parent
    home=view/(player['trial']+'-'+player['control'])
    require(info['run']==dest.name and info['sources']==[player['control'],player['trial']],'Source pair')
    require(info['maps']==sha(home/'maps.json') and info['overview']==sha(home/'overview.json') and
            info['directions']==sha(home/'directions.csv') and info['images']==sha(dest/'images.csv') and
            info['mapping']==sha(dest/'mapping.csv'),'Split-screen file changed')
    require(info['direction_readback']==sha(dest/'direction-check.csv')==sha(view/player['overview']/'direction-check.csv'),
            'Direction display readback')
    expected,checks=rebuild(home,table(dest/'images.csv'))
    with (dest/'mapping.csv').open(newline='',encoding='utf8') as f:
        require(list(csv.reader(f))==[FIELDS.split()]+[list(map(str,r)) for r in expected],'Presentation clock changed')
    require(info['audit']==checks and info['fps']==25 and info['seconds']==60 and info['decoded']==1500 and
            info['native']==1024 and info['windows']==255 and info['stills']==8 and info['width']==2560 and
            info['height']==1440 and info['worst_region_mae']<8 and info['max_time_error_ms']<.2 and
            info['min_tab_gap']>30 and info['max_direction_mae']<4 and info['clock_labels']==3000 and
            info['max_clock_ratio']<1 and info['panels']==18000,'Video validation')
    print('Synchronized replay   1,024 game renders   512 pairs   255 windows + full interval   1,500 decoded frames')
