"""Build a teacher-free runtime in a NEW directory and replay validation."""
import sys,shutil,subprocess,json,hashlib
from pathlib import Path

root=Path(__file__).resolve().parent
dest=Path(sys.argv[1]).resolve()
dest.mkdir(parents=True,exist_ok=False)
for name,expected in json.loads((root/'d-rule.lock.json').read_text())['sha256'].items():
    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected: raise ValueError(name)
for package in ('local_sim','shared_sim'):
    shutil.copytree(root/package,dest/package,ignore=shutil.ignore_patterns('__pycache__'))
for name in ('bc_agent.py','bc_features.py','demo7.py','rollout7.py','centralized.lock.json'):
    shutil.copy2(root/name,dest)
folder=Path('checkpoints/bc')
(dest/folder).mkdir(parents=True)
for name in ('weights.npz','normalization.json','validation_cases.json'):
    shutil.copy2(root/folder/name,dest/folder)
data=json.loads((root/folder/'validation_results.json').read_text())
expected=data[data['winner']]['cases']
script="""import sys,json
from rollout7 import ROOT,load,episode
p=ROOT/'checkpoints/bc'
model=load(p)
rows=[episode(c,model) for c in json.loads((p/'validation_cases.json').read_text())]
assert not any(s in sys.modules for s in ['torch','dataset6.teacher','sim.model','benchmarks.moc4'])
print(json.dumps(rows))"""
rows=json.loads(subprocess.check_output([sys.executable,'-E','-s','-c',script],cwd=dest))
def check(actual,ref):
    if {k:v for k,v in actual.items() if k!='cpu_s'}!={k:v for k,v in ref.items() if k!='cpu_s'}:
        raise RuntimeError('Rollout mismatch '+ref['case'])
for a,b in zip(rows,expected,strict=True): check(a,b)
for i in (0,9):
    check(json.loads(subprocess.check_output([sys.executable,'-E','-s','demo7.py','--index',str(i)],cwd=dest)),expected[i])
result=dict(g2_execution=True,teacher_files=False,locked_rule_unchanged=True,matching_rollouts=len(rows),separate_robot_process_indices=[0,9],
            successes=sum(r['outcome']=='success' for r in rows),violations=sum(len(r['violations']) for r in rows))
(dest/'g2.json').write_text(json.dumps(result,indent=2))
print(result)
