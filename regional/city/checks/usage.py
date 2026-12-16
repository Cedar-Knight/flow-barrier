"""Measure a bounded interval of this local thread. Keep only counters, never messages."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

BASE=Path(__file__).resolve().parents[3]/'build/regional/city/ops'
FIELDS=('input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens')


def current_log():
    key=os.environ.get('CODEX_THREAD_ID','')
    if not re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',key):
        raise ValueError('Run inside the current Codex thread')
    folder=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))/'sessions'
    matches=list(folder.glob('*/*/*/rollout-*-'+key+'.jsonl'))
    if len(matches)!=1:raise ValueError('Expected a single current thread log')
    return matches[0]


def events(stream):
    previous=None
    calls=0
    for line in stream:
        if b'"token_count"' not in line or not line.endswith(b'\n'):continue
        record=json.loads(line)
        item=record.get('payload',{})
        if record.get('type')!='event_msg' or item.get('type')!='token_count':continue
        total=(item.get('info') or {}).get('total_token_usage')
        if not total:continue
        values=tuple(int(total[k]) for k in FIELDS)
        if previous==values:continue
        if previous is not None and any(v<w for v,w in zip(values,previous)):
            raise ValueError('Token counters reset. Split the session at the reset.')
        calls+=1
        yield dict(utc=record['timestamp'],calls=calls,**dict(zip(FIELDS,values)))
        previous=values


def when(value):
    instant=datetime.fromisoformat(value.replace('Z','+00:00'))
    if instant.utcoffset() is None:raise ValueError('Include an explicit timezone')
    return instant.astimezone(timezone.utc)


def between(ledger,start,end):
    start,end=map(when,(start,end))
    if end<=start:raise ValueError('Empty time interval')
    a=b=None
    for r in ledger:
        t=when(r['utc'])
        if t<=start:a=r
        if t<=end:b=r
    if not a or not b or a==b:raise ValueError('Missing or empty token interval')
    counts={k:b[k]-a[k] for k in ('calls',)+FIELDS}
    net=counts['input_tokens']-counts['cached_input_tokens']
    if net<0 or min(counts.values())<0:raise ValueError('Invalid counter interval')
    return dict(start=a['utc'],end=b['utc'],elapsed_s=round((when(b['utc'])-when(a['utc'])).total_seconds(),3),
                **counts,uncached_input=net,combined=net+counts['output_tokens'])


def compare(before,after,valid):
    if valid<=0:raise ValueError('Require a common, positive number of accepted units')
    measures=('uncached_input','output_tokens','combined','calls')
    def row(d):
        return dict(**d,per_valid={k:round(d[k]/valid,3) for k in measures},
                    valid_per_hour=round(3600*valid/d['elapsed_s'],3))
    return dict(units=valid,before=row(before),after=row(after),
                reduction_pct={k:round(100*(1-after[k]/before[k]),3) if before[k] else None for k in measures})


def receipt_interval(ledger,directory):
    """Envelope of tally events around the command. Concurrent model work also counts."""
    data=json.loads((directory/'summary.json').read_bytes())
    if data['state']!='checked':raise ValueError('Require a finished batch')
    a,b=map(when,(data['begin'],data['finish']))
    end=next((event for event in ledger if when(event['utc'])>=b),None)
    if not end:raise ValueError('No counter after batch completion yet')
    return between(ledger,a.isoformat(),end['utc'])


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('times',nargs='*',help='UTC boundaries for one or two (start, end] intervals')
    cli.add_argument('--units',type=int)
    cli.add_argument('--save',help='Local numeric receipt name, without extension')
    cli.add_argument('--batch',type=Path,help='Completed local batch directory for the second interval')
    opt=cli.parse_args()
    with current_log().open('rb') as f:ledger=list(events(f))
    if opt.batch:
        after=receipt_interval(ledger,opt.batch)
        if not opt.times:obj=after
        elif len(opt.times)==2 and opt.units:obj=compare(between(ledger,*opt.times),after,opt.units)
        else:cli.error('For --batch, specify zero times or two baseline times with --units')
    elif len(opt.times)==4 and opt.units:
        obj=compare(between(ledger,*opt.times[:2]),between(ledger,*opt.times[2:]),opt.units)
    elif len(opt.times)==2:obj=between(ledger,*opt.times)
    elif not opt.times:obj=ledger[-1]
    else:cli.error('Expected zero, two, or four time boundaries and --units for comparisons')
    if opt.save:
        if not re.fullmatch('[a-zA-Z0-9_-]{1,60}',opt.save):cli.error('Invalid receipt name')
        BASE.mkdir(exist_ok=True,parents=True)
        with (BASE/(opt.save+'.json')).open('x',encoding='utf8') as f:json.dump(obj,f,indent=2)
    print(json.dumps(obj,separators=(',',':')))


if __name__=='__main__':main()
