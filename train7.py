"""Train three validation-loss finalists, then select by closed-loop outcomes."""
from rollout7 import ROOT,Student,Predictor,evaluate,rank,np,json,Path,gzip
import torch,csv,hashlib,argparse
from torch import nn
from dataset6.validate import training_pairs,validate_row
from dataset6.scenarios import make_plan,digest,audit_splits
from bc_agent import encode_choices,NAMES

def write(path,data): path.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf8')
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare():
    base=ROOT/'data-step6'
    hashes=json.loads((base/'dataset_manifest.json').read_text())['hashes']
    pairs={}
    for split in ('train','validation'):
        name=split+'.jsonl.gz'
        if sha(base/name)!=hashes[name]: raise ValueError('Base data changed')
        pairs[split]=list(training_pairs(base,split))
    plan=make_plan()
    lookup={c['case_id']:c for c in plan}
    extra=[]
    for source in ('outage7','partial7'):
        folder=ROOT/source
        for ep in json.loads((folder/'report.json').read_text()):
            c=ep['case']
            split=c['split']
            orig=lookup[c['case_id'].rsplit('-',1)[0]]
            if split not in pairs or split!=orig['split'] or c['family']!=orig['family'] or digest(c['geometry'])!=c['input_hash']:
                raise ValueError('Unexpected development family')
            if ep['status']['outcome']!='success' or ep['status']['safety']: raise ValueError('Bad expert rollout')
            extra.append(c)
            with gzip.open(folder/(c['case_id']+'.gz'),'rt') as file:
                for line in file:
                    row=json.loads(line)
                    validate_row(row)
                    if row['meta']['scenario_id']!=c['case_id'] or row['meta']['split']!=split: raise ValueError('Wrong split')
                    lab=row['charge_label']
                    if lab['usable_for_station_training'] or (lab['assignment_status']=='deferred' and not lab['duplicate']):
                        pairs[split].append((row['features'],lab['teacher_station']))
    audit_splits(plan+extra)
    return pairs,[c for c in plan+extra if c['split']=='validation']

def net():
    return nn.Sequential(nn.Linear(len(NAMES),128),nn.ReLU(),nn.Linear(128,64),nn.ReLU(),nn.Linear(64,1))

def batch(pairs,norm=None):
    items=[encode_choices(f) for f,y in pairs]
    if norm is None:
        valid=np.concatenate([a[m] for a,m in items])
        std=valid.std(0)
        norm=dict(mean=valid.mean(0).tolist(),std=np.where(std<1e-5,1,std).tolist())
    n=max(len(a) for a,m in items)
    x=torch.zeros(len(items),n,len(NAMES))
    mask=torch.zeros(len(items),n,dtype=torch.bool)
    y=[]
    for i,(a,m) in enumerate(items):
        x[i,:len(a)]=((torch.tensor(a)-torch.tensor(norm['mean']))/torch.tensor(norm['std'])).clamp(-5,5)
        mask[i,:len(a)]=torch.tensor(m)
        label=pairs[i][1]
        y.append(len(a)-1 if label is None else label)
        if not m[y[-1]]: raise ValueError('Masked target')
    return (x,mask,torch.tensor(y)),norm

def forward(model,x,m):
    return model(x).squeeze(-1).masked_fill(~m,-torch.inf)

def metrics(logits,data):
    _,mask,y=data
    pred=logits.argmax(1)
    defer=mask.new_tensor([len(f['stations']) for f,l in VAL],dtype=torch.long)
    possible=mask.sum(1)>1
    station=y!=defer
    return dict(val_loss=nn.functional.cross_entropy(logits,y).item(),accuracy=(pred==y).float().mean().item(),
                station_correct=int(((pred==y)&station).sum()),station_count=int(station.sum()),
                defer_tp=int(((pred==defer)&~station&possible).sum()),defer_fn=int(((pred!=defer)&~station&possible).sum()),
                defer_fp=int(((pred==defer)&station).sum()))

def main(out):
    global VAL
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    out.mkdir(parents=True,exist_ok=False)
    pairs,cases=prepare()
    VAL=pairs['validation']
    train,norm=batch(pairs['train'])
    val,_=batch(VAL,norm)
    counts={s:dict(rows=len(p),defer=sum(y is None for f,y in p),forced=sum(not any(m['eligible'] for m in f['mask']) for f,y in p)) for s,p in pairs.items()}
    print(counts,flush=True)
    write(out/'train_config.json',dict(seeds=[7,17,27],hidden=[128,64],activation='ReLU',loss='CrossEntropy',optimizer='AdamW',lr=.0003,
        weight_decay=.01,batch=256,max_epochs=30,patience=5,samples=counts,torch=str(torch.__version__),device='cpu',selection='one minimum validation CE per seed, then rollout7.rank on 15 N0 episodes'))
    write(out/'validation_cases.json',cases)
    write(out/'normalization.json',norm)
    write(out/'feature_schema.json',dict(order=NAMES,unknown='zero + missing indicator',defer='last token before padding, zero station fields',mask='eligible or defer, no padding',clip=[-5,5]))
    history=[]
    results={}
    finalists={}
    for seed in (7,17,27):
        torch.manual_seed(seed)
        model=net()
        opt=torch.optim.AdamW(model.parameters(),lr=.0003)
        best=float('inf')
        for epoch in range(1,31):
            model.train()
            loss_sum=0.
            for ids in torch.randperm(len(train[0])).split(256):
                x,m,y=[a[ids] for a in train]
                opt.zero_grad()
                loss=nn.functional.cross_entropy(forward(model,x,m),y)
                loss.backward()
                opt.step()
                loss_sum+=loss.item()*len(ids)
            model.eval()
            with torch.no_grad():
                stats=metrics(forward(model,*val[:2]),val)
            record=dict(seed=seed,epoch=epoch,train_loss=loss_sum/len(train[0]),**stats)
            history.append(record)
            if stats['val_loss']<best:
                best=stats['val_loss']
                chosen=record
                state={k:v.detach().clone() for k,v in model.state_dict().items()}
            if epoch-chosen['epoch']>=5: break
        model.load_state_dict(state)
        predictor=Predictor(state,norm)
        with torch.no_grad():
            ref=forward(model,*val[:2]).numpy()
        for i,(f,_) in enumerate(VAL):
            got=predictor.logits(f)
            np.testing.assert_allclose(got,ref[i,:len(got)],atol=2e-5)
        finalists[str(seed)]=(chosen,state,predictor)
        torch.save(dict(state_dict=state,norm=norm,features=NAMES,record=chosen),out/f'seed_{seed}.pt')
        print(chosen,flush=True)
    with (out/'training_history.csv').open('w',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=history[0].keys())
        writer.writeheader()
        writer.writerows(history)
    for key in ['rule',*finalists]:
        results[key]=evaluate(cases,None if key=='rule' else finalists[key][2])
        print(key,results[key]['total'],flush=True)
        write(out/'validation_results.json',results)
    winner=min(finalists,key=lambda k:rank(results[k]['total']))
    results['winner']=winner
    write(out/'validation_results.json',results)
    (out/'best_model.pt').write_bytes((out/f'seed_{winner}.pt').read_bytes())
    np.savez(out/'weights.npz',**{k:v.numpy() for k,v in finalists[winner][1].items()})
    print('Winner',winner)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=ROOT/'checkpoints/bc')
    main(parser.parse_args().out)
