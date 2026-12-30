"""Adversarial proposals and directed tests of the local recovery mechanism."""
from collections import Counter

from shared_sim.configuration import LOCK
from shared_sim.world import World
from .runtime import LocalSimulation
from .scenarios import fixture
from .sensing import LocalConfig


def layout(cells, exit_cell=(8,1), port=(7,3)):
    return fixture(["........."]*5, exit_cell,[port],cells,[15]*len(cells))


HEAD_ON = fixture(["###########","###..######","...........","###########"],
                  (0,2),[(9,2)],[(6,2),(5,2)],[85,12])
URGENT = fixture(["###########","###..##..##","...........","###########"],
                 (0,2),[(9,2)],[(5,2),(6,2)],[6,85])
STARVATION = fixture(["........."]*5,(8,2),[(5,2)],[(5,2),(8,2)],[19,100])


def run_directed():
    runs = {}

    def record(name, case, names, cap, *, radio=False, warm_exit=(), recover=True, expect=None):
        world = World(case,LOCK)
        for vid in warm_exit:
            world.robots[vid].fully_charged = True
        policies = {f"vehicle_{i}":name for i,name in enumerate(names)}
        with LocalSimulation(world, LOCK, policies, LocalConfig(messages_enabled=radio), recovery=recover) as sim:
            frames = []
            while world.outcome is None and world.tick < cap:
                frames.append(sim.step())
        interventions = Counter(v["reason"] for f in frames for v in f["shield"].values() if v["intervened"])
        recovery = Counter(e["event"] for f in frames for e in f["recovery"].values()
                           if e["event"] not in {"monitor","service"})
        passed = not world.violations and expect(world,frames,interventions,recovery)
        runs[name] = dict(passed=bool(passed),ticks=world.tick,outcome=world.outcome or "probe_horizon",
                          violations=world.violations, interventions=dict(interventions), recovery=dict(recovery),
                          exits=world.exits, frames=frames, scenario=case["geometry"])

    def one_winner(reason):
        return lambda w,f,errors,events: errors[reason] == 1 and len(f[0]["applied"]["moves"]) == 1

    record("vertex",layout([(1,1),(3,1)]),["test_east","test_west"],1,expect=one_winner("vertex_conflict"))
    record("edge_swap",layout([(1,1),(2,1)]),["test_east","test_west"],1,
           expect=lambda w,f,e,r: not f[0]["applied"]["moves"] and e["vertex_conflict"] == 2
           and all(v["mode"]=="occupied_prevents_edge_swap" for v in f[0]["shield"].values()))
    record("station_conflict",layout([(1,1),(3,1)],port=(2,1)),["test_east","test_west"],1,
           expect=one_winner("station_conflict"))
    record("dock_wrong_cell",layout([(1,1)]),["test_dock"],1,
           expect=lambda w,f,e,r: not f[0]["applied"]["services"] and e["station_wrong_cell"] == 1)
    record("buffer_conflict",layout([(0,0),(2,0)],port=(2,3)),["test_east","test_west"],1,
           expect=one_winner("buffer_conflict"))
    record("exit_conflict",layout([(1,1),(3,1)],exit_cell=(2,1)),["test_east","test_west"],1,
           warm_exit=("vehicle_0","vehicle_1"),expect=one_winner("exit_conflict"))
    record("wall",fixture([".#.......",".........","........."],(8,0),[(7,2)],[(0,0)],[15]),
           ["test_east"],1,expect=lambda w,f,e,r: not f[0]["applied"]["moves"] and e["wall_or_boundary"] == 1)
    record("energy",fixture(["........."]*3,(8,0),[(7,2)],[(1,0)],[.5]),
           ["test_east"],1,recover=False,
           expect=lambda w,f,e,r: not f[0]["applied"]["moves"] and e["insufficient_move_energy"] == 1)
    record("energy_emergency",fixture(["........."]*3,(8,0),[(7,2)],[(1,0)],[.45]),
           ["test_east"],5,expect=lambda w,f,e,r: not any(x["applied"]["moves"] for x in f)
           and r["energy_emergency"]>0 and w.outcome=="battery_failure")
    record("head_on_no_radio",HEAD_ON,["charging_rule"]*2,240,warm_exit=("vehicle_0",),
           expect=lambda w,f,e,r: w.outcome=="success" and len(w.exits)==2 and r["retreat"]>0)
    record("urgent_yield",URGENT,["charging_rule"]*2,240,radio=True,warm_exit=("vehicle_1",),
           expect=lambda w,f,e,r: w.outcome=="success" and len(w.exits)==2
           and r["request_yield"]>0 and r["yield_for_peer"]>0)
    record("alternate_path",layout([(1,3),(2,3)]),["test_stalled","idle"],9,
           expect=lambda w,f,e,r: r["local_replan"]>0 and
           any(x["recovery"]["vehicle_0"]["event"]=="local_replan" and x["applied"]["moves"] for x in f))
    record("livelock",layout([(2,1)]),["test_oscillation"],13,
           expect=lambda w,f,e,r: r["livelock_retreat"]+r["livelock_wait"]>0
           and any(x["recovery"]["vehicle_0"]["event"]=="livelock_retreat" for x in f))
    record("starvation_blocked_exit",STARVATION,["charging_rule"]*2,240,
           expect=lambda w,f,e,r: w.outcome=="tick_budget" and not w.exits and r["starvation_risk"]>0)
    return runs
