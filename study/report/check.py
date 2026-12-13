"""Compare the exported English PDF with the audited data. No game dependencies."""
from pathlib import Path
import argparse
import json
from pypdf import PdfReader
from render import ROOT, DEFAULT, SOURCES, W, H, saved


def check(path,source):
    data=json.loads(source.read_text(encoding="utf8"))
    reader=PdfReader(path)
    if reader.metadata.title!="Tidal | When does a tidal lane help?":
        raise ValueError("Report title")
    def percent(group,case,rule='aware',precision=1):
        return saved(data[group][case][rule]['vs_fixed']['gain'],precision)
    peak=data['lights']['peaks']
    lit=peak['aware']
    arm=data['watch']['arms']['103']
    outcomes=[data['lights']['counts']]
    if 'loads' in data:
        outcomes.append(data['loads']['counts'])
    checks=[
        ["When does a tidal lane help?",percent('lights','peaks'),saved(lit['road_vs_fixed']['gain']),
         f"{lit['vs_fixed']['win']} of {lit['vs_fixed']['n']}",percent('public','inbound10','live',2),
         saved(data['lights']['late']['aware']['vs_clock']['gain']),
         saved(abs(data['lights']['on_time']['aware']['vs_clock']['gain'])),
         saved(lit['vs_clock']['gain'],2),saved(lit['vs_clock']['lo'],2),
         saved(lit['vs_clock']['hi'],2)],
        ["What changed at the signals?",saved(lit['vs_fixed3']['gain']),"TM:PE 11.9.4.1",
         f"In {lit['reused']} queue runs",f"{lit['use']:,} inbound trips and {lit['out_after']:,} outbound after return",
         f"{sum(v['trips'] for v in outcomes):,}",str(sum(v['changes'] for v in outcomes)),
         f"{min(v['min_gap'] for v in outcomes):.2f} units"],
        ["Did cars move faster on the road?",f"{data['merge']['counts']['trips']:,}",
         f"{data['main']['counts']['trips']:,}",*[percent('merge',key) for key in ['peak','side','light']],
         f"{arm['signals_at_stop']['Red']:,} of {arm['signals']['Red']:,} red",
         f"{arm['signals_at_stop']['Green']} of {arm['signals']['Green']} green",
         f"{data['watch']['source_exit_together']} samples",
         f"{arm['movements']} tracked turns, {arm['turns']['15853']} led to road 15853"],
        ["Where does the queue go?",percent('regional','peak','region'),
         f"{data['regional']['peak']['fixed']['after_entry']:.2f}",
         f"{data['regional']['peak']['region']['after_entry']:.2f}",
         saved(data['signals']['trained_vs_trained']['gain'])],
        ["Measured counts, modeled times",percent("public","inbound10","live",2),
         f"{data['sparse']['mean']:.2f} s",
         percent('public','november','live',2),f"{data['public']['november']['fixed']['n']:,}",
         f"{data['public']['nyc15']['fixed']['n']:,}",
         *[f"{data['speeds'][site]['reported_mph']:.1f} mph" for site in ('27','28')],
         f"{data['speeds']['27']['nominal_mph']:.1f} mph"]]
    for key in ('vs_fixed','road_vs_fixed'):
        metric=lit[key]
        if metric['lo'] is not None:
            checks[0].append('95% interval '+saved(metric['lo'])+' to '+saved(metric['hi']))
    share=100*(1-(peak['fixed']['road']-lit['road'])/(peak['fixed']['mean']-lit['mean']))
    if 'loads' in data:
        hv=data['loads']['144']['peaks']
        high=100*(1-(hv['fixed']['road']-hv['aware']['road'])/(hv['fixed']['mean']-hv['aware']['mean']))
        checks[0].append(f"{share:.1f}% of the gain at 108/12 and {high:.1f}% at 144/12")
    samples={'108':peak}
    for label,record in data.get('loads',{}).items():
        if label in ('72','144'):
            samples[label]=record['peaks']
    if '144' in samples:
        heavy=samples['144']['aware']['road_vs_fixed']
        if heavy['lo'] is not None:
            checks[0].append('after-entry interval was '+saved(heavy['lo'],2)+' to '+saved(heavy['hi'],2))
    for label,record in samples.items():
        v=record['aware']
        ns=[f"{record[r]['mean']:.1f}" for r in ('fixed','clock','aware')]
        checks[0].append(' '.join([label,'/ 12',*ns,saved(v['vs_fixed']['gain']),saved(v['road_vs_fixed']['gain'])]))
    for key,caption in (('fixed','Fixed 2/2'),('fixed3','Fixed 3/1'),('clock','Timed'),('aware','Queue rule')):
        values=[f"{peak[key][k]:,.1f}" for k in ('wait','road','mean','R_p95','C_p95')]
        checks[1].append(' '.join([caption,*values]))
        if key!='fixed3':
            row=data['merge']['peak'][key]
            checks[2].append(caption+' '+' '.join(f"{row[k]:.1f}" for k in ('wait','after_spawn','mean')))
    checks[2].append('Time saved vs 2/2 '+' '.join(percent(key,'peaks') for key in ('native','gap12','main','gap27')))
    for k,caption in (('peak','Open exit'),('balanced','Balanced demand'),('side','Busy side road'),
                      ('limited','Slow exit')):
        row=data['regional'][k]
        values=[f"{row[p]['mean']:.2f}" for p in ('fixed','clock','local','region')]
        checks[-2].append(' '.join([caption,*values,percent('regional',k,'region')]))
    for k in ('october','november'):
        row=data['public'][k]
        values=[f"{row[p]['mean']:.2f} s" for p in ('fixed','clock','live')]
        checks[-1].append(' '.join([k.title(),f"{row['fixed']['n']:,}",*values,percent('public',k,'live',2)]))
    if len(reader.pages)!=len(checks):
        raise ValueError("Missing pages")
    links=[]
    faces=set()
    for i,(page,items) in enumerate(zip(reader.pages,checks),1):
        if abs(float(page.mediabox.width)-W)>0.1 or abs(float(page.mediabox.height)-H)>0.1:
            raise ValueError("Paper size")
        text=" ".join(page.extract_text().split())
        if text.count(items[0])!=1 or "\ufffd" in text or not text.endswith(f"{i:02} / {len(checks):02}"):
            raise ValueError(f"Check heading, encoding and footer on page {i}")
        for item in items:
            if item not in text:
                raise ValueError(f"Page {i} missing {item!r}")
        for obj in page['/Resources']['/Font'].values():
            font=obj.get_object()
            if font.get('/Subtype')=='/TrueType':
                if '/FontFile2' not in font['/FontDescriptor']:
                    raise ValueError('Missing embedded font')
                faces.add(str(font['/BaseFont']))
        for obj in page.annotations or []:
            link=obj.get_object()
            if link["/Subtype"]!="/Link" or i!=len(checks):
                raise ValueError("Unexpected PDF link")
            x1,y1,x2,y2=map(float,link["/Rect"])
            if not (0<x1<x2<W and 0<y1<y2<H):
                raise ValueError("Invalid citation box")
            links.append(link["/A"]["/URI"])
        print(i,items[0],len(text.split()),'words')
    expected=[SOURCES[k] for k in ("MTA","Zone entries","MTA operations","NYC DOT","TM:PE","SUMO","TripInfo","MTA speeds")]
    if sorted(links)!=sorted(expected):
        raise ValueError("Check source links")
    if len(faces)<6:
        raise ValueError('Missing typeface')
    print("PDF page, text, embedded fonts, chart, tables and eight citation checks passed.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=ROOT/'study/results/summary.json')
    parser.add_argument("--pdf",type=Path,default=DEFAULT)
    args=parser.parse_args()
    check(args.pdf,args.source)
