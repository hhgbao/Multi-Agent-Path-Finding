"""Demonstrate the LocalView boundary using real shared World ticks."""
import argparse
import json
from pathlib import Path

from integration.prepare import LOCK
from local_sim.runtime import LocalSimulation
from local_sim.sensing import LocalConfig
from shared_sim.world import World

FOCUS = "vehicle_0"
BOARD = "\n".join(["." * 32] * 9)


def scenario(variant="base"):
    starts = [[2, 4], [4, 4], [24, 4]]
    batteries = [24., 16., 8.]
    if variant == "hidden":
        starts = [[2, 4], [4, 4], [26, 4], [25, 6]]
        batteries = [24., 16., 75., 11.]
    elif variant == "visible":
        starts[1] = [3, 4]
    return {"geometry": {"board": BOARD, "exit": [31, 4], "stations": [[5, 4], [24, 4]],
                         "starts": starts, "batteries": batteries}}


def run_demo(variant="base", config=None, steps=5):
    world = World(scenario(variant), LOCK)
    if variant == "hidden":
        world.online[1] = False
        # Different hidden bay owner and state. Neither is in the protocol.
        world.bays["vehicle_2"] = (1, (26, 4))
    policies = {vid: "probe" for vid in world.robots}
    with LocalSimulation(world, LOCK, policies, config=config) as simulation:
        return [simulation.step() for _ in range(steps)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-messages", action="store_true")
    args = parser.parse_args()
    config = LocalConfig(messages_enabled=not args.no_messages)
    baseline = run_demo(config=config)
    hidden = run_demo("hidden", config=config)
    visible = run_demo("visible", config=config)
    checks = {
        "comparison_ticks": len(baseline),
        "same_wire_view_when_hidden_world_changes": all(a["wire"][FOCUS] == b["wire"][FOCUS]
                                                       for a, b in zip(baseline, hidden)),
        "same_decision_and_outgoing_when_hidden_world_changes": all(a["decisions"][FOCUS] == b["decisions"][FOCUS]
                                                                    for a, b in zip(baseline, hidden)),
        "changed_decision_when_next_cell_is_visibly_occupied":
            baseline[0]["decisions"][FOCUS]["action"]["move"].value == "east" and
            visible[0]["decisions"][FOCUS]["action"]["move"].value == "wait",
        "no_message_at_tick_zero": not baseline[0]["views"][FOCUS]["inbox"],
        "messages_received_next_tick": len(baseline[1]["views"][FOCUS]["inbox"]),
        "messages_cleared_by_cancel": not baseline[3]["views"][FOCUS]["inbox"],
        "executed_violations": sum(len(frame["violations"]) for frame in baseline + hidden + visible),
        "radio_enabled": not args.no_messages,
    }
    expected = (checks["same_wire_view_when_hidden_world_changes"]
                and checks["same_decision_and_outgoing_when_hidden_world_changes"]
                and checks["changed_decision_when_next_cell_is_visibly_occupied"]
                and checks["no_message_at_tick_zero"] and checks["messages_cleared_by_cancel"]
                and checks["messages_received_next_tick"] == (0 if args.no_messages else 1)
                and checks["executed_violations"] == 0)
    if not expected:
        raise RuntimeError("LocalView demonstration failed: " + str(checks))
    args.out.mkdir(parents=True, exist_ok=False)
    payloads = {"summary.json": checks, "base.json": baseline, "hidden.json": hidden, "visible.json": visible}
    for name, data in payloads.items():
        (args.out / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    for frame in baseline:
        view = frame["views"][FOCUS]
        action = frame["decisions"][FOCUS]["action"]["move"].value
        position, battery, *_ = frame["state"]["robots"][FOCUS]
        print(f"t={view['tick']}  neighbors={len(view['visible_robots'])}  inbox={len(view['inbox'])}  "
              f"{action:4} -> pos={position} SoC={battery:.1f}%")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
