"""Robot side. Inference is a CPU NumPy export of the PyTorch weights."""
from dataclasses import replace
import numpy as np
from local_sim.charging_rule import ChargingRule
from bc_features import extract_features

KEYS="dx dy distance capacity estimated_wait energy_slack online occupied information_age received_intents incoming_ahead distance_to_exit".split()
NAMES="battery below_short after_short visible eligible_count known_offline defer".split()+KEYS+["missing_"+k for k in KEYS]

def encode_choices(f):
    valid=[m["eligible"] for m in f["mask"]]
    common=[f['battery'],f['charging_phase']=='below_short',f['charging_phase']=='after_short',
            len(f['visible_offsets']),sum(valid),sum(s['online'] is False for s in f['stations'])]
    rows=[]
    for s in f['stations']:
        rows.append(common+[0]+[s[k] or 0 for k in KEYS]+[s[k] is None for k in KEYS])
    rows.append(common+[1]+[0]*(2*len(KEYS)))
    return np.asarray(rows,np.float32),np.array(valid+[True],bool)

class Predictor:
    def __init__(self,weights,norm):
        self.parameters=[np.asarray(weights[f'{i}.{k}'],dtype=np.float32) for i in (0,2,4) for k in ('weight','bias')]
        self.mean=np.array(norm['mean'],np.float32)
        self.std=np.array(norm['std'],np.float32)
    def logits(self,f):
        x,mask=encode_choices(f)
        x=((x-self.mean)/self.std).clip(-5,5)
        a,b,c,d,e,h=self.parameters
        x=np.maximum(x@a.T+b,0)
        x=np.maximum(x@c.T+d,0)
        return np.where(mask,(x@e.T+h).ravel(),-np.inf)

class Student(ChargingRule):
    def __init__(self,model):
        super().__init__()
        self.model=model
        self.holds=0
    def station_priority(self,view,assessment):
        return -4*float(self.scores[assessment.station_id])
    def choose(self,view,options):
        if options:
            phase='after_short' if self.short_done else 'below_short' if view.self_state.battery<view.static_map.short_target else 'direct_full'
            self.scores=self.model.logits(extract_features(view,phase))
            # Only defer before commitment, never at a dock or at risk of dipping into reserve.
            if (self.target is None and self.holds<2 and not view.reconsider_station
                and min(o.steps for o in options)>0 and max(o.margin for o in options)>view.static_map.wait_drain
                and self.scores[-1]>max(self.scores[:-1])):
                self.holds+=1
                self.delayed=True
                return None,False
        self.holds=0
        return super().choose(view,options)
    def decide(self,view):
        self.delayed=False
        proposal=super().decide(view)
        return replace(proposal,reason="bc_defer") if self.delayed else proposal
