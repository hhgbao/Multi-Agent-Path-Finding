"""Produce paired tables and vector figures from immutable job records."""
import argparse
from collections import Counter,defaultdict
import csv
import html
import json
from pathlib import Path

from benchmark9 import percentile,write
from run10 import read_design

def read_rows(root,design):
    by_id={}
    jobs={j['id']:j for j in design['jobs']}
    fixtures={c['case_id']:c for c in design['fixtures']}
    for p in sorted(root.glob('*/rows/*.json')):
        row=json.loads(p.read_text())
        i=row['job_id']
        job=jobs[i]
        case=fixtures[job['fixture']]
        if i in by_id or (row['case'],row['method'],row['network'],row['branch'],row['input_hash'],row['network_seed'])!=(
                job['fixture'],job['method'],job['profile'],job['branch'],case['input_hash'],case.get('network_seed',case['seed'])):
            raise ValueError(f'Duplicate or invalid result {p}')
        by_id[i]=row
    return [by_id[i] for i in sorted(by_id)],[v for i,v in jobs.items() if i not in by_id]

def csv_save(path,rows):
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',encoding='utf-8',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

def mean(seq):
    return sum(seq)/len(seq) if seq else None

def summary(rows):
    w=[t for r in rows for t in r['waits']]
    result={k:sum(r[k] for r in rows) for k in ('success','qualified_exits','robots','dead','qualified_exit_120',
            'episode_timeout','violations','vertex_conflicts','edge_swaps','capacity_events','unserved','demand_count')}
    result['battery_failure']=sum(r['outcome']=='battery_failure' for r in rows)
    result['command_expired']=sum(r['outcome']=='command_expired' for r in rows)
    result['solver_timeouts']=sum(r['solver_timeouts'] or 0 for r in rows) if rows and rows[0]['solver_timeouts'] is not None else None
    result.update(n=len(rows),qtsr=mean([r['success'] for r in rows]),
                  robot_completion=result['qualified_exits']/result['robots'] if result['robots'] else None,
                  unserved_rate=result['unserved']/result['demand_count'] if result['demand_count'] else None,
                  wait_max=max(w,default=None),wait_p95=percentile(w,.95),
                  **{k+'_median':percentile([r[k] for r in rows if r[k] is not None],.5)
                     for k in ('wall_s','cpu_s','bytes','bytes_per_robot','decision_policy_p95_ms',
                               'server_response_p95_ms','recovery_ticks')})
    return result

def paired(a,b):
    left={r['case']:r for r in a}
    right={r['case']:r for r in b}
    common=[(left[k],right[k]) for k in sorted(left.keys()&right.keys())]
    if any(p['input_hash']!=q['input_hash'] or p['network_seed']!=q['network_seed'] for p,q in common):
        raise ValueError('Unmatched fixtures')
    shared=[q['makespan']-p['makespan'] for p,q in common if p['success'] and q['success']]
    return dict(n=len(common),both=len(shared),left_only=sum(p['success'] and not q['success'] for p,q in common),
                right_only=sum(q['success'] and not p['success'] for p,q in common),
                neither=sum(not p['success'] and not q['success'] for p,q in common),
                qtsr_delta=mean([int(q['success'])-int(p['success']) for p,q in common]),
                qualified_fraction_delta=mean([(q['qualified_exits']-p['qualified_exits'])/p['robots'] for p,q in common]),
                makespan_delta=mean(shared))

def groups(rows,keys):
    out=defaultdict(list)
    for r in rows: out[tuple(r[x] for x in keys)].append(r)
    return sorted(out.items())

def svg(path,title,subtitle,headers,labels,values,heat=False):
    width=1160
    left=310
    col=(width-left-30)//len(headers)
    height=130+len(labels)*42
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
           f'<title>{html.escape(title)}</title><desc>{html.escape(subtitle)}</desc>',
           f'<rect width="{width}" height="{height}" fill="white"/>']
    def label(x,y,s,size=15,color='#18304c',weight=400):
        parts.append(f'<text x="{x}" y="{y}" font-family="Arial,sans-serif" font-size="{size}" fill="{color}" font-weight="{weight}">{html.escape(str(s))}</text>')
    label(24,35,title,27,weight=700)
    label(24,62,subtitle,15)
    for i,h in enumerate(headers): label(left+i*col+8,99,h,16,weight=700)
    for j,(name,cells) in enumerate(zip(labels,values,strict=True)):
        y=108+j*42
        label(24,y+25,name,16,weight=700)
        for i,(s,v) in enumerate(cells):
            x=left+i*col
            if heat and v is not None:
                color='#cce8de' if v>0 else '#f6ddd0' if v<0 else '#edf3fa'
            else: color='#edf3fa'
            parts.append(f'<rect x="{x}" y="{y}" width="{col-8}" height="35" rx="4" fill="{color}"/>')
            if not heat and v is not None:
                parts.append(f'<rect x="{x}" y="{y+32}" width="{(col-8)*v:.2f}" height="3" fill="#156d8f"/>')
            if heat and '   ' in s:
                first,second=s.split('   ',1)
                label(x+8,y+15,first,13,weight=700)
                label(x+8,y+29,second,11)
            else:
                label(x+8,y+23,s,14)
    path.write_text('\n'.join(parts+['</svg>']),encoding='utf-8')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--execution',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    design=read_design()
    rows,missing=read_rows(args.execution,design)
    output=args.out
    output.mkdir(parents=True,exist_ok=True)
    keys=['branch','network','method']
    cohorts=[('architecture', ['C9A-net','D-rule']),('large_learning',['D-rule','D-learn']),
             ('small_bc',['D-rule','D-BC']),('small_learn',['D-rule','D-learn']),('small_imitation',['D-BC','D-learn'])]
    table=[dict(**dict(zip(keys,k)),**summary(v)) for k,v in groups(rows,keys)]
    cells=['branch','robots','stations','energy','network','method']
    csv_save(output/'cells.csv',[{**summary(v),**dict(zip(cells,k)),'robot_opportunities':sum(r['robots'] for r in v)} for k,v in groups(rows,cells)])
    csv_save(output/'summary.csv',table)
    pairs=[]
    for name,(left,right) in cohorts:
        branch='A' if name.startswith('small') else 'B'
        subset=[r for r in rows if r['branch']==branch and r['method'] in (left,right)]
        for keyset in (['network'],['network','robots'],['network','family'],['network','robots','stations','energy']):
            for k,v in groups(subset,keyset):
                pairs.append(dict(comparison=name,scope='+'.join(keyset),left=left,right=right,
                                  **dict(zip(keyset,k)),**paired([x for x in v if x['method']==left],
                                                               [x for x in v if x['method']==right])))
    csv_save(output/'paired.csv',pairs)
    network_deltas=[]
    for (method,),rs in groups([r for r in rows if r['branch']=='B'],['method']):
        for network in ('N2','N4','N5'):
            network_deltas.append(dict(method=method,reference='N0',network=network,
                                       **paired([r for r in rs if r['network']=='N0'],[r for r in rs if r['network']==network])))
    csv_save(output/'network_deltas.csv',network_deltas)
    failures=[dict(branch=k[0],network=k[1],method=k[2],outcome=k[3],n=len(v)) for k,v in
              groups(rows,['branch','network','method','outcome']) if k[3]!='success']
    csv_save(output/'failures.csv',failures)
    csv_save(output/'runs.csv',[dict(r,waits=json.dumps(r['waits']),violation_types=json.dumps(r['violation_types'])) for r in rows])
    write(output/'coverage.json',dict(registered=len(design['jobs']),completed=len(rows),missing=missing,
                                    infrastructure_logs=len(list(args.execution.glob('*/errors/*.txt')))))
    networks=('N0','N2','N4','N5')
    nload=(16,32,50)
    completed={(k[0],k[1],k[2]):summary(v) for k,v in groups([r for r in rows if r['branch']=='B'],['robots','method','network'])}
    labels=[]
    values=[]
    for n in nload:
        for method in ('C9A-net','D-rule','D-learn'):
            labels.append(f'{n} robots  /  {method}')
            line=[]
            for network in networks:
                d=completed.get((n,method,network))
                line.append((f"{d['success']}/{d['n']}  ({d['qtsr']:.0%})",d['qtsr']) if d else ('—',None))
            values.append(line)
    svg(output/'qtsr.svg','Qualified team success by fleet size','Branch B · pooled over charger counts and battery classes',networks,labels,values)
    values=[]
    for n in nload:
        line=[]
        for network in networks:
            d=next((r for r in pairs if r['comparison']=='architecture' and r['scope']=='network+robots'
                    and r['network']==network and r['robots']==n),None)
            delta=d['makespan_delta'] if d else None
            subtitle=(f"{delta:+.1f} ticks" if delta is not None else '—')+(
                f"   both {d['both']} / only C {d['left_only']} / only D {d['right_only']}" if d else '')
            line.append((subtitle,delta))
        values.append(line)
    svg(output/'paired_makespan.svg','Paired makespan and completion discordance',
        'D-rule minus C9A-net; time uses joint successes. C and D denote the two methods.',
        networks,[f'{n} robots' for n in nload],values,True)
    write(output/'report_data.json',dict(table=table,pairs=pairs,network_deltas=network_deltas,failures=failures))
    print(len(rows),len(missing),len(table),len(pairs))

if __name__=='__main__': main()

