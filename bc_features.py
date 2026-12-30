from local_sim.charging_rule import ChargingRule
from local_sim.navigation import travel_distances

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

