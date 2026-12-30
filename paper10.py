"""Generate LaTeX results and replay selection from the recorded benchmark."""
import argparse
from pathlib import Path
import json
from benchmark9 import write
from report10 import read_rows,paired
from run10 import read_design

def fmt(x):
    return '--' if x is None else f'{x:+.1f}'

def conclusions(table,keys):
    values=[f"{row['success']}/{row['n']} ({row['qualified_exits']}/{row['robots']} qualified exits)"
            for key in keys for row in table if (row['branch'],row['network'],row['method'])==key]
    return ', '.join(values)

def selections(rows):
    options={}
    for other in ('D-rule','D-learn'):
        right={(r['case'],r['network']):r for r in rows if r['branch']=='B' and r['method']==other}
        for a in (r for r in rows if r['branch']=='B' and r['method']=='C9A-net'):
            b=right.get((a['case'],a['network']))
            if b is None: continue
            if a['success'] and not b['success']: category='central-only'
            elif b['success'] and not a['success']: category='decentralized-only'
            elif a['success'] and b['success'] and a['ticks']!=b['ticks']: category='both-success-time-tradeoff'
            else: continue
            options.setdefault(category,dict(case=a['case'],network=a['network'],jobs=[a['job_id'],b['job_id']],
                                             methods=[a['method'],b['method']],outcomes=[a['outcome'],b['outcome']],
                                             ticks=[a['ticks'],b['ticks']]))
    return options

def render(output,rows,missing):
    data=json.loads((output/'report_data.json').read_text())
    table=data['table']
    pairs=[x for x in data['pairs'] if x['comparison']=='architecture' and x['scope']=='network']
    text=[r'\section{Results}',
          f'The registered benchmark has {len(rows)+len(missing)} runs, of which {len(rows)} yielded evaluable results.',
          r'The main comparison uses held-out families only. The Step 9 pilot informed the design and contributes no observations to the confirmatory tables.',
          r'Qualified team success requires all robots to reach EXIT with at least 50\% charge, with no recorded safety violation or depleted robot, within the applicable episode budget.',
          r'\begin{table}[t]',r'\centering',r'\begin{tabular}{llrrr}',r'\hline',
          r'Network & Method & QTSR & Qualified EXIT & Failures \\',r'\hline']
    for r in (x for x in table if x['branch']=='B'):
        text.append(f"{r['network']} & {r['method']} & {r['success']}/{r['n']} & {r['qualified_exits']}/{r['robots']} & {r['n']-r['success']} \\\\")
    text.extend([r'\hline',r'\end{tabular}',r'\caption{Branch B results pooled over the registered loads, charger counts and battery classes.}',r'\label{tab:step10-architecture}',r'\end{table}'])
    text.append('The signed makespan difference is D-rule minus C9A-net and is computed on paired joint successes only.')
    for r in pairs:
        text.append(f"In {r['network']}, among {r['n']} matched cases, {r['both']} both succeeded, "
                    f"{r['left_only']} succeeded only with C9A-net, {r['right_only']} only with D-rule, "
                    f"and {r['neither']} neither. Mean paired makespan difference in ticks was {fmt(r['makespan_delta'])}.")
    text.append(r'\paragraph{Learning on the original holdout.}')
    for r in (x for x in table if x['branch']=='A'):
        text.append(f"{r['method']} qualified {r['success']} of {r['n']} teams and {r['qualified_exits']} of {r['robots']} robots.")
    text.append(r'\paragraph{Learning at higher loads.}')
    for r in (x for x in data['pairs'] if x['comparison']=='large_learning' and x['scope']=='network'):
        text.append(f"In {r['network']}, D-learn completed {r['right_only']} cases missed by D-rule, "
                    f"while D-rule completed {r['left_only']} cases missed by D-learn. "
                    f"Mean paired difference (D-learn minus D-rule) was {fmt(r['makespan_delta'])} ticks on {r['both']} joint successes.")
    text.extend([r'\section{Threats to Validity}',
                 'Each main cell contains at most three independently authored family and seed combinations. '
                 'The paired analyses are descriptive. Fleet size, physical topology, and communication traffic can jointly affect the results. '
                 'The centralized-network protocol waits for a complete observation batch and its outcome under packet loss should be attributed to that protocol. '
                 'Timing and waiting computed on served or jointly successful cases are subject to selection; completion and unserved counts accompany them. '
                 'Routing and dispatch are compared as systems. Simulator runs do not establish robot-hardware timing, radio behavior, or physical safety. '
                 'Wall-clock measurements may reflect parallel execution. Central server response time and decentralized policy compute time measure different scopes.'])
    if missing:
        text.append(f'{len(missing)} registered runs were unavailable and are listed in the coverage manifest.')
    (output/'results.tex').write_text('\n'.join(text)+'\n',encoding='utf-8')
    write(output/'replay_selection.json',selections(rows))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--execution',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    rows,missing=read_rows(a.execution,read_design())
    render(a.out,rows,missing)
