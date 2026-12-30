"""Run a fixed two-session script against World. Requires only Python."""
from integration.prepare import LOCK
from shared_sim.world import World

CASE = {"geometry": {"board": ".....\n.....\n.....", "exit": [4, 1],
                     "stations": [[2, 1]], "starts": [[1, 1]], "batteries": [8.0]}}
ROBOT = "vehicle_0"


def run():
    world = World(CASE, LOCK)

    def tick(services=(), move=None, bays=None):
        snapshot = world.step(services=services, moves={ROBOT: move} if move else None, bays=bays)
        position, battery, phase, _, _ = snapshot["robots"][ROBOT]
        print(f"{world.tick:2} {str(tuple(position)):8} {battery:5.1f}%  {phase:10}  "
              f"{' '.join(op[0] for op in services)}")
        if world.violations:
            raise RuntimeError(world.violations)

    print(" # Position   SoC    Phase        Service")
    tick(move=(2, 1))
    tick([("dock", ROBOT, 0), ("charge", ROBOT, 0, 20)])
    while world.robots[ROBOT].battery < 20:
        tick([("charge", ROBOT, 0, 20)])
    tick([("release", ROBOT, 0, 20)], move=(2, 2), bays={ROBOT: (0, (2, 2))})
    tick()
    tick(move=(2, 1), bays={})
    tick([("dock", ROBOT, 0), ("charge", ROBOT, 0, 90)])
    while world.robots[ROBOT].battery < 90:
        tick([("charge", ROBOT, 0, 90)])
    tick([("release", ROBOT, 0, 90)], move=(3, 1))
    tick(move=(4, 1))
    print(f"Outcome {world.outcome}. Qualified EXIT: {world.exits[ROBOT][1] >= world.exit_soc}.")
    assert world.outcome == "success" and world.exits[ROBOT] == (24, 89.0)
    assert [s["will_resume"] for s in world.sessions] == [True, False]


if __name__ == "__main__":
    run()
