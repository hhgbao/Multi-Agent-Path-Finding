"""Write an offline synchronized viewer with only measured states and messages."""
from pathlib import Path
import json,gzip,csv
ROOT=Path(__file__).resolve().parents[1]
p=ROOT/'evidence-step11'
def make():
    inputs={}
    with (p/'traces/ticks.csv').open(encoding='utf-8-sig') as h:
        log={(int(r['job_id']),int(r['state_tick'])):r for r in csv.DictReader(h)}
    for job in [27,30,33]:
        src=ROOT/'evidence-step10/replays' if job in (27,30) else p/'traces/raw'
        with gzip.open(src/f'replay-{job:04}.json.gz','rt') as f:d=json.load(f)
        g=d['scenario'];frames=[];updates=active=0
        for frame in d['frames']:
            state=frame['state'];tick=state['tick'];r=log[job,tick];a=frame['applied']
            updates+=int(bool(a));active+=int(bool(a and (a['moves'] or a['services'])))
            frames.append([[[*s[0],s[1],s[2]] for s in state['robots'].values()],int(r['robots_received'])+int(r['station_received']),
                           updates,active,len(state['exits']),r['applied_id'],int(r['moves']),int(r['services'])])
            assert list(state['robots'])==[f'vehicle_{i}' for i in range(16)]
        inputs[d['condition']]=[job,d['solver_calls'],frames]
    blob=json.dumps(dict(board=g['board'].splitlines(),stations=g['stations'],exit=g['exit'],nets=inputs),separators=(',',':'))
    template=Path(__file__).with_suffix('.html').read_text(encoding='utf8')
    (p/'demo.html').write_text(template.replace('/*DATA*/',blob),encoding='utf8')
if __name__=='__main__':make()
