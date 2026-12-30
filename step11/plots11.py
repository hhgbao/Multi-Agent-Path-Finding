"""Step 11: audit Step 10 tables and draw branch B figures (Python 3.10+, Pillow for PNG).
Run from any directory. Does not modify the source evidence or use pilot outcomes.
"""
import argparse
import csv
import hashlib
import html
import json
import math
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'evidence-step10'
REPORT = SOURCE / 'report'
TABLE = ROOT / 'evidence-step11' / 'tables'
FIG = ROOT / 'evidence-step11' / 'figures'
C, D, L = METHODS = ('C9A-net', 'D-rule', 'D-learn')
NETWORK = {'N0': 'Ideal', 'N2': '30% loss', 'N4': '+3 ticks / link', 'N5': 'Outage'}
LOADS = (16, 32, 50)
PORTS = (4, 8)
COMPARISONS = {'architecture': ('B', C, D), 'large_learning': ('B', D, L),
               'small_learn': ('A', D, L), 'small_bc': ('A', D, 'D-BC'),
               'small_imitation': ('A', 'D-BC', L)}
SCOPES = ('network', 'network+robots', 'network+family', 'network+robots+stations+energy')
SIZES = {'runs': 462, 'summary': 16, 'cells': 154, 'paired': 182, 'network_deltas': 9}


def require(cond, message):
    if not cond:
        raise ValueError(message)


def load(name):
    with (REPORT / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
        data = list(csv.DictReader(f))
    require(len(data) == SIZES[name], 'Row count mismatch in ' + name)
    return data


def save(name, rows):
    with (TABLE / (name + '.csv')).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def groups(rows, keys):
    grouped = defaultdict(list)
    for r in rows:
        grouped[tuple(r[k] for k in keys)].append(r)
    return grouped


def single(rows, keys):
    grouped = groups(rows, keys)
    require(all(len(v) == 1 for v in grouped.values()), f'Duplicate row for {keys}')
    return {k: v[0] for k, v in grouped.items()}


def check(row, values):
    for k, val in values.items():
        true = (row[k] == '' if val is None else
                math.isclose(float(row[k]), val, abs_tol=1e-8, rel_tol=1e-10))
        require(true, f'{k} expected {val} in {row}')


def read_runs():
    p = SOURCE / 'design.json'
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    require(h == (SOURCE / 'design.sha256').read_text().strip(), 'Design checksum')
    design = json.loads(p.read_bytes())
    jobs = {str(j['id']): j for j in design['jobs']}
    fixtures = {f['case_id']: f for f in design['fixtures']}
    rows = load('runs')
    require({r['job_id'] for r in rows} == jobs.keys() and len(jobs) == len(rows), 'Job coverage')
    for r in rows:
        job = jobs[r['job_id']]
        f = fixtures[job['fixture']]
        attrs = {k: f[k] for k in ('input_hash', 'family', 'seed', 'robots', 'stations', 'energy')}
        attrs.update(network_seed=f.get('network_seed', f['seed']), network=job['profile'],
                     case=job['fixture'], method=job['method'], branch=job['branch'])
        require(all(str(v) == r[k] for k, v in attrs.items()), f"Unmatched job {r['job_id']}")
        for k in ('success', 'episode_timeout'):
            require(r[k] in ('False', 'True'), f'Unexpected {k}')
            r[k] = int(r[k] == 'True')
        qualified = (r['outcome'] == 'success' and r['qualified_exits'] == r['robots'] and
                     r['dead'] == r['violations'] == '0' and int(r['ticks']) <= 240)
        require(r['success'] == qualified, 'Qualification mismatch')
        if r['success']:
            require(int(r['makespan']) == int(r['ticks']), 'Makespan mismatch')
        r['waits'] = json.loads(r['waits'])
        require(len(r['waits']) == int(r['wait_n']) == int(r['demand_count']) - int(r['unserved']),
                'Wait denominator')
    return rows, h


def describe(rs):
    waits = sorted(t for r in rs for t in r['waits'])
    ix = (len(waits) - 1) * .95
    q = waits[int(ix)] + (ix % 1) * (waits[math.ceil(ix)] - waits[int(ix)]) if waits else None
    metrics = {k: sum(int(r[k]) for r in rs) for k in (
        'success', 'qualified_exits', 'robots', 'dead', 'qualified_exit_120', 'episode_timeout',
        'violations', 'vertex_conflicts', 'edge_swaps', 'capacity_events', 'unserved', 'demand_count')}
    metrics.update(n=len(rs), wait_p95=q, wait_max=max(waits, default=None),
                   qtsr=metrics['success'] / len(rs), robot_completion=metrics['qualified_exits'] / metrics['robots'],
                   unserved_rate=metrics['unserved'] / metrics['demand_count'],
                   solver_timeouts=sum(int(r['solver_timeouts']) for r in rs) if rs[0]['solver_timeouts'] else None)
    for k in ('battery_failure', 'command_expired'):
        metrics[k] = sum(r['outcome'] == k for r in rs)
    for k in ('wall_s', 'cpu_s', 'bytes', 'bytes_per_robot', 'decision_policy_p95_ms',
              'server_response_p95_ms', 'recovery_ticks'):
        nums = [float(r[k]) for r in rs if r[k]]
        metrics[k + '_median'] = median(nums) if nums else None
    return metrics


def paired(left, right):
    a, b = [single(rs, ('case', 'input_hash', 'network_seed')) for rs in (left, right)]
    require(a.keys() == b.keys() and len(a) > 0, 'Unmatched inputs')
    pairs = [(a[k], b[k]) for k in sorted(a)]
    times = [int(y['makespan']) - int(x['makespan']) for x, y in pairs if x['success'] and y['success']]
    return dict(n=len(pairs), both=len(times),
                left_only=sum(x['success'] > y['success'] for x, y in pairs),
                right_only=sum(x['success'] < y['success'] for x, y in pairs),
                neither=sum(x['success'] + y['success'] == 0 for x, y in pairs),
                qtsr_delta=mean(y['success'] - x['success'] for x, y in pairs),
                qualified_fraction_delta=mean((int(y['qualified_exits']) - int(x['qualified_exits'])) /
                                              int(x['robots']) for x, y in pairs),
                makespan_delta=mean(times) if times else None)


def verify(rows):
    for table, keys in [('summary', ('branch', 'network', 'method')),
                        ('cells', ('branch', 'robots', 'stations', 'energy', 'network', 'method'))]:
        source = single(load(table), keys)
        grouped = groups(rows, keys)
        require(source.keys() == grouped.keys(), f'{table} key mismatch')
        for key, rs in grouped.items():
            vals = describe(rs)
            if table == 'cells':  # robots denotes load here, unlike summary.csv.
                vals['robot_opportunities'] = vals.pop('robots')
                require(len({r['family'] for r in rs}) == len(rs) == 3, f'Family coverage {key}')
            check(source[key], vals)
    expected = single(load('paired'), ('comparison', 'scope', 'network', 'robots', 'stations', 'energy', 'family'))
    for comparison, (branch, left, right) in COMPARISONS.items():
        subset = [r for r in rows if r['branch'] == branch and r['method'] in (left, right)]
        for scope in SCOPES:
            fields = scope.split('+')
            for key, rs in groups(subset, fields).items():
                attrs = dict(zip(fields, key))
                index = (comparison, scope, *(attrs.get(k, '') for k in
                                             ('network', 'robots', 'stations', 'energy', 'family')))
                orig = expected.pop(index)
                require((orig['left'], orig['right']) == (left, right), f'Pair orientation {index}')
                check(orig, paired(*([r for r in rs if r['method'] == m] for m in (left, right))))
    require(not expected, 'Unexpected paired row')
    B = [r for r in rows if r['branch'] == 'B']
    nets = groups(B, ('method', 'network'))
    expected = single(load('network_deltas'), ('method', 'reference', 'network'))
    for m in METHODS:
        for p in list(NETWORK)[1:]:
            check(expected.pop((m, 'N0', p)), paired(nets[m, 'N0'], nets[m, p]))
    require(not expected, 'Unexpected network delta')
    return B


def aggregate(B, fields):
    out = []
    for key, bucket in sorted(groups(B, fields).items()):
        sub = groups(bucket, ('method', 'network'))
        fam = len({r['family'] for r in bucket})
        baseline = {m: describe(sub[m, 'N0'])['qtsr'] for m in METHODS}
        for net in NETWORK:
            result = dict(zip(fields, key))
            result.update(network=net, pairs=len(sub[C, net]), families=fam, evidence='descriptive_only',
                          cases='|'.join(sorted(r['case'] for r in sub[C, net])))
            for m, abbr in zip(METHODS, 'CDL'):
                rs = sub[m, net]
                metrics = describe(rs)
                result[abbr + '_success'] = metrics['success']
                result[abbr + '_QTSR_pct'] = 100 * metrics['qtsr']
                result[abbr + '_R_pp'] = 100 * (baseline[m] - metrics['qtsr'])
                result[abbr + '_qualified_exit'] = metrics['qualified_exits']
                result['robot_opportunities'] = metrics['robots']
                result[abbr + '_job_ids'] = '|'.join(r['job_id'] for r in sorted(rs, key=lambda r:r['case']))
            for a, b, name in ((C, D, 'D_minus_C'), (D, L, 'L_minus_D')):
                comparison = paired(sub[a, net], sub[b, net])
                result[name + '_pp'] = 100 * comparison['qtsr_delta']
                for k in ('both', 'left_only', 'right_only', 'neither', 'makespan_delta'):
                    suffix = {'left_only': name[-1]+'_only', 'right_only': name[0]+'_only'}.get(k, k)
                    result[name + '_' + suffix] = comparison[k]
            out.append(result)
    return out


def tables(B, sha):
    outputs = {}
    for name, fields in [('network', ()), ('family', ('family',)), ('load', ('robots',)),
                         ('ports', ('stations',)), ('load_ports', ('robots','stations')),
                         ('cells', ('robots','stations','energy')),
                         ('fixtures', ('family','seed','network_seed','robots','stations','energy'))]:
        outputs[name] = aggregate(B, fields)
        save(name, outputs[name])
    missed = [{k:r[k] for k in ('job_id', 'case', 'network', 'method', 'outcome', 'success',
                                'qualified_exits', 'robots')} for r in B if r['outcome']=='success' and not r['success']]
    if missed:
        save('completed_below_target', missed)
    hashes = {f'{k}.csv': hashlib.sha256((REPORT / (k + '.csv')).read_bytes()).hexdigest() for k in SIZES}
    (TABLE / 'audit.json').write_text(json.dumps(dict(passed=True, source_sha256=hashes,
        design_sha256=sha, rows_checked=SIZES, branch_B_runs=len(B),
        completed_below_target=len(missed), output_rows={name:len(v) for name,v in outputs.items()}), indent=2)+'\n', encoding='utf-8')
    (TABLE / 'README.md').write_text("""# Reading the Step 11 tables

Every table describes the **same 432 Branch B jobs** at a different resolution. Do not add rows across files.
C denotes C9A-net, D denotes D-rule and L denotes D-learn. Stations are single ports.
The column pairs is the team denominator per method. Robot opportunities count all robot starts per method.
QTSR_pct gives the absolute percentage of qualified teams. R_pp is that method's N0 percentage minus
its current percentage for the same inputs. A negative R means a gain. The original network_deltas.csv
uses the opposite sign and fractional units. D_minus_C_pp and L_minus_D_pp are percentage-point differences.
Each makespan_delta is in ticks, following its column's sign and restricted to the corresponding both group.
Blank means no joint success. Cases and job IDs align in order, separated by vertical bars.

The completed_below_target table lists three jobs where raw task completion still failed the EXIT battery criterion.
QTSR uses the qualified success field. Counting raw outcomes would overstate qualified success.

The finest design cell contains three map families, one seed each. Pooling two battery levels gives six
matched cases per fleet and port count but still three families. All estimates are descriptive.
Read the plot numbers as observations in this design. No inferential threshold was registered.
The Step 10 paired.csv file has separate family and load/capacity/energy summaries. The fully crossed
rows in fixtures.csv come from runs.csv. The script checks the source summaries and the original
matched comparisons independently, including Branch A. audit.json records input hashes.
""", encoding='utf-8')
    return outputs


INK, MUTED, GRID, CLOUD = '#122C42', '#425C70', '#CEDAE2', '#EDF2F5'
COL = {C: '#185E9C', D: '#B7470B', L: '#007767'}
SCALE = 3


@lru_cache(maxsize=None)
def font(size, bold):
    from PIL import ImageFont
    for family in (('arialbd.ttf','arial.ttf'), ('LiberationSans-Bold.ttf','LiberationSans-Regular.ttf'),
                   ('DejaVuSans-Bold.ttf','DejaVuSans.ttf')):
        try:
            return ImageFont.truetype(family[0 if bold else 1], SCALE * size)
        except OSError:
            pass
    raise RuntimeError('Install Arial, Liberation Sans or DejaVu Sans for PNG export.')


class Canvas:
    """Draw with identical coordinates in vector format and a 3x raster."""
    def __init__(self, name, h, title, subtitle):
        from PIL import Image, ImageDraw
        self.name = name
        self.im = Image.new('RGB', (1200*SCALE,h*SCALE), 'white')
        self.draw = ImageDraw.Draw(self.im)
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{h}" viewBox="0 0 1200 {h}" role="img">',
                    '<title>'+html.escape(title)+'</title><desc>'+html.escape(subtitle)+'</desc>',
                    '<rect width="100%" height="100%" fill="white"/>']
        self.text(20,29,title,31,INK,True)
        self.text(20,66,subtitle,21,MUTED)

    def text(self,x,y,t,size=21,color=INK,bold=False,where='l'):
        t = str(t)
        anchor = dict(l='start',r='end',m='middle')[where]
        weight = 700 if bold else 400
        self.svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="Arial,Liberation Sans,sans-serif" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" dominant-baseline="central">{html.escape(t)}</text>')
        self.draw.text((SCALE*x,SCALE*y), t, fill=color, font=font(size,bold),anchor=where+'m')

    def rect(self,x,y,w,h,c):
        if w <= 0 or h <= 0:
            return
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')
        self.draw.rectangle((x*SCALE,y*SCALE,(x+w)*SCALE,(y+h)*SCALE),fill=c)

    def dot(self,x,y,r,c):
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>')
        self.draw.ellipse(((x-r)*SCALE,(y-r)*SCALE,(x+r)*SCALE,(y+r)*SCALE),fill=c)

    def finish(self):
        (FIG / (self.name+'.svg')).write_text('\n'.join(self.svg+['</svg>']),encoding='utf-8')
        self.im.save(FIG / (self.name+'.png'),dpi=(450,450))


def heatmap(t):
    c = Canvas('fig09_heatmap',662,'Qualified team success gap by fleet and port count',
               'D-rule (D) minus C9A-net (C) in percentage points. Each gap shows both success counts underneath.')
    c.text(24,116,'Robots',22,INK,True)
    c.text(143,116,'Ports',22,INK,True)
    for j,(net,desc) in enumerate(NETWORK.items()):
        c.text(335+240*j,116,net+'  '+desc,22,INK,True,'m')
    lookup = single(t['load_ports'], ('robots','stations','network'))
    for i,n in enumerate(LOADS):
        y0 = 139+144*i
        c.rect(16,y0,105,135,CLOUD)
        c.text(69,y0+66,n,30,INK,True,'m')
        for k,s in enumerate(PORTS):
            y = y0 + 69*k
            c.text(170,y+32,s,26,INK,True,'m')
            for j,net in enumerate(NETWORK):
                result = lookup[str(n),str(s),net]
                require(result['pairs']==6 and result['families']==3,'Heatmap denominator')
                v = result['D_minus_C_pp']
                x = 218+240*j
                base = COL[D if v>0 else C]
                amp = abs(v)/100
                color = '#'+''.join(f'{round((1-amp)*a+amp*int(base[l:l+2],16)):02x}'
                                     for l,a in ((1,244),(3,246),(5,248)))
                tc = 'white' if amp >= .66 else INK
                c.rect(x,y,234,66,color)
                label = (f'{v:+.1f}' if v else '0.0').replace('-','−')
                c.text(x+117,y+19,label+'†',26,tc,True,'m')
                c.text(x+117,y+48,f"D {result['D_success']}   ·   C {result['C_success']}",20,tc,False,'m')
    c.text(20,594,'−  C9A-net leads',22,COL[C],True)
    c.text(287,594,'0  Same count',22,MUTED,True)
    c.text(545,594,'+  D-rule leads',22,COL[D],True)
    c.text(1172,594,'Scale   −100 to +100 pp',21,MUTED,False,'r')
    c.text(20,636,'†  Descriptive only. Each cell pools six matched cases (three map families × two battery levels).',22,MUTED)
    c.finish()


def load_plot(t):
    c = Canvas('fig05_load',650,'Qualified teams by fleet size',
               'Each bar counts successful teams out of 12 cases. A full bar represents 100% of the cases at that load.')
    lookup = single(t['load'], ('robots','network'))
    c.text(20,116,'Profile',22,INK,True)
    c.text(179,116,'Policy',22,INK,True)
    for j,n in enumerate(LOADS):
        c.text(446+j*293,116,f'{n} robots',23,INK,True,'m')
    for i,(net,desc) in enumerate(NETWORK.items()):
        y = 140+i*115
        c.rect(18,y,1160,1,GRID)
        c.text(20,y+38,net,24,INK,True)
        c.text(20,y+70,desc,20,MUTED)
        for k,m in enumerate(METHODS):
            yy = y + 25 + k*33
            c.text(179,yy,m,21,COL[m],True)
            for j,n in enumerate(LOADS):
                x = 319+293*j
                r = lookup[str(n),net]
                v = r['CDL'[k]+'_success']
                c.rect(x,yy-8,192,16,CLOUD)
                c.rect(x,yy-8,192*v/r['pairs'],16,COL[m])
                c.text(x+258,yy,f"{v}/{r['pairs']}",21,INK,True,'r')
    c.rect(18,600,1160,1,GRID)
    c.text(20,625,'Each load includes three map families, two port counts and two battery levels. Branch B only.',21,MUTED)
    c.finish()


def wait_plot(summary):
    c = Canvas('fig06_wait',673,'Time to first charge and requests left unserved',
               'Wait includes travel from first eligibility to docking. The 95th percentile and maximum cover served robots only.')
    for x,t in ((20,'Net'),(106,'Policy'),(249,'Wait in ticks'),(690,'P95'),(790,'Max'),(903,'Unserved / eligible')):
        c.text(x,110,t,22,INK,True)
    for ticks in (0,60,120,180,240):
        x = 250+ticks*1.57
        c.text(x,144,ticks,18,MUTED,False,'m')
        c.rect(x,160,1,448,CLOUD)
    for i,net in enumerate(NETWORK):
        y = 160+i*112
        c.rect(19,y,1158,1,GRID)
        c.text(20,y+55,net,24,INK,True)
        for k,m in enumerate(METHODS):
            row = summary[m,net]
            p, mx = row['wait_p95'], row['wait_max']
            yy = y + 23 + k*33
            c.text(106,yy,m,21,COL[m],True)
            if p is not None:
                x1,x2 = 250+p*1.57,250+mx*1.57
                c.rect(x1,yy-2,x2-x1,4,COL[m])
                c.dot(x1,yy,7,COL[m])
                c.rect(x2-6,yy-6,12,12,COL[m])
            else:
                c.text(275,yy,'No service',20,MUTED)
            c.text(738,yy,f'{p:g}' if p is not None else '—',21,INK,True,'r')
            c.text(836,yy,mx if mx is not None else '—',21,INK,True,'r')
            c.rect(893,yy-6,144,12,CLOUD)
            c.rect(893,yy-6,144*row['unserved_rate'],12,COL[m])
            c.text(1174,yy,f"{row['unserved']}/{row['demand_count']}",20,INK,False,'r')
    c.rect(19,608,1158,1,GRID)
    c.dot(27,640,7,INK)
    c.text(44,640,'P95',21,INK,True)
    c.rect(120,634,12,12,INK)
    c.text(141,640,'Maximum',21,INK,True)
    c.text(302,640,'Branch B pools 36 runs per row. An unserved request contributes no waiting time sample.',20,MUTED)
    c.finish()


def time_plot(t,summary):
    c = Canvas('fig07_time',575,'Paired makespan and execution cost',
               'Mean tick differences use joint successes. Median wall times include all 36 runs per row.')
    c.text(23,116,'Simulation time (ticks)',24,INK,True)
    c.text(717,116,'Wall time (seconds)',24,INK,True)
    c.rect(683,106,1,365,GRID)
    for k in (-5,0,5,10,15,20):
        x = 346+11*k
        c.text(x,155,k,18,MUTED,False,'m')
        c.rect(x,173,1,304,GRID if k==0 else CLOUD)
    c.text(661,155,'Pairs',19,MUTED,True,'r')
    for k in (0,30,60,90,120):
        x = 854+k*2
        c.text(x,155,k,18,MUTED,False,'m')
        c.rect(x,173,1,304,CLOUD)
    for i,net in enumerate(NETWORK):
        y = 174+i*78
        c.rect(20,y,645,1,GRID)
        c.rect(714,y,461,1,GRID)
        c.text(23,y+39,net,21,INK,True)
        v = t['network'][i]
        for k,(diff,abbr,m) in enumerate((('D_minus_C','D-rule − C9A-net',D),('L_minus_D','D-learn − D-rule',L))):
            yy = y+23+k*31
            c.text(80,yy,abbr,19,COL[m],True)
            delta = v[diff+'_makespan_delta']
            if delta is not None:
                x = 346+delta*11
                c.rect(min(x,346),yy-5,abs(x-346),10,COL[m])
                c.text(x+9 if delta>=0 else 357,yy,f'{delta:+.2f}'.replace('-','−'),18,INK,True)
            else:
                c.text(356,yy,'No joint successes',18,MUTED)
            c.text(658,yy,v[diff+'_both'],20,INK,True,'r')
        for k,m in enumerate(METHODS):
            yy = y+15+23*k
            v2 = summary[m,net]['wall_s_median']
            c.text(717,yy,m,18,COL[m],True)
            c.rect(854,yy-6,2*v2,12,COL[m])
            c.text(1166,yy,f'{v2:.1f}',19,INK,True,'r')
    c.rect(20,486,1155,1,GRID)
    c.text(20,513,'Positive differences mean the first named policy took longer. Zero pairs leave the difference undefined.',21,MUTED)
    c.text(20,547,'Parallel execution and early failures affect wall time. Complete CPU times are unavailable for C9A-net.',21,MUTED)
    c.finish()


def loss_plot(summary):
    c = Canvas('fig08_loss',496,'Packet loss and qualified completion',
               'Branch B compares the two measured loss levels, with no added delay or blackout.')
    for j,(field,title,den) in enumerate((('success','Teams',36),('qualified_exits','Robots reaching EXIT',1176))):
        x = 24+j*591
        c.text(x,119,title+f'  (n = {den:,})',24,INK,True)
        for k in (0,25,50,75,100):
            xx=x+158+2.53*k
            c.text(xx,159,f'{k}%',18,MUTED,False,'m')
            c.rect(xx,177,1,242,GRID)
        for i,m in enumerate(METHODS):
            y = 179+i*83
            c.rect(x,y,560,1,GRID)
            c.text(x,y+40,m,21,COL[m],True)
            for k,net in enumerate(('N0','N2')):
                yy=y+23+k*33
                count = summary[m,net][field]
                c.text(x+141,yy,net,18,MUTED,True,'r')
                c.rect(x+158,yy-6,253,12,CLOUD)
                c.rect(x+158,yy-6,253*count/den,12,COL[m])
                c.text(x+557,yy,f'{count}  ({count/den:.1%})',19,INK,False,'r')
    c.rect(20,427,1159,1,GRID)
    c.text(20,461,'N0   0% loss',22,INK,True)
    c.text(220,461,'N2   30% loss',22,INK,True)
    c.text(462,461,'Two loss levels cannot locate a packet-loss threshold.',21,MUTED)
    c.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tables-only', action='store_true',help='No Pillow needed.')
    args = parser.parse_args()
    rows, sha = read_runs()
    B = verify(rows)
    TABLE.mkdir(parents=True,exist_ok=True)
    t = tables(B, sha)
    print('Verified', SIZES, 'Design SHA256', sha)
    if not args.tables_only:
        FIG.mkdir(parents=True,exist_ok=True)
        summary = {k:describe(rs) for k,rs in groups(B, ('method','network')).items()}
        load_plot(t)
        wait_plot(summary)
        time_plot(t,summary)
        loss_plot(summary)
        heatmap(t)
        print('Wrote paired PNG and SVG figures 05 to 09 under', FIG)


if __name__ == '__main__':
    main()

