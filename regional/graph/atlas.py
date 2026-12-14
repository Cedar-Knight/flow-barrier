"""Write a self-contained map of road centerlines and original lane IDs."""
from pathlib import Path
import json

from check import CITIES, HERE
from roadnet import Graph
from records import rows


def payload(code):
    p=HERE/'maps'/code
    g=Graph(HERE/'data'/code)
    summary=json.loads((p/'audit.json').read_text(encoding='utf-8'))
    stops={int(r['segment'])*2+int(g.segs[int(r['segment'])].b==int(r['from_node'])):
           int(r['near_stop_records']) for r in rows(p/'bottlenecks.csv')}
    nodes={k:[round(n.x,1),round(n.z,1),n.lights,int(k in g.pin),len(g.ends[k])] for k,n in g.nodes.items()}
    # Each polyline references a directed road cell. The panel lists every lane in every cell.
    cells={k:[*g.cells[k],g.placement[k][0],len(g.bucket[k]),stops[k],g.bucket[k],
              round(g.segs[k//2].length,1)] for k in g.cells}
    return dict(code=code,n=nodes,c=cells,e=g.edges,info=summary)


def main():
    body=(Path(__file__).with_name('atlas.html')).read_text(encoding='utf8')
    data=json.dumps([payload(k) for k in CITIES],ensure_ascii=False,separators=(',',':'))
    target=HERE.parent/'output'/'Tidal-Atlas.html'
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(body.replace('/*PAYLOAD*/[]',data),encoding='utf-8',newline='\n')
    print(target,target.stat().st_size)


if __name__=='__main__':main()
