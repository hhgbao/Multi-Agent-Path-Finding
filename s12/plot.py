"""Original charts from Step 12 CSV tables. Pillow + an installed TrueType font."""
from step11 import plots11 as painter
from step11.plots11 import Canvas,INK,MUTED,CLOUD,GRID
from s12.analyze import ROOT,read,csvrows,NETS,METHODS,N,A,B,G,D,L,H,fail
folder=ROOT/'study12/report'
painter.FIG=folder/'figures'
painter.FIG.mkdir(parents=True,exist_ok=True)
blue='#185E9C';teal='#007767';orange='#AA480D';purple='#684A93'
labels={N:'C9A-net',A:'Latest · H1',B:'Buffered · H8',G:'H8 + local charge',D:D,L:L,H:'Buffered · H4'}
colors=dict(zip(METHODS,[blue,'#3B618D',teal,'#00614F',orange,purple]))
def outcomes():
    data={(r['method'],r['network']):r for r in csvrows(folder/'ablation.csv')}
    c=Canvas('completion',690,'Team completion under different communication protocols',
        '16 paired cases per cell. Counts below each bar give individual qualified exits out of 384 robots.')
    for j,title in enumerate(['N0   Nominal','N2   30% loss','N4   +3 per link','N5   Outage']):
        c.text(345+j*232,115,title,22,INK,True,'m')
    for i,m in enumerate(METHODS):
        y=150+i*79
        c.text(18,y+16,labels[m],23,colors[m],True)
        for j,n in enumerate(NETS):
            r=data[m,n];fail(r['n']=='16' and r['robots']=='384','Needs all primary jobs')
            x=250+232*j
            c.rect(x,y,152,23,CLOUD)
            c.rect(x,y,152*int(r['success'])/16,23,colors[m])
            c.text(x+163,y+11,r['success'],23,colors[m],True)
            c.text(x,y+42,r['qualified_exits']+' / 384 exits',19,MUTED)
    c.rect(18,621,1160,2,GRID)
    c.text(20,654,'Development only. Two layouts × two fleet sizes × two port counts × two energy levels. Bars span 0–16 teams.',20,MUTED)
    c.finish()

def trade():
    rows={(d['left'],d['right'],d['network']):d for d in csvrows(folder/'paired.csv')}
    c=Canvas('tradeoffs',838,'Paired ablations on the same 16 fixtures per profile',
        'Orange counts cases unique to the left method. Teal counts cases unique to the right method.')
    for x,t in [(24,'Left to right'),(348,'Net'),(474,'Both'),(577,'Left only'),(716,'Right only'),(877,'Neither'),(1041,'Δ ticks')]:
        c.text(x,114,t,22,INK,True)
    for j,(left,right) in enumerate([(N,A),(A,B),(B,G),(G,D),(D,L)]):
        y=149+j*127
        if j%2==0:c.rect(12,y-16,1175,122,CLOUD)
        c.text(24,y+21,labels[left],22,MUTED)
        c.text(24,y+59,'→ '+labels[right],23,INK,True)
        for i,n in enumerate(NETS):
            d=rows[left,right,n];yy=y+29*i
            c.text(348,yy,n,20,INK,True)
            for key,x,color in zip(['both','left_only','right_only','neither'],[498,615,767,909],[INK,orange,teal,MUTED]):
                c.text(x,yy,d[key],20,color,True,'m')
            v=d['mean_delta_ticks']
            c.text(1132,yy,f'{float(v):+.2f}' if v else '—',21,INK,True,'r')
    c.text(20,803,'Δ ticks is mean right minus left on joint successes only. A dash means there were no joint successes.',20,MUTED)
    c.finish()

def clock():
    rows={i:read(ROOT/'study12/rows'/f'{i:04}.json') for i in [6,7,8,9,12,13,14,15]}
    c=Canvas('mechanism',690,'From reports to execution on a matched pilot case',
        '16 robots, 4 ports, nominal batteries, network seed 91700. Applied steps can contain empty orders.')
    for x,t in [(20,'Net'),(97,'Method'),(378,'Plans'),(482,'Solves'),(600,'Applied team steps'),(933,'Exits'),(1047,'End tick')]:
        c.text(x,114,t,21,INK,True)
    for j,r in enumerate(rows.values()):
        y=165+j*55+int(j>=4)*19
        if j==4:c.rect(20,y-37,1150,1,GRID)
        m=r['method'];c.text(20,y,r['network'],21,INK,True)
        c.text(97,y,labels[m],22,colors[m],True)
        c.text(430,y,r['plan_calls'],21,INK,True,'r')
        c.text(537,y,r['solved'],21,INK,True,'r')
        c.rect(600,y-9,240,18,CLOUD);c.rect(600,y-9,r['applied']*2,18,colors[m])
        c.text(896,y,r['applied'],22,colors[m],True,'r')
        c.text(995,y,str(r['qualified_exits'])+'/16',21,INK,True,'r')
        c.text(1131,y,r['ticks'],22,INK,True,'r')
        if j>=4:c.rect(667,y-16,2,32,orange)
    c.text(20,615,'The marker at 34 shows the N4 limit for single-step commands. The bar scale is 0–120 applied steps.',20,MUTED)
    c.text(20,651,'A plan contains up to H steps. Solves count successful route searches. End tick includes early failures.',20,MUTED)
    c.finish()

def horizons():
    data={(r['method'],r['network']):r for r in csvrows(folder/'horizons.csv')}
    c=Canvas('horizon',489,'Do longer plans let more robots finish?',
        'Same two development layouts, 16 robots, four ports and nominal batteries. Points are counts, not thresholds.')
    for i,n in enumerate(NETS):
        x=28+i*295;c.text(x,122,n,26,INK,True)
        for j,m in enumerate([A,H,B]):
            r=data[m,n];y=177+j*81
            c.text(x,y,'H'+r['horizon'],20,INK,True)
            c.rect(x+47,y-10,142,20,CLOUD);c.rect(x+47,y-10,142*int(r['qualified_exits'])/32,20,[blue,purple,teal][j])
            c.text(x+258,y,str(r['qualified_exits'])+'/32',20,INK,True,'r')
            c.text(x+47,y+30,r['success']+'/2 teams qualified',20,MUTED)
    c.text(23,432,'Bars show qualified exits out of 32. H1 and H8 reuse main development rows. H4 adds eight runs.',20,MUTED)
    c.text(23,461,'H is the maximum number of consecutive team steps per plan. Local gap charging is off.',20,MUTED)
    c.finish()

if __name__=='__main__':
    for draw in (clock,horizons,outcomes,trade):draw()
