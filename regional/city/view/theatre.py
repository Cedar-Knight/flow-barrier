"""Assemble a no-server review player from the exact evidence indices."""
import csv
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import passage
from hashlib import sha256
from itertools import groupby
ROOT=Path(__file__).resolve().parents[3]
OUTPUT=ROOT/'output'
E=ROOT/'regional/city/evidence'
TARGET=OUTPUT/'Tidal-City-Day1.html'


def check(ok,why):
    if not ok:raise ValueError(why)


def read(p):return json.loads(p.read_bytes())


def rows(p):
    with p.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))


def comparison(folder,stages):
    from direction_check import verify,digest
    key='long04-shadow05'
    pair=E/'view'/key
    main=E/'street'/key
    verify(pair,main,folder,['shadow05','long04'])
    totals=rows(pair/'total.csv')
    history=rows(pair/'timeline.csv')
    directions=rows(folder/'direction-check.csv')
    control=read(pair/'maps.json')
    overall=read(pair/'overview.json')
    clip=read(folder/'cycle.json')
    check(digest(pair/'timeline.csv')==control['files']['timeline.csv']
          and digest(pair/'total.csv')==overall['files']['total.csv']
          and digest(folder/'mapping.csv')==clip['mapping']
          and digest(folder/'direction-check.csv')==clip['direction_readback'],'Clock source changed')
    check(len(stages)==256 and len(totals)==2 and len(history)==510,'Missing aligned period')
    observed={(int(r['arm']),int(r['step']),int(r['side'])):(int(r['samples']),int(r['near']))
              for r in directions}
    parts=rows(pair/'directions.csv')
    check(all(int(r['unknown'])==int(r['unknown_stop'])==0 for r in parts),'Unassigned road direction')
    def entry(step,arm):
        a,b=(observed[arm,step,i] for i in (0,1))
        road=(a[0]+b[0],a[1]+b[1])
        if step==255:
            total=totals[arm]
            check(int(total['arm'])==arm and road==(int(total['road']),int(total['road_stopped'])),
                  'Wrong corridor pool')
            city=int(total['samples']),int(total['stopped'])
        else:
            period=history[arm*255+step]
            check(int(period['run'])==arm and int(period['t'])==int(stages[step]['end']) and
                  int(period['frame'])==int(stages[step]['source_frame']),'Misaligned city sample')
            city=int(period['car_samples']),int(period['stopped'])
        check(0<=city[1]<=city[0] and road[0]<=city[0],'Sample totals')
        return [city,road,a,b]
    window=[]
    for i,r in enumerate(stages):
        start,hi,lo,count=map(int,(r['start'],r['end'],r['first_frame'],r['count']))
        expected=(128*i+1,128*i+256,100+5*i,5) if i<255 else (1,32768,0,100)
        check(int(r['index'])==i and (start,hi,lo,count)==expected,'Window drift')
        window.append([start,hi,entry(i,0),entry(i,1)])
    check(int(stages[-1]['second_frame'])==1375 and int(stages[-1]['second_count'])==125,'Final summary')
    return window


def clips():
    c=E/'view/cycle01'
    s=E/'film/railF2'
    h=E/'film/railF3'
    j=E/'film/railF4'
    city=read(c/'cycle.json')
    shift=read(s/'highlight.json')
    overlap=read(h/'inspection.json')
    denied=read(j/'refusal.json')
    f2=rows(s/'frame_map.csv')
    f3=rows(h/'inspection_frames.csv')
    paired=rows(E/'street/long04-shadow05/differences.csv')
    diff={r['zone']:r for r in paired if r['phase']=='all'}
    check(city['decoded']==1500 and shift['decoded']==len(f2)==1195 and
          len(f3)==overlap['decoded']==1427 and denied['decoded']==480,'Review sources')
    records=[]
    def add(file,meta,title,kind,caption,note,indices):
        path=OUTPUT/('Tidal-City-'+file+'.mp4')
        digest=sha256(path.read_bytes()).hexdigest()
        check(digest==meta.get('video_sha256',meta.get('sha256')),'Film changed '+file)
        starts=[item[0] for item in indices]
        check(starts[0]==0 and starts==sorted(set(starts)) and starts[-1]<meta['decoded'],'Chapter order')
        records.append(dict(file=path.name,title=title,kind=kind,caption=caption,note=note,
                     frames=meta['decoded'],fps=meta['fps'],indices=indices))
    stages=rows(c/'mapping.csv')
    t=lambda phase:int(next(q['first_frame'] for q in stages if q['phase']==phase))
    added=float(diff['city']['difference_pp'])
    local=float(diff['corridor']['difference_pp'])
    opposite=float(diff['opposite']['difference_pp'])
    check(round(added,2)==.73 and round(local,2)==8.05 and round(opposite,2)==6.19,'Review text outdated')
    add('Cycle',city,'全城同步对照','01','左侧未借道，右侧换向。上排全城，下排为同一条试验道路。',
        '两次独立载入，按模拟刻对齐。底图暂停，颜色和数字来自历史记录。天气和初始车流有差异。本轮没有移动护栏。',
        [[0,'全程汇总'],[t('base'),'申请前'],[t('request'),'申请借道'],[t('drain'),'清空'],[t('borrow'),'开放 3+1'],
         [t('no_bookings'),'停收新路径'],[t('return'),'归还'],[t('restored'),'恢复 2+2'],
         [int(stages[-1]['second_frame']),'全程复核']])
    records[0]['windows']=comparison(c,stages)
    match=lambda name:int(next(q['frame'] for q in f2 if q['displayed']==name))
    markers=read(E/'view/current.json')
    playback=read(E/'view'/markers['overview']/'view.json')['scene']
    check(markers['scene']=='railF2' and playback['video_sha256']==shift['video_sha256'],'Player edition')
    move,entry,back=playback['chapters']
    add('Street',shift,'移栏与换向','02','136 节护栏覆盖 272 米，最大横移 6 米。按原速节选。',
        '同路独立试验。三车均沿同一条借用车道贯通。B 车曾从西端绕回。直线护栏原位与 6 根灯杆重合，车轮跨越 30 厘米高差尚未验证。',
        [[0,'原向通行'],[match('DROP'),'封口'],[move,'护栏横移'],[match('OPEN'),'借道通行'],
         [entry,'车辆驶入'],[back,'护栏归位'],[match('RESTORED'),'恢复原向']])
    records[-1]['passage']=passage.make(f2,E)
    groups=groupby(f3,key=lambda r:r['flag'])
    bad=[int(next(samples)['frame']) for flag,samples in groups if flag=='1']
    check([f3[i]['displayed'] for i in (260,522,1132)]==['PROTECTED_HOLD','OPEN','PROTECTED_HOLD']
          and f3[943]['flag']=='0' and 44062<=float(f3[943]['tick'])<44078,'Incident chapters')
    check(bad==[937,948] and sum(int(r['flag']) for r in f3)==11,'Envelope cases')
    add('Inspection',overlap,'沿街车辆越栏','03','试验未通过。红条标记两段车身包络重叠，共 32 个模拟刻。',
        '弯曲护栏已绕开灯杆。车辆从路边接入时穿过静止的护栏，再回到原侧。点选重叠时刻会停在对应帧，可逐帧查看。',
        [[0,'试验开始'],[260,'保护暂停'],[522,'借道通行'],[bad[0],'第一次重叠'],[943,'越过护栏'],
         [bad[1],'第二次重叠'],[1132,'归位暂停']])
    refused=read(E/'street/railF4/cancelled_rail.json')
    check(refused['closed_ticks']==47392 and not refused['movement_ticks'] and refused['body']['contacts']==16,'Last run')
    check([r['event'] for r in denied['chapters']]==['ASK','WITHDRAW','CURB','BODY','CANCEL_SAME_DIRECTION']
          and [r['frame'] for r in denied['chapters']]==[40,100,180,280,380],'Cancellation chapters')
    add('Refusal',dict(denied,fps=read(j/'cancelled.json')['fps']),'未放行与撤回','04','封闭 47,392 刻，借用 0 刻。护栏全程没有移动。',
        '远处的沿街预约尚未释放。第 14 秒有一辆警车在端部与护栏重叠。第 19 秒取消借用，随后测到 6 辆车沿原方向各行驶至少 20 米。',
        [[0,'原方向']]+[[r['frame'],label] for r,label in zip(denied['chapters'],
                        ['发出申请','关闭车道','沿街预约','端部重叠','取消借用'])])
    before=float(diff['city']['control_pct'])
    after=float(diff['city']['trial_pct'])
    check(abs(after-before-added)<.0001 and abs(local-8.05222)<.0001,'Summary values')
    records[0]['result']=[f'{before:.3f}%',f'{after:.3f}%',f'{added:+.3f}',f'{local:+.3f}']
    return records


def render():
    records=clips()
    summary=records[0].pop('result')
    data=json.dumps(records,ensure_ascii=False,separators=(',',':'))
    check('<' not in data and '&' not in data,'Unsafe title')
    base=Path(__file__).with_name('review.html.in').read_text(encoding='utf8')
    check(base.count('@FILMS@')==1,'Missing embedded records')
    for key,value in zip(['@BEFORE@','@AFTER@','@CITY@','@LOCAL@'],summary):
        check(base.count(key)==1,'Missing data field '+key)
        base=base.replace(key,value)
    return base.replace('@FILMS@',data)


if __name__=='__main__':
    html=render()
    if sys.argv[1:]==['--write']:TARGET.write_text(html,encoding='utf8',newline='\n')
    check(TARGET.read_bytes()==html.encode(),'Review page and archived clocks differ')
    print(TARGET.name,'four films with local chapter navigation')
