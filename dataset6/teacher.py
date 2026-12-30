"""Observe confirmed 9A assignments and build causal learner data."""
from dataclasses import asdict
import sys
from unittest.mock import patch

from local_sim.charging_rule import ChargingRule
from local_sim.contracts import Intent, MessageKind
from local_sim.navigation import travel_distances
from local_sim.radio import Mailbox, Radio
from local_sim.sensing import LocalConfig, Sensors
from shared_sim.world import World
from .scenarios import digest


def extract_features(view, phase):
    """Fixed allowlist. No ID, outcome, expert metadata or global queues."""
    rule = ChargingRule()
    options = {o.station_id:o for o in rule.assess(view)}
    x,y = view.self_state.position
    stations, masks = [], []
    for read in view.station_readings:
        sid = read.station_id
        goal = view.static_map.stations[sid]
        distance = travel_distances(view.static_map, goal, rule.forbidden(view,goal)).get((x,y))
        energy_ok = distance is not None and view.self_state.battery > view.static_map.move_drain*distance
        option = options.get(sid)
        masks.append(dict(reachable=distance is not None,energy_ok=energy_ok,eligible=option is not None))
        stations.append(dict(dx=goal[0]-x,dy=goal[1]-y,distance=distance,capacity=1,
                             estimated_wait=None if option is None else option.wait_ticks,
                             energy_slack=None if option is None else option.margin,
                             online=read.online,occupied=read.occupied,information_age=read.age_at(view.tick),
                             received_intents=sum(d.message.intent.station_id==sid for d in view.inbox),
                             incoming_ahead=None if option is None else option.incoming_ahead,
                             distance_to_exit=travel_distances(view.static_map,view.static_map.exit_position,
                                                               frozenset()).get(goal)))
    visible = sorted((r.position[0]-x,r.position[1]-y) for r in view.visible_robots)
    return dict(battery=view.self_state.battery,charging_phase=phase,stations=stations,
                mask=masks,visible_offsets=visible)


class Observer:
    """The shadow is accessible to Sensors only. Policies receive LocalView."""
    def __init__(self, model, case, lock):
        self.model=model
        self.shadow=World(case,lock)
        self.config=LocalConfig()
        self.sensors=Sensors(self.shadow,lock,self.config)
        self.radio=Radio(self.config)
        self.mail={vid:Mailbox(vid) for vid in model.vehicles}
        self.advertised=set()
        self.features={}
        self.context={}
        self.rows=[]
        self.positions={}
        self.case=case
        orchestrator=model.orchestrator
        step=orchestrator.step
        allocate=orchestrator._make_slot_assignments

        def wrapped_step():
            self.snapshot()
            return step()

        def wrapped_allocate(batch):
            batch=list(batch)
            before=len(model.assignment_history)
            start_calls=model.assignment_stats["calls"]
            result=allocate(batch)
            if model.assignment_stats["calls"]>start_calls:
                committed={r["vehicle_id"]:r for r in model.assignment_history[before:]}
                rejected=model.assignment_stats["last_unassigned"]
                for vid in batch:
                    if vid in committed or vid in rejected:
                        self.rows.append(self.record(vid, committed.get(vid),rejected.get(vid)))
            return result

        orchestrator.step=wrapped_step
        orchestrator._make_slot_assignments=wrapped_allocate

    def snapshot(self):
        model,shadow=self.model,self.shadow
        tick=model.schedule.steps+1  # after motion, before any dispatch at this tick
        shadow.tick=tick
        self.positions[tick]={}
        for vid,v in model.vehicles.items():
            r=shadow.robots[vid]
            r.position,r.battery=tuple(v.position),v.battery_level
            r.phase=v.status.value if v.status.value in {"charging","completed","dead"} else "active"
            r.fully_charged=v.charging_complete
            self.positions[tick][vid]=r.position
        shadow.online=[s.is_online for s in model.grid.charging_stations]
        shadow.ports=[set(s.occupied_slots) for s in model.grid.charging_stations]
        prior_charge={s["vehicle_id"] for s in model.charging_sessions if s["will_resume"]}
        self.radio.deliver(tick,self.mail)
        pending=[]
        for vid,r in shadow.robots.items():
            if r.phase in {"completed","dead"}:
                continue
            view=self.sensors.observe(shadow,vid,self.mail[vid].active(tick,self.config.max_neighbors))
            phase=("after_short" if vid in prior_charge else "below_short" if r.battery<shadow.short_target
                   else "direct_full")
            self.features[vid]=extract_features(view,phase)
            self.context[vid]=dict(position=r.position,local_view_tick=tick,station_ids=list(range(len(shadow.stations))),
                                   received_messages=[asdict(d) for d in view.inbox],
                                   station_readings=[asdict(s) for s in view.station_readings])
            # 9A does not emit peer intents. Use a separate causal local proxy;
            # its proposals never read the teacher's station or future path.
            if r.phase=="active" and not r.fully_charged and (vid in prior_charge or r.battery<view.static_map.request_threshold):
                eligible=ChargingRule().assess(view)
                if eligible:
                    top=min(eligible,key=lambda a:(a.score,a.steps,a.station_id))
                    pending.append((vid,Intent(MessageKind.INTENT,top.station_id,tick+top.steps)))
                    self.advertised.add(vid)
                    continue
            if vid in self.advertised:
                pending.append((vid,Intent(MessageKind.CANCEL)))
                self.advertised.remove(vid)
        for vid,intent in pending:
            self.radio.send(shadow,vid,intent)

    def record(self, vid, admission, reason):
        tick=self.shadow.tick
        f=self.features[vid]
        sid=None if admission is None else admission["station_id"]
        return dict(meta=dict(scenario_id=self.case["case_id"],robot_id=vid,tick=tick,split=self.case["split"],
                              family=self.case["family"],**self.context[vid]),features=f,
                    observation_hash=digest(f),charge_label=dict(
                      teacher_station=sid,teacher_slot=None if admission is None else admission["slot"],
                      dispatch_queue_position=None if admission is None else admission["dispatch_queue_position"],
                      teacher_action="defer" if admission is None else "select_station",
                      assignment_status="deferred" if admission is None else "committed",
                      admission_reason=reason),
                    admission=admission)

    def finalize(self, result):
        rows=[]
        seen=set()
        calls={c["tick"]:c for c in result["plan_calls"]}
        for row in self.rows:
            meta, label = row["meta"],row["charge_label"]
            tick, vid, sid=meta["tick"],meta["robot_id"],label["teacher_station"]
            end=result["exits"].get(vid,{})
            admission=row.pop("admission")
            mask=None if sid is None else row["features"]["mask"][sid]
            valid=sid is not None and mask["eligible"] and not result["safety"]
            if admission is not None:
                label["assignment_status"]="revoked" if admission.get("revoked_tick") is not None else "committed"
            prev_step=self.positions.get(tick,{}).get(vid)
            next_step=self.positions.get(tick+1,{}).get(vid)
            next_move = None if not prev_step or not next_step else [next_step[0]-prev_step[0],next_step[1]-prev_step[1]]
            plan=calls.get(tick)
            label.update(solver_status=("not_called_at_dispatch_tick" if not plan else
                                        "timeout" if plan["timeout"] else "solved" if plan["success"] else "failed"),
                         next_executed_delta=next_move,eligible_locally=None if not mask else mask["eligible"],
                         energy_filtered=None if not mask else mask["reachable"] and not mask["energy_ok"],
                         revoked_tick=admission.get("revoked_tick") if admission else None,
                         charge_start=admission.get("actual_service_start_tick") if admission else None,
                         exit_tick=end.get("tick"),final_battery=self.model.vehicles[vid].battery_level,
                         outcome=result["outcome"])
            repeat=(vid,row["observation_hash"],sid,label["assignment_status"])
            label["duplicate"]=repeat in seen
            seen.add(repeat)
            label["usable_for_station_training"]=bool(valid and not label["duplicate"]
                                                      and label["assignment_status"]=="committed")
            rows.append(row)
        return rows


def run_episode(source, case, lock):
    if str(source) not in sys.path:
        sys.path.insert(0,str(source))
    from benchmarks import moc4
    from sim import model
    observers=[]
    Base=model.ChargingSimulationModel

    class RecordedModel(Base):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            observers.append(Observer(self,case,lock))

    with patch.object(model,"ChargingSimulationModel",RecordedModel):
        result=moc4.run_case(case,lock["options"],retry_limit=lock["retry_limit"])
    if result["outcome"]=="error":
        raise RuntimeError(f"{case['case_id']}: {result['reason']}")
    diag={k:result[k] for k in ("outcome","ticks","dead","safety","qualified_completion","solver_calls","solver_timeouts","solver_failures","elapsed_s")}
    diag.update(case_id=case["case_id"],robots=case["robots"],energy=case["energy"],split=case["split"])
    sessions=observers[0].model.charging_sessions
    diag.update(short_sessions=sum(s["will_resume"] for s in sessions),
                full_sessions=sum(not s["will_resume"] for s in sessions))
    return observers[0].finalize(result),diag
