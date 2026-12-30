"""Draw explanatory diagrams and measured learning/replay curves from the archived logs."""
import sys,csv,shutil,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plots11 import Canvas,INK,MUTED,GRID,CLOUD,C,D,L,COL,ROOT,FIG,SCALE
blue,orange,teal=COL[C],COL[D],COL[L]
def line(c,pts,clr,w=3):
    c.svg.append('<polyline points="'+' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)+f'" fill="none" stroke="{clr}" stroke-width="{w}" stroke-linejoin="round"/>')
    c.draw.line([(int(x*SCALE),int(y*SCALE)) for x,y in pts],fill=clr,width=SCALE*w,joint='curve')
def box(c,x,y,w,color,name,detail):
    c.rect(x,y,w,80,CLOUD);c.rect(x,y,6,80,color)
    c.text(x+w/2,y+24,name,23,color,True,'m');c.text(x+w/2,y+55,detail,20,INK,False,'m')
def row(c,y,color,contents):
    for i,(a,b) in enumerate(contents):
        x=20+296*i
        box(c,x,y,270,color,a,b)
        if i<3:c.text(x+282,y+40,'›',35,MUTED,True,'m')
def architecture():
    c=Canvas('fig01_architecture',339,'Two ways to reach a charging port','The same simulator checks movement, capacity, battery and EXIT after each physical step.')
    row(c,103,blue,[('C9A-net','Robot + station reports'),('Same-tick set','All sources required'),('Central planner','Hungarian + EECBS'),('Atomic downlink','One team step or wait')])
    row(c,210,orange,[('D-rule / D-learn','LocalView per robot'),('Local decision','Station and route'),('Safety checks','Local conflict handling'),('Robot action','Move, service or wait')])
    c.text(20,316,'Network errors affect telemetry and commands above, peer messages and station beacons below.',21,MUTED)
    c.finish()
def training():
    c=Canvas('fig02_training',328,'From expert demonstrations to a frozen student','The student learns a station score and a bounded defer option. Movement and safety remain rule-based.')
    row(c,102,blue,[('9A teacher','Global state offline'),('Decision label','Station or defer'),('Local features','Feasibility mask'),('BC','Shared 128 / 64 MLP')])
    row(c,205,teal,[('Student rollout','Train fixtures only'),('Teacher relabels','Reconstructed states'),('DAgger update','192 old + 64 added'),('Validation','Freeze round 1')])
    c.text(20,308,'No teacher calls during decentralized evaluation. Branch A and B outcomes do not select the checkpoint.',20,MUTED);c.finish()
def local():
    c=Canvas('fig03_localview',378,'Information available to one robot','Illustration of the locked sensing and radio ranges. Coordinates are relative to the observing robot.')
    x,y=189,228
    for i in range(-8,9):
        for j in range(-8,9):
            k=max(abs(i),abs(j))<=5;b=abs(i)+abs(j)<=8
            c.rect(x+16*i-7,y+16*j-7,14,14,('#D1E7E7' if b else '#E1ECF6') if k else ('#F9DDCA' if b else '#F5F7FA'))
    for a,b,t,color in [(0,0,'R',INK),(4,-4,'A',teal),(5,5,'B',blue),(-7,0,'C',orange)]:
        u,v=x+16*a,y+16*b
        c.dot(u,v,14,color);c.text(u,v,t,19,'#FFFFFF',True,'m')
    for i,(title,subtitle,color) in enumerate([
        ('R   Own state and static map','Position, battery, charging phase, walls, ports and EXIT.',INK),
        ('A   In both ranges','Nearby robots are sensed within a square of radius 5.',teal),
        ('B   Sensed, outside radio range','At offset (5, 5) the Manhattan distance is 10 cells.',blue),
        ('C   Radio only','Within 8 cells by Manhattan distance. Up to 8 peers per sender.',orange)]):
        c.text(382,116+68*i,title,23,color,True);c.text(382,145+68*i,subtitle,21)
    c.finish()
def rows(path):
    with (ROOT/path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def learning():
    c=Canvas('fig04_learning',419,'Validation loss and closed-loop validation','Cross-entropy on 176 labeled decisions. Epochs restart for each stage. Each rollout count is out of 15.')
    blocks=[('BC  /  seed 7','checkpoints/bc','bc',blue),('DAgger  /  round 1','dagger8/r1/model','r1',teal),('DAgger  /  round 2','dagger8/r2/model','r2',orange)]
    summary=json.loads((ROOT/'dagger8/summary.json').read_bytes())['metrics']
    for i,(label,path,k,clr) in enumerate(blocks):
        data=[d for d in rows(path+'/training_history.csv') if d.get('seed','7')=='7']
        if i==1:assert data==rows('checkpoints/dagger/training_history.csv')
        x=70+397*i
        c.text(x+148,112,label,23,clr,True,'m')
        for tick in [.5,.7,.9,1.1,1.3]:
            y=315-(tick-.5)*208
            c.rect(x,y,296,1,GRID);c.text(x-10,y,f'{tick:.1f}',18,MUTED,False,'r')
        dots=[(x+296*j/(len(data)-1),315-(float(d['val_loss'])-.5)*208) for j,d in enumerate(data)]
        line(c,dots,clr,4);c.dot(*dots[-1],5,clr)
        c.text(x,338,'1',19,MUTED);c.text(x+148,338,'Epoch',19,MUTED,False,'m');c.text(x+296,338,len(data),19,MUTED,False,'r')
        c.text(x+148,384,f"Final {float(data[-1]['val_loss']):.3f}   |   {summary[k]['success']}/15 teams",22,clr,True,'m')
    c.finish()
def replay():
    c=Canvas('fig10_replay',425,'One robot, three communication profiles','Battery of vehicle_4 on b10-102601-16-4-nominal. Each line ends at EXIT or episode termination.')
    data=rows('evidence-step11/traces/vehicle_4.csv')
    def pos(t,b):return (84+4.42*t,359-2.58*b)
    for b in range(0,101,25):
        x,y=pos(0,b);c.rect(x,y,1061,1,GRID);c.text(x-13,y,str(b)+'%',19,MUTED,False,'r')
    for t in range(0,241,40):c.text(pos(t,0)[0],379,str(t),19,MUTED,False,'m')
    for net,clr,x,y in [('N0',teal,441,166),('N2',blue,871,288),('N4',orange,525,254)]:
        d=[r for r in data if r['network']==net]
        if net=='N0':d=d[:next(i+1 for i,r in enumerate(d) if r['phase']=='completed')]
        dots=[pos(0,float(d[0]['before_battery']))]+[pos(int(r['state_tick']),float(r['battery'])) for r in d]
        line(c,dots,clr,4);c.dot(*dots[-1],6,clr)
        c.text(x,y,dict(N0='N0   EXIT at 74 · 72.5%',N2='N2   Budget at 240 · 2.39%',N4='N4   Depleted at 200')[net],21,clr,True)
        assert float(d[-1]['battery'])==dict(N0=72.5,N2=2.39,N4=0)[net]
    c.text(612,406,'Physical tick',20,MUTED,True,'m');c.finish()
if __name__=='__main__':
    FIG.mkdir(parents=True,exist_ok=True)
    for fn in (architecture,training,local,learning,replay):fn()
    target=ROOT/'evidence-step10/report/fig11';target.mkdir(exist_ok=True)
    pictures=sorted(FIG.glob('fig*.png'));assert len(pictures)==10
    from PIL import Image
    for p in pictures:
        with Image.open(p) as img:
            img.thumbnail((1600,1152), Image.Resampling.LANCZOS)
            img.quantize(128).save(target/p.name, dpi=(240,240))
    print('Ten figures synchronized with the open TeX document.')

