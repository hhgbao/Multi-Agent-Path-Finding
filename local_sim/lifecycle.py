"""Derive human-readable transitions from the local decision and committed tick.

Used only by replay. The policy receives none of these evaluator observations.
"""


def transitions(frames, request_threshold):
    log = []
    states = {}
    for frame in frames:
        current = frame["state"]["robots"]
        old = {vid: v["self_state"] for vid, v in frame["views"].items()}
        tick = frame["state"]["tick"]
        for vid, info in current.items():
            phases = []
            decision = frame["decisions"].get(vid)
            before = old.get(vid)
            previous = states.get(vid, "IDLE")
            if vid not in states:
                states[vid] = "IDLE"
                log.append(dict(tick=0, robot=vid, phase="IDLE", timing="initial",
                                reason="initial_robot_state"))
            if decision is not None:
                reason = decision["reason"]
                service = decision["action"]["service"]
                soc = before["battery"]
                if previous == "IDLE" and soc < request_threshold:
                    phases.append(("REQUESTING", "decision"))
                if previous == "PARKING" and not reason.startswith("parking_"):
                    phases.append(("RESELECTING", "decision"))
                if reason.startswith("select_station") or (service.startswith("dock") and previous == "IDLE"):
                    phases.append(("SELECTING", "decision"))
                if reason == "yield_short":
                    phases.extend((("YIELDING", "execution"), ("PARKING", "execution")))
                elif reason.startswith("parking_"):
                    phases.append(("PARKING", "execution"))
                elif reason == "full_release" or before["fully_charged"]:
                    phases.append(("EXITING", "execution"))
                elif service in {"dock_short","charge_short"}:
                    phases.append(("SHORT_CHARGING", "execution"))
                elif service in {"dock_full","charge_full"}:
                    if previous == "SHORT_CHARGING" and service == "charge_full":
                        phases.append(("CONTINUE", "decision"))
                    phases.append(("FULL_CHARGING", "execution"))
                elif reason == "above_request_threshold":
                    phases.append(("IDLE", "decision"))
                else:
                    moved = list(before["position"]) != info[0]
                    phases.append(("APPROACHING" if moved else "WAITING", "execution"))
            else:
                reason = "terminal_state"
            if info[2] == "completed":
                phases.append(("COMPLETED", "execution"))
            if info[2] == "dead":
                phases.append(("DEAD", "execution"))
            for phase, timing in phases:
                if phase != states[vid]:
                    log.append(dict(tick=frame["observed_tick"] if timing=="decision" else tick,
                                    robot=vid,phase=phase,timing=timing,reason=reason))
                    states[vid] = phase
    return log
