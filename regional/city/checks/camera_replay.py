"""Independent arithmetic checks on the public image and decision ledgers."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import csv
import json
import math

def require(ok,message):
    if not ok:raise ValueError(message)

def rows(file):
    with file.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)

def close(a,b,eps):
    require(abs(float(a)-float(b))<=eps,'Numeric mismatch '+str((a,b)))

def group(values):
    out=defaultdict(list)
    for r in values:out[r['run'],int(r['block'])].append(r)
    return dict(out)

def decision(values):
    a,b=values
    if max(a,b)<3 or abs(a-b)<2 or abs(a-b)/max(.001,a+b)<.22:return 0
    return 1 if a>b else -1

def pressure(r,source):
    count,stock,stops=(('truth_pairs','truth_stock','truth_stopped') if source=='ref' else
                       ('rgb_pairs','rgb_stock','rgb_slow'))
    a,b,c=int(r[count]),float(r[stock]),float(r[stops])
    require(a>=0 and b>=0 and math.isfinite(b) and 0<=c<=b+1e-6,'Invalid occupancy')
    return 2*a+.75*b+1.75*c

def votes(entries):
    # Pair physical sides first. A missing estimate is not a zero vote.
    pairs=defaultdict(dict)
    for r in entries:
        key=int(r['site']),int(r['end'])
        require(r['side'] in ('f','b') and r['side'] not in pairs[key],'Repeated direction')
        pairs[key][r['side']]=r
    counts=Counter()
    err=defaultdict(list)
    witness={}
    for key,d in pairs.items():
        require(d.keys()=={'f','b'},'Unpaired directions')
        pair=[d[s] for s in ('f','b')]
        require(all(pair[0][k]==pair[1][k] for k in ('segment','usable','budget')) and
                pair[0]['usable'] in ('0','1'),'Split direction data')
        ref=decision([pressure(r,'ref') for r in pair])
        require(all(int(r['ref_vote'])==ref for r in pair),'Reference vote')
        witness[key]=tuple((r['segment'],r['truth_pairs'],r['truth_stock'],r['truth_stopped'],r['usable']) for r in pair)
        counts['windows']+=1
        counts['active_all']+=bool(ref)
        counts['ref_pairs_all']+=sum(int(r['truth_pairs']) for r in pair)
        if pair[0]['usable']=='0':
            require(all(not r[k] for r in pair for k in ('rgb_pairs','rgb_slow','rgb_stock','rgb_vote')),'Late data leakage')
            counts['no_reading']+=1
            counts['unavailable_active']+=bool(ref)
            continue
        result=decision([pressure(r,'rgb') for r in pair])
        require(all(int(r['rgb_vote'])==result for r in pair),'Image vote')
        counts['valid']+=1
        counts['active']+=bool(ref)
        counts['agreement']+=result==ref
        if result and not ref:counts['false_actions']+=1
        if ref:
            category={ref:'correct_active',-ref:'reverse_calls',0:'neutral_misses'}[result]
            counts[category]+=1
        for r in pair:
            counts['ref_pairs']+=int(r['truth_pairs'])
            counts['rgb_pairs']+=int(r['rgb_pairs'])
            for k,a,b in (('counts_mae','truth_pairs','rgb_pairs'),('stock_mae','truth_stock','rgb_stock'),
                          ('slow_proxy_mae','truth_stopped','rgb_slow')):
                err[k].append(abs(float(r[a])-float(r[b])))
    return witness,counts,err

def score(records,row):
    witness,counts,err=votes(records)
    for k in ('windows','valid','ref_pairs','rgb_pairs','ref_pairs_all','agreement','active',
              'correct_active','false_actions','reverse_calls','neutral_misses','active_all','unavailable_active','no_reading'):
        require(counts[k]==int(row[k]),'Camera total '+k)
    for k in ('counts_mae','stock_mae','slow_proxy_mae'):
        if err[k]:close(math.fsum(err[k])/len(err[k]),row[k],.00005001)
        else:require(not row[k],'MAE with no valid observation')
    return witness

def examples(folder,name,expected):
    seen=set()
    for ex in rows(folder/'examples.csv'):
        a,b,c=int(ex['block']),int(ex['slot']),int(ex['frame'])
        require(ex['run']==name and ex['segment']==expected[a,b] and (a,b,c) not in seen and
                ex['scene_detail']=='1' and len(bytes.fromhex(ex['source']))==32,'Image sample')
        if ex['png']:
            image=folder/f'lens-{b}.png'
            require(c==19 and sha256(image.read_bytes()).hexdigest()==ex['png'],'Example frame digest')
        seen.add((a,b,c))
    require(seen=={(a,b,i) for a,b in expected for i in (1,19)},'Missing image witness')
    return len(seen)

def verify(path):
    blocks=group(rows(path/'blocks.csv'))
    sites=group(rows(path/'sites.csv'))
    table=group(rows(path/'comparison.csv'))
    summary=group(rows(path/'accuracy.csv'))
    require(blocks.keys()==sites.keys()==table.keys()==summary.keys(),'Incomplete camera ledger')
    expected=defaultdict(dict)
    accepted=Counter()
    raw=json.loads((path/'audit.json').read_text())
    truth={}
    for key,bb in blocks.items():
        name,index=key
        block,=bb
        total,=summary[key]
        n=int(block['budget'])
        duration=int(block['ticks'])
        samples=sites[key]
        require(all(int(s['budget'])==n for s in samples+table[key]+[total]) and
                len(samples)==n and {int(r['site']) for r in samples}==set(range(n)),'Camera budget')
        for r in samples:
            require(int(r['expected'])==duration//8==sum(int(r[k]) for k in
                    ('usable','missed','no_result','ahead','stale','insufficient')),'Camera poll categories')
            codes=r['polls']
            require(len(codes)==int(r['expected']) and all(codes.count(code)==int(r[field]) for code,field in
                      zip('vmnesi',('usable','missed','no_result','ahead','stale','insufficient'))),'Poll record')
            expected[name][index,int(r['site'])]=r['segment']
        all_sites=sum(all(x=='v' for x in simultaneous) for simultaneous in zip(*(r['polls'] for r in samples),strict=True))
        require(all_sites==int(block['concurrent_all']) and int(block['opportunities'])==duration//8,'Simultaneous polls')
        for field,out in [('expected','expected'),('usable','usable'),('missed','polling_missed'),
                          ('no_result','no_result'),('ahead','ahead'),('stale','stale'),('insufficient','insufficient'),
                          ('accepted','accepted'),('qualified_rgb','qualified_rgb')]:
            require(sum(int(s[field]) for s in samples)==int(block[out]),'Camera sums '+out)
        accepted[name]+=sum(int(s['replies'])+int(s['warm_replies']) for s in samples)
        require(all(r['segment']==expected[name][index,int(r['site'])] for r in table[key]),'Camera identity')
        truth[key]=score(table[key],total)
        t0=(index-1)*(duration+256)
        require(set(truth[key])=={(s,t0+t) for s in range(n) for t in range(384,duration+257,128)},
                'Incomplete camera decision grid')
    count=0;variants=0
    for name,want in expected.items():
        folder=path/name
        count+=examples(folder,name,want)
        require(accepted[name]==raw[name]['returned_including_warmup'],'Camera warmup totals')
        receipt=folder/'replay.json'
        if not receipt.exists():
            require(name in ('eye01','pace01'),'Missing tracker test')
            continue
        proof=json.loads(receipt.read_text())
        require(raw[name]['proposals_sha256']==proof['input_hash'],'Proposal digest')
        require(0<=proof['max_error']<.01 and proof['estimates_per_method']==accepted[name],'Proposal record')
        other=list(rows(folder/'ablation.csv'))
        by_method={r['tracker'] for r in other}
        require(by_method=={'Original','Median','Persistent','LowerThreshold'},'Missing tracking method')
        keys={k for k in blocks if k[0]==name}
        for method in by_method:
            source=group(rows(folder/(method.lower()+'.csv')))
            checks=group(s for s in other if s['tracker']==method)
            require(source.keys()==keys==checks.keys(),'Unpaired tracking methods')
            for key in keys:
                trial,=checks[key]
                require(proof['live']==blocks[key][0]['tracker'] and trial['budget']==blocks[key][0]['budget'],'Sensor identity')
                require(score(source[key],trial)==truth[key],'Different reference or availability')
                if method==proof['live']:
                    require(all(a['rgb_vote']==b['rgb_vote'] and a['side']==b['side'] and a['end']==b['end'] and a['site']==b['site']
                            for a,b in zip(source[key],table[key],strict=True)),'Live votes differ from replay')
                variants+=1
    print(f"Image evidence   {count:,} frame witnesses   {sum(map(len,truth.values())):,} windows   {variants} tracker blocks")

if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence/eyes')
