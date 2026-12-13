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
    checks=[
        ["When does a tidal lane help?",percent('main','peaks'),percent('native','peaks'),
         f"{data['main']['peaks']['aware']['n']:,}",f"{data['profiles']['profile']['aware']['n']:,}"],
        ["Four lanes, two peak directions", f"{data['main']['counts']['trips']:,}",
         f"{data['census']['three_or_more']} of {data['census']['samples']}",
         str(data['main']['counts']['changes']), percent('native','peaks108'),percent('native','peaks144')],
        ["Where does the queue go?",percent('regional','peak','region'),
         f"{data['regional']['peak']['fixed']['after_entry']:.2f}",
         f"{data['regional']['peak']['region']['after_entry']:.2f}",
         saved(data['signals']['trained_vs_trained']['gain'])],
        ["Measured counts, modeled times",percent("public","inbound10","live",2),
         f"{data['sparse']['mean']:.2f} s",
         percent('public','november','live',2),f"{data['public']['november']['fixed']['n']:,}",
         f"{data['public']['nyc15']['fixed']['n']:,}"]]
    if "merge" in data:
        checks.insert(2,["Does it work with shared exits?",f"{data['merge']['counts']['trips']:,}",
                         *[percent('merge',key) for key in ['peak','side','balanced','light']]])
    for key,caption in (('fixed','Fixed 2/2'),('clock','Timed'),('aware','Queue rule')):
        row=data['main']['peaks'][key]
        checks[0].append(caption+' '+' '.join(f"{row[k]:.1f}" for k in ('wait','after_entry','mean')))
    for key,caption in (('on_time','On time'),('late','Late peak'),('balanced','Balanced'),('limited','Entry cap')):
        row=data['main'][key]
        values=[f"{row[p]['mean']:.1f}" for p in ('fixed','clock','live','aware')]
        checks[1].append(' '.join([caption,*values,percent('main',key,precision=2)]))
    if 'merge' in data:
        for k,counts in (('peak','144 / 12 / 12'),('side','144 / 12 / 60'),
                         ('balanced','78 / 78 / 12'),('light','72 / 12 / 12')):
            row=data['merge'][k]
            values=[f"{row[p]['mean']:.1f}" for p in ('fixed','clock','aware')]
            checks[2].append(' '.join([counts,*values,percent('merge',k)]))
        peak=data['merge']['peak']
        checks[2].extend(f"{peak['fixed'][k]:.1f} to {peak['aware'][k]:.1f}"
                         for k in ('wait','after_spawn','C_p95','R_p95'))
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
    expected=[SOURCES[k] for k in ("MTA","Zone entries","MTA operations","NYC DOT","SUMO","TripInfo")]
    if sorted(links)!=sorted(expected):
        raise ValueError("Check source links")
    if len(faces)<6:
        raise ValueError('Missing typeface')
    print("PDF page, text, embedded fonts, chart, tables and six citation checks passed.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=ROOT/'study/results/summary.json')
    parser.add_argument("--pdf",type=Path,default=DEFAULT)
    args=parser.parse_args()
    check(args.pdf,args.source)
