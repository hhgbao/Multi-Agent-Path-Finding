"""Regenerate manuscript tables and figure from the unchanged Step 12 archive."""
import argparse, csv, gzip, hashlib, io, itertools, json, math, statistics, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SHA='d3c42230ca0f6ee8747abeb7bbbab63e743e0290e272d94e7a16e72163a3f4dc'
C,D,L,BC,A,B,G=['C9A-net','D-rule','D-learn','D-BC','C9A-latest','C9A-buffered','C9A-buffered-charge']
N=['N0','N2','N4','N5']
LABELS=['Zero','Two','Four','Five']
S='evidence-step10/report/'
T='evidence-step11/'
U='study12/report/'
M={}; provenance={}
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def entries(rs,**kv):
    return [r for r in rs if all(r[k]==v for k,v in kv.items())]
def totals(rs):
    return [len(rs),sum(r['success']=='True' for r in rs)]+[sum(int(r[k]) for r in rs)
        for k in ['qualified_exits','robots','violations','unserved','dead']]
def tab(k,fields):
    M[k]=" & ".join(map(str,fields))+chr(92)*2
def times(x):
    return r'\textemdash' if x is None else '$'+f'{x:+.2f}'+'$'
def textint(k,num):
    M[k]=f'{num:,}'.replace(',','{,}')
def pairs(rs,refs,n,l,r):
    x=entries(rs,network=n,method=l);y={v['case']:v for v in entries(rs,network=n,method=r)}
    require(len(x)==len(y) and set(y)=={v['case'] for v in x},'Unpaired')
    bins=[0]*4;delta=[]
    for a in x:
        b=y[a['case']]
        require(all(a[k]==b[k] for k in ('input_hash','network_seed','robots','stations','energy')),'Pair inputs')
        i={('True','True'):0,('True','False'):1,('False','True'):2,('False','False'):3}[(a['success'],b['success'])]
        bins[i]+=1
        if i==0:delta.append(int(b['makespan'])-int(a['makespan']))
    mean=statistics.mean(delta) if delta else None
    a,=entries(refs,network=n,left=l,right=r)
    require(bins==[int(a[k]) for k in ['both','left_only','right_only','neither']],(n,l,r))
    t=a.get('makespan_delta',a.get('mean_delta_ticks'))
    require((not t and mean is None) or (mean is not None and abs(float(t)-mean)<1e-7),'Mean')
    return bins,mean
def plot(matrix):
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new('RGB',(1020,655),'white');d=ImageDraw.Draw(im)
    f=ImageFont.truetype('arial.ttf',30); bold=ImageFont.truetype('arialbd.ttf',36)
    for j,n in enumerate(N):d.text((420+j*162,32),n,font=bold,anchor='mm',fill='#182b39')
    for i,((robots,ports),values) in enumerate(matrix.items()):
        y=79+i*76
        d.text((12,y+29),f'{robots} robots / {ports} ports',font=f,anchor='lm',fill='#182b39')
        for j,v in enumerate(values):
            x=350+j*162
            rgb=(38,101,152) if v<0 else (171,81,28)
            a=.09 if v==0 else .2+.8*abs(v)/6
            color=tuple(round((1-a)*248+a*s) for s in rgb)
            d.rounded_rectangle((x,y,x+140,y+59),radius=6,fill=color)
            d.text((x+70,y+29),f'{v:+d}' if v else '0',font=bold,anchor='mm',fill='white' if abs(v)>=4 else '#172530')
    for x,col,t in [(12,'#266598','More C9A-net successes'),(514,'#ab511c','More D-rule successes')]:
        d.rectangle((x,572,x+23,595),fill=col);d.text((x+35,583),t,font=f,anchor='lm',fill='#182b39')
    d.text((12,623),'Difference in successful teams (D-rule minus C9A-net)',font=f,anchor='lm',fill='#182b39')
    (ROOT/'fig').mkdir(exist_ok=True);im.save(ROOT/'fig/load.png',optimize=True)
def plot_replay(rows):
    from PIL import Image,ImageDraw,ImageFont
    image=Image.new('RGB',(1020,530),'white'); draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('arial.ttf',34); bold=ImageFont.truetype('arialbd.ttf',35)
    left,right,top,bottom=115,988,84,427
    def x(t):return left+(right-left)*t/240
    def y(b):return bottom-(bottom-top)*b/100
    for b in (0,25,50,75,100):
        draw.line((left,y(b),right,y(b)),fill='#d9e1e7',width=2)
        draw.text((left-11,y(b)),str(b),font=font,anchor='rm',fill='#142532')
    for t in (0,60,120,180,240):
        draw.text((x(t),bottom+26),str(t),font=font,anchor='mt',fill='#142532')
    draw.text((13,18),'SoC (%)',font=bold,fill='#142532')
    draw.text((570,519),'Physical tick',font=bold,anchor='ms',fill='#142532')
    for region,net,job,color in [(315,'N0','27','#007767'),(553,'N2','30','#185e9c'),(786,'N4','33','#ad4b23')]:
        data=entries(rows,job_id=job)
        pts=[(x(0),y(float(data[0]['before_battery'])))]
        for r in data:
            pts.append((x(int(r['state_tick'])),y(float(r['battery']))))
            if r['phase']=='completed':break
        draw.line(pts,fill=color,width=5)
        xx,yy=pts[-1];draw.ellipse((xx-7,yy-7,xx+7,yy+7),fill=color)
        draw.line((region,28,region+45,28),fill=color,width=5)
        draw.text((region+55,28),net,font=font,anchor='lm',fill='#142532')
    image.save(ROOT/'fig/replay.png',optimize=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--zip',type=Path,default=ROOT.parent/'C9A-Step12-Ablation-Windows.zip')
    p.add_argument('--tables-only',action='store_true')
    a=p.parse_args()
    require(hash_bytes(a.zip.read_bytes())==SHA,'Unexpected Step 12 ZIP')
    with zipfile.ZipFile(a.zip) as z:
        def manifest(name):
            return {k:v for v,k in (x.split('  ',1) for x in z.read(name).decode().splitlines())}
        original=manifest('SHA256SUMS.txt');released=manifest('SHA256SUMS-BUOC-12.txt')
        require(len(original)==1923 and all(released[n]==s==hash_bytes(z.read(n)) for n,s in original.items()),'Inherited payload')
        def read(n):
            b=z.read(n);h=hash_bytes(b); require(h==released[n],n);provenance[n]=h;return b
        def csvf(n):return list(csv.DictReader(io.StringIO(read(n).decode('utf-8-sig'))))
        old=csvf(S+'runs.csv'); new=csvf(U+'runs.csv'); full=[r for r in new if int(r['id'])<384]
        small=entries(old,branch='A');large=entries(old,branch='B'); ideal=entries(old,branch='ideal')
        require((len(old),len(small),len(large),len(new),len(full))==(462,27,432,392,384),'Coverage')
        require(len({r['job_id'] for r in old})==462 and len({r['id'] for r in new})==392,'Duplicate jobs')
        require(not any(json.loads(read(k))['missing'] for k in (S+'coverage.json',U+'coverage.json')),'Missing rows')
        require(totals(ideal)==[3,3,48,48,0,0,0],'References')
        for r in old+new:
            qualified=r['outcome']=='success' and not int(r['dead']) and not int(r['violations']) and int(r['ticks'])<=240 and r['qualified_exits']==r['robots']
            require(qualified==(r['success']=='True') and not int(r['violations']),'Qualification/safety')
        for path,table,keys,opportunity in [(S+'summary.csv',old,['branch','network','method'],'robots'),
                (S+'cells.csv',old,['branch','network','method','robots','stations','energy'],'robot_opportunities'),
                (U+'ablation.csv',full,['network','method'],'robots')]:
            for r in csvf(path):
                expected=[int(r[k]) for k in ('n','success','qualified_exits',opportunity,'violations','unserved','dead')]
                require(totals(entries(table,**{k:r[k] for k in keys}))==expected,path)
        pair10=[x for x in entries(csvf(S+'paired.csv'),scope='network') if x['n']=='36']; pair12=csvf(U+'paired.csv')
        for n,k in zip(N,LABELS,strict=True):
            result=[totals(entries(large,network=n,method=m)) for m in (C,D,L)]
            require(all(t[0]==36 and t[3]==1176 for t in result),'Confirmatory denominator')
            tab('Core'+k,[n]+[t[1] for t in result]+[t[2] for t in result])
            for t,m in zip(result,['Central','Rule','Learn'],strict=True):
                textint(k+m,t[1])
            b,t=pairs(large,pair10,n,C,D)
            if n in ('N0','N5'):
                key='Nominal' if n=='N0' else 'Outage'
                textint(key+'Joint',b[0]);textint(key+'OnlyCentral',b[1])
                M[key+'Magnitude']=f'{abs(t):.2f}'
            tab('Pair'+k,[n,*b,times(t)])
            b,t=pairs(large,pair10,n,D,L)
            tab('Learning'+k,[n,*b,times(t)])
        for m,k in [(D,'Rule'),(BC,'BC'),(L,'Learn')]:
            n,s,q,d,*_=totals(entries(small,method=m))
            require((n,d)==(9,90),'Small denominator')
            tab('Small'+k,[m,s,q]);textint('Holdout'+k,s);textint('HoldExit'+k,q)
            if m!=D:
                matches,mean=pairs(small,[r for r in csvf(S+'paired.csv') if r['scope']=='network' and r['n']=='9'],'N0',D,m)
                require(matches==[6,1,0,2],'Small paired results')
                M['HoldDelay'+k]=f'{mean:.2f}'
        for m,k in [(C,'Central'),(A,'Latest'),(B,'Buffered'),(G,'Charging'),(D,'Rule'),(L,'Learn')]:
            result=[totals(entries(full,network=n,method=m)) for n in N]
            require(all(r[0]==16 and r[3]==384 for r in result),'Dev denominator')
            label={B:'C9A-buffered (H8)',G:'H8 + local charge'}.get(m,m)
            tab('Dev'+k,[label]+[f'{r[1]} / {r[2]}' for r in result])
            for r,label in zip(result,LABELS,strict=True):textint('Dev'+label+k,r[1])
        for n,label in [('N2','Two'),('N4','Four')]:
            b,t=pairs(full,pair12,n,G,D);M['DevFaster'+label]=f'{abs(t):.0f}';textint('DevJoint'+label,b[0]);tab('DevPair'+label,[n,*b,times(t)])
            b,t=pairs(full,pair12,n,B,G);M['ChargeGain'+label]=f'{-t:.2f}';textint('ChargeMatched'+label,b[0])
        n2=csvf(T+'traces/n2_link_audit.csv')
        require(len(n2)==36 and all(x['solver_calls']=='0' for x in n2),'N2')
        for key,k in [('uplink_sent','LostSent'),('uplink_received','LostRecv'),('complete_batches','CompleteSets')]:
            textint(k,sum(int(x[key]) for x in n2))
        reports=csvf(T+'traces/summary.csv')
        for n,k,i in [('N0','Zero','27'),('N2','Two','30'),('N4','Four','33')]:
            r,=entries(reports,network=n,job_id=i)
            tab('Trace'+k,[n,i,r['uplink_received']+'/'+r['uplink_sent'],r['complete'],r['batches_applied'],r['solver_calls'],r['qualified_exits']])
        n4=csvf(T+'audit/N4_bounds.csv'); bound={}
        for r in csvf(T+'audit/N4_robots.csv'):
            d=abs(int(r['start_x'])-int(r['exit_x']))+abs(int(r['start_y'])-int(r['exit_y']))
            v=d+math.ceil((90-float(r['initial_soc']))/5)
            require(v==int(r['min_batches']),'Bound')
            bound[r['case']]=max(v,bound.get(r['case'],0))
        require(len(n4)==len(bound)==36 and all(bound[r['case']]==int(r['min_batches'])>34 and r['timeouts']=='0' for r in n4),'Bounds')
        textint('DelayLower',min(bound.values()));textint('DelayUpper',max(bound.values()))
        textint('DelayCalls',sum(int(r['solver_calls']) for r in n4))
        for m,k in [(C,'Central'),(A,'Latest'),(B,'Buffered')]:
            textint('AppliedFour'+k,sum(int(r['applied']) for r in entries(full,network='N4',method=m)))
            textint('SolvesTwo'+k,sum(int(r['solved']) for r in entries(full,network='N2',method=m)))
        require(all(sum(r['outcome']=='veto_early_release' and r['energy']=='tight' for r in entries(full,network='N4',method=m))==6 for m in (B,G)),'Veto counts')
        h=csvf(U+'horizons.csv')
        for horizon,k in zip(('1','4','8'),('One','Four','Eight'),strict=True):
            r,=entries(h,network='N4',horizon=horizon);require(r['n']=='2' and r['robots']=='32','Horizon denominator')
            textint('Horizon'+k,int(r['qualified_exits']))
        r=json.loads(gzip.decompress(read('study12/replays/0230.json.gz')))
        last=r['trace']['frames'][-1];before=r['trace']['frames'][-2]
        require(last['tick']==26 and last['reason']=='early_release'
                and before['state']['robots']['vehicle_7'][1]==19.98,'Job 230 replay')
        track=csvf(T+'traces/vehicle_4.csv')
        require(sum(int(x['moved']) for x in entries(track,job_id='33'))==16
                and any(x['state_tick']=='74' and float(x['battery'])==72.5 for x in entries(track,job_id='27')),'Robot trace')
        if not a.tables_only:plot_replay(track)
    matrix={}
    for robots,ports in itertools.product(('16','32','50'),('4','8')):
        g=entries(large,robots=robots,stations=ports);matrix[robots,ports]=[]
        for n in N:
            counts=[totals(entries(g,network=n,method=m)) for m in (D,C)]
            require(all(c[0]==6 for c in counts),'Load denominator')
            matrix[robots,ports].append(counts[0][1]-counts[1][1])
    if not a.tables_only:plot(matrix)
    b=chr(92)
    (ROOT/'numbers.tex').write_text('\n'.join(b+'newcommand{'+b+k+'}{'+v+'}' for k,v in M.items())+'\n',encoding='ascii')
    report=dict(source=a.zip.name,sha256=SHA,inherited_files=len(original),files=provenance,confirmatory=len(old),
                development=len(new),macros=len(M),checks=['raw vs summary, cells and ablation','paired outcomes and means',
                'qualification','coverage','36 N4 bounds and N2 solver audit','figure counts'])
    (ROOT/'audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('Verified 1923 inherited files, 462 confirmatory and 392 development rows.')

if __name__=='__main__':main()
