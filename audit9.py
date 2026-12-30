"""Audit recorded delivery provenance and the legacy N0 solver parity fixture."""
import argparse
import gzip
import json
from pathlib import Path

from benchmark9 import local_episode,trace,write
from dataset6.scenarios import digest
from integration.prepare import prepare
from run_c9a_net import REFERENCE,run

def read(path):
    with gzip.open(path,'rt',encoding='utf-8') as file: return json.load(file)

def check_network(record):
    frames=record['frames']
    events=record['events']
    deliveries={(e['channel'],e['source'],e['sent_tick'],e['event_tick'])
                for e in events if e['result']=='delivered'}
    by_tick={f['tick']:f['state'] for f in frames}
    previous=None
    changes=0
    blackout=0
    actuation=0
    for f in frames:
        t=f['tick']-1
        obs=f['server_observation']
        if 30<=t<50:
            assert obs==previous and f['applied'] is None
            blackout+=1
        if obs is not None and obs!=previous:
            changes+=1
            at=obs['observation_tick']
            assert at<=t
            for source in [*obs['by_robot'],'stations']:
                assert any(('uplink',source,at,when) in deliveries for when in range(at,t+1))
            if at in by_tick:
                for vid,robot in obs['by_robot'].items():
                    assert [robot['position'],robot['battery']]==by_tick[at]['robots'][vid][:2]
        if f['applied'] is not None:
            actuation+=1
            assert any(c=='downlink' and d==t for c,_,_,d in deliveries)
        previous=obs
    assert changes>0 and actuation>0 and blackout==20
    first_after=next((f['tick']-1 for f in frames if f['tick']-1>=50 and f['applied']),None)
    return dict(telemetry_updates=changes,commands_applied=actuation,blackout_ticks=blackout,
                first_applied_at_or_after_50=first_after)

def main(out,network_trace):
    out.mkdir(parents=True,exist_ok=False)
    original,integrated=prepare(out/'source')
    case=json.loads((REFERENCE/'fixture.json').read_text())['case']
    frozen=read(REFERENCE/'original.json.gz')['frames']
    p=out/'n0'
    p.mkdir()
    n0=run(case,original,p,'N0',7,replay=True,physical_release=True)
    assert [f['state'] for f in n0['frames']]==[f['physical'] for f in frozen]
    aligned=read(network_trace)
    report=check_network(aligned)
    g=dict(board='........\n........\n........',exit=[7,1],stations=[[4,1]],starts=[[1,1]],
           batteries=[15],release_ticks=[6])
    solo=dict(case_id='p9-release-check',family='fixture',seed=9,network_seed=9,robots=1,stations=1,
              energy='nominal',geometry=g,input_hash=digest(g))
    solo_path=out/'release-local.gz'
    local_episode(solo,'D-rule','N0',None,solo_path)
    p=out/'release-central'
    p.mkdir()
    benchmark=run(solo,integrated,p,'N0',9,physical_release=True)
    states=[f['state'] for f in read(solo_path)['frames']]
    expected=[14.9,14.8,14.7,14.6,14.5]
    for series in (states,[f['state'] for f in benchmark['frames']]):
        assert [s['robots']['vehicle_0'][1] for s in series[:5]]==expected
        assert all(s['robots']['vehicle_0'][0]==[1,1] for s in series[:5])
    for f in read(solo_path)['frames'][:5]:
        assert f['proposals']['vehicle_0']['reason']=='before_release' and not f['sent']
    assert read(solo_path)['frames'][5]['proposals']['vehicle_0']['reason']!='before_release'
    write(out/'audit.json',dict(frozen_solver_parity_ticks=len(frozen),blackout=report,release_tick=6,
                                battery_ticks_1_to_5=expected))
    print(len(frozen),report,expected)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--trace',type=Path,required=True)
    args=p.parse_args()
    main(args.out.resolve(),args.trace)
