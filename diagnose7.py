from rollout7 import *
from dataset6.validate import training_pairs

class WithoutDefer:
    def __init__(self,model): self.model=model
    def logits(self,f):
        result=self.model.logits(f)
        result[-1]=-np.inf
        return result

if __name__=='__main__':
    folder=ROOT/'checkpoints/bc'
    target=ROOT/'evidence-step7'
    target.mkdir(exist_ok=True)
    cases=json.loads((folder/'validation_cases.json').read_text())
    student=load(folder)
    data=json.loads((folder/'validation_results.json').read_text())
    indices=[i for i in range(len(cases)) if all(data[k]['cases'][i]['outcome']=='success' for k in ('rule',data['winner']))]
    paired={k:sum(data[k]['cases'][i]['ticks'] for i in indices)/len(indices) for k in ('rule',data['winner'])}
    original=list(training_pairs(ROOT/'data-step6','validation'))
    output=dict(paired_cases=indices,paired_mean=paired,base_correct=sum(int(student.logits(f).argmax()==y) for f,y in original),base_count=len(original))
    for name,idx,model in [('loss',4,student),('win',1,student),('rule_loss',1,None),('rule_win',4,None)]:
        path=target/(name+'.json.gz')
        result=episode(cases[idx],model,path)
        frames=json.load(gzip.open(path))['frames']
        print(name,result,frames[0]['state'].keys(),flush=True)
        print({v:d['target_station'] for v,d in frames[0]['proposals'].items()},flush=True)
    output['no_defer']=evaluate(cases,WithoutDefer(student))
    (target/'diagnosis.json').write_text(json.dumps(output,indent=2))
    print(output['no_defer']['total'])
