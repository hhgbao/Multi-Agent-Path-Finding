"""Fixed-budget warm start with exact 192:64 replay per optimizer update."""
from train7 import *
from dataset6.scenarios import digest
from dataset6.validate import FEATURE_KEYS,STATION_KEYS
from rollout7 import load

def pool(root,r,base):
    seen={digest(f) for f,y in base}
    allowed={c['case_id'] for c in make_plan() if c['split']=='train'}
    rows=[]
    for k in range(1,r+1):
        with gzip.open(root/f'r{k}/labels.gz','rt') as stream:
            for line in stream:
                row=json.loads(line)
                f=row['features']
                y=row['label']
                if row['case'] not in allowed or row['hash']!=digest(f) or row['status']!='accepted' or set(f)!=FEATURE_KEYS or any(set(s)!=STATION_KEYS for s in f['stations']):
                    raise ValueError('Invalid training input')
                if row['hash'] not in seen:
                    rows.append((f,y))
                    seen.add(row['hash'])
    if len(rows)<64: raise ValueError('Too few verified labels')
    return rows

def train(root,r,control=False):
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(807+r)
    pairs,cases=prepare()
    old=pairs['train']
    new=old if control else pool(root,r,old)
    name='control' if control else 'model'
    parent=ROOT/'checkpoints/bc' if r==1 else root/f'r{r-1}'/name
    out=root/f'r{r}'/name
    out.mkdir(exist_ok=False)
    ck=torch.load(parent/'best_model.pt',map_location='cpu',weights_only=True)
    model=net()
    model.load_state_dict(ck['state_dict'])
    norm=ck['norm']
    (x,m,y),_=batch(old+new,norm)
    (vx,vm,vy),_=batch(pairs['validation'],norm)
    opt=torch.optim.AdamW(model.parameters(),lr=.0003)
    history=[]
    for epoch in range(1,11):
        model.train()
        losses=[]
        for step in range(5):
            ids=torch.cat([torch.randperm(len(old))[:192],len(old)+torch.randperm(len(new))[:64]])
            opt.zero_grad()
            loss=nn.functional.cross_entropy(forward(model,x[ids],m[ids]),y[ids])
            loss.backward()
            opt.step()
            losses.append(loss.item())
        model.eval()
        with torch.no_grad():
            scores=forward(model,vx,vm)
            history.append(dict(epoch=epoch,train_loss=sum(losses)/5,val_loss=nn.functional.cross_entropy(scores,vy).item(),
                                correct=int((scores.argmax(1)==vy).sum()),n=len(vy)))
    config=dict(round=r,control=control,seed=807+r,epochs=10,steps_per_epoch=5,lr=.0003,old_per_step=256 if control else 192,
                aggregated_per_step=0 if control else 64,pool=0 if control else len(new),parent_sha=sha(parent/'best_model.pt'))
    state=model.state_dict()
    torch.save(dict(state_dict=state,norm=norm,features=NAMES,record=history[-1]),out/'best_model.pt')
    np.savez(out/'weights.npz',**{k:v.numpy() for k,v in state.items()})
    write(out/'normalization.json',norm)
    write(out/'train_config.json',config)
    write(out/'validation_cases.json',cases)
    write(out/'feature_schema.json',json.loads((ROOT/'checkpoints/bc/feature_schema.json').read_text()))
    with (out/'training_history.csv').open('w',newline='') as file:
        w=csv.DictWriter(file,fieldnames=history[0].keys())
        w.writeheader()
        w.writerows(history)
    predictor=load(out)
    for i,(f,_) in enumerate(pairs['validation']):
        a=predictor.logits(f)
        np.testing.assert_allclose(a,scores[i,:len(a)].numpy(),atol=2e-5)
    print(config,history[-1],flush=True)

if __name__=='__main__':
    import sys
    train(Path(sys.argv[1]),int(sys.argv[2]),'--control' in sys.argv)
