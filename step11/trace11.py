"""Rebuild Step 11 trace tables using the locked C9A-net jobs and Python stdlib.

Run from the project root. --rerun --out "new traces" executes the five jobs
with run10.py and requires the Step 10 Windows environment. No test tuning.
"""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'evidence-step10'
DEFAULT = ROOT / 'evidence-step11' / 'traces'
JOBS = (27, 30, 33, 54, 57)
VOLATILE = {'wall_s', 'cpu_s', 'server_response_p95_ms', 'decision_policy_p95_ms'}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def passes(seed, t, src, channel, dst, seq):
    # Independent copy of the N2 rule in local_sim/network.py, Network.send.
    key = f"{seed}|{t}|{channel}|{src}|{dst}|{seq}".encode()
    return int.from_bytes(hashlib.sha256(key).digest()[:8], 'big')/2**64 >= .30


def n2_check(r, obs=None):
    """N2 only. Robot reports continue for every ID, including completed IDs."""
    seed, n, ticks = int(r['network_seed']), int(r['robots']), int(r['ticks'])
    received = robot_ticks = station_ticks = 0
    full = []
    sources = [f'vehicle_{i}' for i in range(n)] + ['stations']
    for t in range(ticks):
        arrived = {s for s in sources if passes(seed, t, s, 'uplink', 'server', t+1)}
        if obs is not None:
            check(arrived == obs[t], f"Uplink hash mismatch at t={t} in {r['job_id']}")
        received += len(arrived)
        station_ticks += int('stations' in arrived)
        robot_ticks += int(len(arrived - {'stations'}) == n)
        if len(arrived) == n+1:
            full.append(t)
    # All observed N2 cases had zero or one complete batch. Fail closed if
    # this changes instead of assuming downlink reliability or no retransmits.
    check(len(full) <= 1, "Outside audited N2 pattern")
    if full:
        check(passes(seed, full[0], 'server', 'downlink', 'actuator_bus', 1),
              'Retransmission required, outside audited N2 pattern')
    total = (n+1)*ticks
    check(total+len(full) == int(r['packets']) and received+len(full) == int(r['packets_delivered']),
          f"N2 packet audit failed for job {r['job_id']}")
    return dict(job_id=r['job_id'], fixture=r['case'], input_hash=r['input_hash'],
                network_seed=seed, robots=n, ticks=ticks, uplink_sent=total,
                uplink_received=received, station_received=station_ticks,
                all_robot_ticks=robot_ticks, complete_batches=len(full),
                complete_at=' '.join(map(str, full)), downlink_delivered=len(full),
                solver_calls=r['solver_calls'], solver_timeouts=r['solver_timeouts'],
                qualified_exits=r['qualified_exits'], outcome=r['outcome'],
                reconstruction='seed + packet totals' + (' + replay' if obs is not None else ''))


def validate(job, record, fixture, data, replay_row, lock):
    key = str(job)
    check(fixture['geometry'] == data['scenario'], f'Geometry mismatch {key}')
    actual = hashlib.sha256(json.dumps(data['scenario'], sort_keys=True, separators=(',', ':'),
                                       ensure_ascii=False).encode()).hexdigest()
    check(actual == fixture['input_hash'] == record['input_hash'], f'Input hash mismatch {key}')
    for field, value in replay_row.items():
        if field not in VOLATILE:
            check(('' if value is None else str(value)) == record[field], f'Run mismatch {key}: {field}')
    check(record['network'] == data['condition'] and int(record['network_seed']) == data['seed']
          and record['method'] == 'C9A-net' and record['branch'] == 'B', f'Job mismatch {key}')
    check(record['outcome'] == data['outcome'] == data['frames'][-1]['outcome'], f'Outcome {key}')
    for field in ('solver_calls','solver_timeouts','robots','ticks'):
        check(int(record[field]) == data[field], f"{field} {key}")
    check(len(data['frames']) == data['ticks'], f'Frame count {key}')
    exits = data['frames'][-1]['state']['exits']
    check(sum(b >= lock['exit_soc'] for _, b in exits.values()) == data['qualified']
          == int(record['qualified_exits']), f'EXIT mismatch {key}')
    check(len(data['violations']) == int(record['violations']) == 0, f'Safety mismatch {key}')


def extract(job, r, data, lock):
    events = defaultdict(list)
    for e in data['events']:
        events[e['event_tick']].append(e)
    n = data['robots']
    profile = data['condition']
    delay = 3 if profile == 'N4' else 0
    ids = {f'vehicle_{i}' for i in range(n)}
    tag = dict(job_id=job, fixture=r['case'], network=profile)
    ticks, batches, vehicle = [], [], []
    delivered = defaultdict(set)
    last_obs = None
    robot = 'vehicle_4'
    pos = data['scenario']['starts'][4]
    battery = data['scenario']['batteries'][4]
    policy = lock['options']['charging_policy']
    count = Counter()
    first_dead = {}
    pending = None
    min_tick = 0
    for t, f in enumerate(data['frames']):
        state = f['state']
        check(state['tick'] == f['tick'] == t+1, f'Tick mismatch {job} {t}')
        arrivals = set()
        down_sent, down_received = [], []
        for e in events[t]:
            name = e['channel']
            result = e['result']
            count[(name, result)] += 1
            if result == 'delivered':
                check(t-e['sent_tick'] == delay, f'Wrong delay at {t}')
                if name == 'uplink':
                    arrivals.add(e['source'])
                    delivered[e['sent_tick']].add(e['source'])
                else:
                    down_received.append(e)
            if name == 'downlink' and result == 'sent':
                down_sent.append(e)
        complete = arrivals == ids | {'stations'}
        chosen = f['server_observation']
        observed = chosen['observation_tick'] if chosen else None
        accepted = observed != last_obs
        check(accepted == (complete and pending is None and t-delay >= min_tick),
              f'Unexpected observation acceptance at {job} {t}')
        check(len(down_sent) == int(accepted), f'Unexpected retransmission in {job} at {t}')
        if accepted:
            check(observed == t-delay, f'Wrong observation at {job} {t}')
            for vid, report in chosen['by_robot'].items():
                ix = int(vid[8:])
                p, b = (data['frames'][observed-1]['state']['robots'][vid][:2] if observed else
                        (data['scenario']['starts'][ix], data['scenario']['batteries'][ix]))
                check(report['position'] == p and report['battery'] == b, f'Stale telemetry {job} {vid}')
            last_obs = observed
            pending = dict(**tag, seq=down_sent[0]['sequence'], observed=observed, complete=t,
                           sent=t, applied=None, state_tick=None, logical_tick=None, moves=None,
                           services=None, move_targets=None, service_actions=None)
            batches.append(pending)
        cmd = f['applied']
        check(len(down_received) == int(cmd is not None), f'Downlink mismatch {job} {t}')
        if cmd is not None:
            check(pending and down_received[0]['sequence'] == pending['seq'] == cmd['logical_tick']
                  and t == pending['sent']+delay, f'Command sequence mismatch {job} {t}')
            pending.update(applied=t, state_tick=t+1, logical_tick=cmd['logical_tick'],
                           moves=len(cmd['moves']), services=len(cmd['services']),
                           move_targets=json.dumps(cmd['moves'], separators=(',',':')),
                           service_actions=json.dumps(cmd['services'], separators=(',',':')))
            min_tick = t+1
            pending = None
        dead = [vid for vid, v in state['robots'].items() if v[2]=='dead']
        if dead and not first_dead:
            check(t > 0, 'Unexpected first-frame death')
            first_dead = dict(dead_id=' '.join(dead), dead_tick=t+1,
                              battery_before=data['frames'][t-1]['state']['robots'][dead[0]][1],
                              battery_after=state['robots'][dead[0]][1])
        ticks.append(dict(**tag, t=t, state_tick=t+1, source_tick=t-delay if t>=delay else None,
                          robots_received=len(arrivals & ids), station_received=int('stations' in arrivals),
                          all_robots=int(ids <= arrivals), complete=int(complete),
                          accepted_observation=observed if accepted else None,
                          downlink_sent=down_sent[0]['sequence'] if down_sent else None,
                          applied_id=cmd['logical_tick'] if cmd else None,
                          moves=len(cmd['moves']) if cmd else 0, services=len(cmd['services']) if cmd else 0,
                          total_exits=len(state['exits']), dead=' '.join(dead), outcome=f['outcome']))
        p, b, phase = state['robots'][robot][:3]
        if job in (27,30,33):
            vehicle.append(dict(**tag, robot=robot, state_tick=t+1, before_battery=battery,
                                battery=b, x=p[0], y=p[1], moved=int(pos!=p), phase=phase,
                                applied_id=cmd['logical_tick'] if cmd else None))
        if job == 33:
            drain = policy['move_drain' if pos!=p else 'wait_drain']
            check(phase in ('active','dead') and max(0, round(battery-drain,10)) == b,
                  f'Unexpected battery transition {job} {t}')
        pos, battery = p, b
    for c in ('uplink','downlink'):
        for name in ('sent','delivered','random_drop'):
            check(data['network']['per_channel'].get(c,{}).get(name,0) == count[c,name],
                  f'Packet count mismatch {job} {c}')
    applied = [b for b in batches if b['applied'] is not None]
    nonempty = [b for b in applied if b['moves'] or b['services']]
    summary = dict(**tag, input_hash=r['input_hash'], network_seed=r['network_seed'], robots=n,
                   ports=r['stations'], ticks=len(ticks), uplink_sent=count['uplink','sent'],
                   robot_reports=sum(t['robots_received'] for t in ticks),
                   station_reports=sum(t['station_received'] for t in ticks),
                   uplink_received=count['uplink','delivered'], uplink_drops=count['uplink','random_drop'],
                   all_robots=sum(t['all_robots'] for t in ticks), complete=sum(t['complete'] for t in ticks),
                   server_updates=len(batches), downlink_sent=count['downlink','sent'],
                   batches_applied=len(applied), with_move_or_service=len(nonempty),
                   move_intents=sum(b['moves'] for b in applied), service_intents=sum(b['services'] for b in applied),
                   solver_calls=data['solver_calls'], solver_timeouts=data['solver_timeouts'],
                   qualified_exits=data['qualified'], outcome=data['outcome'], violations=len(data['violations']))
    for field in ('dead_id','dead_tick','battery_before','battery_after'):
        summary[field] = first_dead.get(field)
    for group, label in [(applied,'first'), (nonempty,'first_action')]:
        for field in ('observed','complete','sent','applied','state_tick'):
            summary[label+'_'+field] = group[0][field] if group else None
    return summary, ticks, batches, vehicle, delivered


def generate(out, rerun):
    design_path = BASE/'design.json'
    check(sha(design_path) == design_path.with_suffix('.sha256').read_text().strip(), 'Changed design')
    design = read(design_path)
    fixtures = {f['case_id']: f for f in design['fixtures']}
    lock = read(ROOT/'centralized.lock.json')
    with (BASE/'report/runs.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = {int(row['job_id']): row for row in csv.DictReader(f)}
    check(len(rows)==462, 'Expected complete Step 10 table')
    out = out.resolve()
    if rerun:
        check(out != DEFAULT.resolve() and not out.exists(), 'Use a new --out for a rerun')
    out.mkdir(parents=True, exist_ok=True)
    summaries, ticks, commands, batteries, sources = [], [], [], [], []
    observations = {}
    for job in JOBS:
        if rerun:
            folder = out/'raw'
            subprocess.run([sys.executable,'-X','utf8',str(ROOT/'run10.py'),'--out',str(folder),
                            '--replay',str(job)],check=True,cwd=ROOT)
        else:
            folder = (BASE/'replays' if job in (27,30) else DEFAULT/'raw')
        path = folder/f'replay-{job:04d}.json.gz'
        with gzip.open(path,'rt',encoding='utf-8') as f:
            data = json.load(f)
        record = rows[job]
        fixture = fixtures[record['case']]
        rowfile = folder/'rows'/f'{job:04d}.json'
        validate(job, record, fixture, data, read(rowfile), lock)
        summary, tick, batch, vehicle, obs = extract(job, record, data, lock)
        summaries.append(summary)
        ticks.extend(tick)
        commands.extend(batch)
        batteries.extend(vehicle)
        observations[job] = obs
        sources.append(dict(job_id=job, replay=str(path.relative_to(out if rerun else ROOT).as_posix()),
                            sha256=sha(path), rerun_row_sha256=sha(rowfile),
                            original_runs_csv_sha256=sha(BASE/'report/runs.csv'),
                            design_sha256=sha(design_path), match_except_timing=True))
    audit = [n2_check(r, observations.get(job)) for job,r in rows.items()
             if r['branch']=='B' and r['method']=='C9A-net' and r['network']=='N2']
    check(len(audit)==36, 'Incomplete N2 subset')
    check(all(not a['complete_batches'] or a['reconstruction'].endswith('+ replay') for a in audit),
          'Every nonzero batch count needs a replay')
    for name, values in [('summary', summaries), ('ticks', ticks), ('batches', commands),
                         ('vehicle_4', batteries), ('n2_link_audit', audit), ('sources', sources)]:
        save(out/(name+'.csv'), values)
    print(f"{len(summaries)} replay matches excluding timing, {len(ticks)} ticks, "
          f"{len(audit)} N2 schedules checked, {sum(a['complete_batches'] for a in audit)} full N2 snapshots.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=DEFAULT)
    parser.add_argument('--rerun', action='store_true')
    args = parser.parse_args()
    generate(args.out, args.rerun)

