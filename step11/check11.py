"""Check archived evidence, the in-place LaTeX tables and the offline demo. Standard library only."""
from pathlib import Path
import csv,itertools,gzip,json,re,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'evidence-step11'
R=ROOT/'evidence-step10/report'
def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def need(ok,message):
    if not ok: raise ValueError(message)
def test_tables():
    t=(R/'results.tex').read_text(encoding='utf-8')
    def table(name):
        section=t.split('\\stepTable{tab:'+name+'}',1)[1].split('\\bottomrule',1)[0]
        lines=[l for l in section.splitlines() if re.match(r'^(?:N[0245]|[0-9]+|D-rule|D-BC|D-learn|Cross-passages|Rooms with doors|Offset aisles) &',l)]
        return [[s.strip().replace('$','').replace(',','') for s in l[:-2].split('&')] for l in lines]
    def eq(n,reference):
        got=table(n)
        need(got==reference,f'LaTeX table {n} differs: {got} vs {reference}')
    src=rows(P/'tables/cells.csv')
    grouped=[]
    for (n,m,b),rs in itertools.groupby(src,key=lambda r:(r['robots'],r['stations'],r['energy'])):
        d={r['network']:r for r in rs}
        grouped.append([n,m,b.title()]+[' / '.join(d[p][k+'_success'] for k in 'CDL') for p in ['N0','N2','N4','N5']])
    eq('load',grouped)
    f=rows(P/'tables/family.csv')
    eq('family',[[{'cross-passages':'Cross-passages','rooms-with-doors':'Rooms with doors','offset-aisles':'Offset aisles'}[k]]+[' / '.join(r[j+'_success'] for j in 'CDL') for r in f if r['family']==k] for k in ['cross-passages','rooms-with-doors','offset-aisles']])
    pair=[r for r in rows(R/'paired.csv') if r['scope']=='network']
    def cols(d,keys):return [d[k] for k in keys.split()]
    def fmt(v):return f'{float(v):+.2f}' if v else 'undefined'
    eq('pair',[cols(r,'network n both left_only right_only neither')+[fmt(r['makespan_delta'])] for r in pair if r['comparison']=='architecture'])
    net={r['network']:r for r in rows(P/'tables/network.csv')}
    names={'N0':'Nominal','N2':'30\\% loss','N4':'3 ticks per link','N5':'Outage 30--49'}
    eq('step10-architecture',[[k,names[k]]+cols(r,'C_success D_success C_qualified_exit D_qualified_exit')+[fmt(r['D_minus_C_pp'])]+[f'{float(r[x]):.2f}' if k!='N0' else '0' for x in ('C_R_pp','D_R_pp')] for k,r in net.items()])
    eq('large',[[k]+cols(r,'D_success L_success D_qualified_exit L_qualified_exit L_minus_D_both L_minus_D_D_only L_minus_D_L_only L_minus_D_neither')+[fmt(r['L_minus_D_makespan_delta'])] for k,r in net.items()])
    a={r['method']:r for r in rows(R/'summary.csv') if r['branch']=='A'}
    small=[]
    for m in ('D-rule','D-BC','D-learn'):
        r=a[m];z=next((q for q in pair if q['comparison'] in ('small_bc','small_learn') and q['right']==m),None)
        small.append([m,r['success']+'/9',r['qualified_exits']+'/90',r['unserved']+'/90']+([z['both'],fmt(z['makespan_delta'])] if z else ['---','---']))
    eq('small',small)
    eq('telemetry',[cols(r,'job_id network')+[r['uplink_received']+'/'+r['uplink_sent']]+cols(r,'complete server_updates batches_applied with_move_or_service solver_calls')+['/'.join(cols(r,'first_observed first_complete first_sent first_applied'))] for r in rows(P/'traces/summary.csv')[:3]])
    dev=rows(P/'dev/dev.csv')
    eq('dev',[[r['seed'],'Same tick' if r['mode']=='sync' else 'Latest']+cols(r,'steps solved applied nonempty qualified')+[r['success']+'/1',r['violations']] for r in dev if r['network']=='N2'])
    for r in dev:
        with gzip.open(P/'dev'/f"{r['case']}-{r['network']}-{r['mode']}.json.gz",'rt') as f: d=json.load(f)
        need({k:str(v) for k,v in d['row'].items()}==r and d['fixture']['split']=='development','Development row drift')
        frames=d['frames'];last=-1;bank=None;applied=0
        for x in frames:
            if x['ages'] is not None:
                bank=x['ages'];start=x['t']
                need(min(start-age for age in bank.values())>last and len(bank)==17,'Telemetry predates applied batch')
            if x['applied']:
                applied+=1
                if r['mode']=='latest':need(max(bank.values())+x['t']-start<8,'Expired report at execution')
                last=x['t'];bank=None
        need(applied==int(r['applied']) and int(r['solved'])==frames[-1]['solved'],'Development counters')
        need(sum(b>=50 for t,b in frames[-1]['state']['exits'].values())==int(r['qualified']),'Qualified dev exits')
    charts=re.findall(r'\\stepArt\{(fig[0-9]+_\w+)\}',t)
    need(len(set(charts))==10 and all((R/'fig11'/(k+'.png')).is_file() and (P/'figures'/(k+'.svg')).is_file() for k in charts),'Figure set incomplete')
    blob=(P/'demo.html').read_text(encoding='utf8').split('const data=',1)[1].split(';',1)[0]
    nets=json.loads(blob)['nets']
    need([len(nets[k][2]) for k in ('N0','N2','N4')]==[107,240,200],'Replay lengths')
    need(nets['N2'][2][171][1:4]==[17,1,0] and nets['N4'][2][199][0][4][3]=='dead' and nets['N0'][2][73][0][4][3]=='completed','Demo anchors')
    print('PASS: 8 LaTeX tables, 10 figure pairs, 6 development records, freshness at execution, 3 demo anchors.')
def main():
    if not __debug__:raise RuntimeError('Do not run with -O')
    for a in (['step11/audit11.py'],['step11/trace11.py'],['step11/plots11.py','--tables-only'],['-m','unittest','step11.test_trace11','-v'],['step11/demo11.py']):
        subprocess.run([sys.executable,'-B','-X','utf8',*a],cwd=ROOT,check=True)
    test_tables()
if __name__=='__main__':main()
