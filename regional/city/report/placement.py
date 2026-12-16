"""Compare frozen choices with every possible same-size placement on held-out time."""
from layout import *
from hashlib import sha256

MAP={2:'A',0:'B',3:'C',4:'D',1:'E'}
def letters(text):
    return ' '.join(sorted(MAP[int(i)] for i in text.split()))

def placement_page(p):
    root=E/'eyes'/'sparse'
    fit=load(root/'frozen.json')
    test=load(root/'holdout.json')
    require(fit['selected']==test['selected'] and fit['settings']==test['settings'] and
            fit['end']==test['begin_exclusive'] and fit['run']!=test['run'],'Selection leakage')
    require(test['frozen']==sha256((root/'frozen.json').read_bytes()).hexdigest(),'Changed ranking')
    scores=table(root/(test['run']+'_scores.csv'))
    budgets=table(root/(test['run']+'_budgets.csv'))
    chosen,=[r for r in scores if r['selected']=='1']
    ends,=[r for r in scores if r['ends']=='1']
    require(len(scores)==31 and len(budgets)==5 and int(chosen['windows'])==test['opportunities'],'Placements')
    count=int(chosen['windows'])
    require(int(chosen['neutral'])==count,'Review the neutral-only interpretation')
    repeat=load(root/'early_repeat.json')
    require(repeat['primary']==sha256((root/'holdout.json').read_bytes()).hexdigest() and
            repeat['selected']==fit['selected']['0'] and repeat['run']==test['run'],'Changed secondary evidence')
    initial=repeat['results']
    p.title(5,'Sparse observations','The test period had no directional peak',
       f"After one stalled run, we tested all 31 subsets on {count} later windows from a fresh reload with the same five feeds.")
    p.section(37,142,'Five camera positions on a straight road')
    p.text(805,142,'West to east. All five cameras face west.',10,REG,MUTED,'right')
    # Positions are taken from the frozen camera geometry. Only a schematic
    # top-down section is shown. The actual lenses face the same way.
    poses=table(RUN/test['run']/'poses.csv')
    require(len(poses)==5 and all(float(r['dx'])<-.99 for r in poses),'Perspective changed')
    p.box(37,154,768,62,GRAY)
    xs=[float(r['x']) for r in poses]
    pos=lambda x:71+698*(x-min(xs))/(max(xs)-min(xs))
    p.box(54,179,733,12,'#B4C8D1')
    junction,=[r for r in table(RUN/test['run']/'nodes.csv') if r['node']=='17368']
    node=pos(float(junction['x']))
    p.box(node-6,155,12,32,'#B4C8D1')
    p.box(node+7,179,784-node,12,'#7BB7C7')
    p.box(node-2,183,4,4,INK)
    for i,x in enumerate(xs):
        c=TEAL if i in fit['selected']['0'] else INK
        p.box(pos(x)-10,175,20,20,c)
        p.text(pos(x),189,MAP[i],11.2,BOLD,PAPER,'center')
        p.text(pos(x),209,str(poses[i]['segment']),9.2,NUM,MUTED,'center')
    p.text(37,234,'A is a feeder. B and E are the ends of the test road. C and D are interior points. Teal marks the choice made before testing.',
        10.4,REG,MUTED,limit=768)
    p.section(37,260,'Later windows    /    All 94 neutral')
    p.text(805,260,'Each row uses the best placement in training at that budget.',10.2,REG,MUTED,'right')
    xs=[48,120,303,391,483,582,680,792]
    fields=['Sites','Views','False calls','Missing','Matches','Match rate','Random','Gap in pp']
    p.box(37,271,768,24,INK)
    for j,f in enumerate(fields):
        p.text(xs[j],287,f,10.1,BOLD,PAPER,'left' if j<2 else 'right')
    for j,r in enumerate(budgets):
        item,=[s for s in scores if s['slots']==r['slots']]
        y=295+24*j
        if r['selected']=='1':p.box(37,y,768,24,COOL)
        elif j%2==0:p.box(37,y,768,24,GRAY)
        rate=float(r['agreement_pct'])
        baseline=float(r['random_agreement_pct'])
        nums=[r['budget'],letters(r['slots']),r['false_action'],r['missing'],item['agreement']+' / '+str(count),
              f"{rate:.1f}%",f"{baseline:.1f}%",f"{rate-baseline:+.1f}"]
        for k,s in enumerate(nums):
            p.text(xs[k],y+16,s,10.9,NUM,TEAL if r['selected']=='1' else INK,'left' if k<2 else 'right')
    p.rule(37,415,768)
    p.para(37,433,'Random is the exact average across all same-size subsets. Missing counts as a miss. Every 128 ticks we compared image pressure with a four-site game reference. Always choosing neutral would match every later window.',
        766,10.3,14,MUTED,3)
    p.section(37,483,'Secondary check    /    Earlier traffic in the new reload')
    p.para(37,503,f"The selected views ({letters(chosen['slots']).replace(' ', ', ')}) detected {initial['correct_active']} of {initial['active']} directional events and made {initial['false_action']} false calls when we revisited the fitting period in a different process. The later test cannot establish peak recall or a minimum camera budget. Both ends alone matched {ends['agreement']} of {count} later windows.",
           763,10.9,14.6,INK,3)
    p.end('Source   /   eyes/sparse/frozen.json, holdout.json and rank02r_scores.csv, early_repeat.json     |     optics/plan.md')
