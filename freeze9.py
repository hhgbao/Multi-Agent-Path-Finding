"""Write or verify the development-only experiment lock."""
import argparse
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path

from benchmark9_cases import cases9
from shared_sim.configuration import ROOT, LOCK
from local_sim.network import CONDITIONS
from local_sim.sensing import LocalConfig
from dataclasses import asdict

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build(evidence):
    pilot=json.loads((evidence/'pilot/runs.json').read_text())
    validation=json.loads((evidence/'validation/validation.json').read_text())
    audit=json.loads((evidence/'audit/audit.json').read_text())
    fixtures=list(cases9())
    chosen=validation['d_learn']
    if chosen not in ('D-BC','D-DAgger'): raise ValueError('Unknown D-learn')
    expected={(c['case_id'],m,n) for c in fixtures for n in ('N0','N5') for m in ('C9A-net','D-rule',chosen)}
    actual={(r['case'],r['method'],r['network']) for r in pilot if r['method']!='C9A-ideal'}
    if expected!=actual or sum(r['method']!='C9A-ideal' for r in pilot)!=len(expected):
        raise ValueError('Pilot incomplete')
    by_case={c['case_id']:c for c in fixtures}
    if any(r['input_hash']!=by_case[r['case']]['input_hash'] for r in pilot):
        raise ValueError('Pilot fixture hash changed')
    if audit['frozen_solver_parity_ticks']!=65 or audit['blackout']['blackout_ticks']!=20:
        raise ValueError('Audit incomplete')
    rule=json.loads((ROOT/'d-rule.lock.json').read_text())
    for name,digest in rule['sha256'].items():
        if sha(ROOT/name)!=digest: raise ValueError(f'Inherited D-rule changed: {name}')
    paths=[p.relative_to(ROOT).as_posix() for p in ROOT.glob('*.py')]
    for package in ['shared_sim','local_sim','integration','dataset6']:
        paths.extend(p.relative_to(ROOT).as_posix() for p in (ROOT/package).rglob('*.py'))
    paths.extend(['centralized.lock.json','d-rule.lock.json',LOCK['archive'],'step9_protocol.md',
                  'data-step6/split_manifest.json','data-step6/dataset_manifest.json','requirements-step1.txt','requirements-step9.txt','reproduce9.ps1'])
    for name in ('dagger','bc'):
        paths.extend(f'checkpoints/{name}/{item}' for item in
                     ['best_model.pt','weights.npz','normalization.json','feature_schema.json','validation_cases.json'])
    paths.extend((evidence.relative_to(ROOT)/r).as_posix() for r in
                 ['pilot/runs.json','pilot/paired.json','validation/validation.json','audit/audit.json'])
    return dict(version='step9-development-protocol-v1',d_learn=chosen,hybrid='excluded after validation',
                test_used=False,expected_primary_runs=96,
                network={'profiles':{k:CONDITIONS[k] for k in ('N0','N5')},'outage_inclusive':[30,49],
                         'central_ttl':8,'decentralized':asdict(LocalConfig())},
                cases=[{k:c[k] for k in ('case_id','family','seed','network_seed','robots','stations','energy','input_hash','extra')} for c in fixtures],
                environment=dict(python=platform.python_version(),platform=platform.platform(),
                                 dependencies={n:importlib.metadata.version(n) for n in ('numpy','mesa','scipy')}),
                sha256={p:sha(ROOT/p) for p in sorted(set(paths))})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lock',type=Path,default=ROOT/'step9.lock.json')
    p.add_argument('--write',action='store_true')
    args=p.parse_args()
    if args.write:
        content=build(ROOT/'evidence-step9')
        with args.lock.open('x',encoding='utf-8') as f: json.dump(content,f,indent=2)
    else:
        content=json.loads(args.lock.read_text(encoding='utf-8'))
        for path,digest in content['sha256'].items():
            if sha(ROOT/path)!=digest: raise ValueError(f'Locked file changed: {path}')
    print(f"Verified {len(content['sha256'])} files. D-learn = {content['d_learn']}. Test remains closed.")

