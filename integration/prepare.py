"""Build two work copies from a verified, unchanged C9A archive."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "centralized.lock.json").read_text(encoding="utf-8"))


PATCHES = {
    "core/grid.py": [
        ("import numpy as np", "import numpy as np\nfrom shared_sim.physics import has_port"),
        ("return self.is_online and len(self.occupied_slots) < self.capacity",
         "return has_port(self.is_online, len(self.occupied_slots), self.capacity) if self.capacity == 1 else self.is_online and len(self.occupied_slots) < self.capacity"),
    ],
    "agents/vehicle.py": [
        ("class VehicleAgent(Agent):", "from shared_sim.physics import add_charge, drain\n\n\nclass VehicleAgent(Agent):"),
        ("max(self.battery_level, min(self.charge_target, self.battery_level + self.charge_rate))",
         "add_charge(self.battery_level, self.charge_target, self.charge_rate)"),
        ("max(0.0, round(self.battery_level - amount, 10))", "drain(self.battery_level, amount)"),
    ],
    "sim/charging_routes.py": [
        ("class ChargingRouteCoordinator:", "from shared_sim.physics import movement_errors\n\n\nclass ChargingRouteCoordinator:"),
        ('''                prefix = {v.unique_id: [v.position, next_pos[v.unique_id]]
                          for v in vehicles if v.status != S.COMPLETED}
                if validate_trajectories(prefix):''',
         '''                positions = {v.unique_id: v.position for v in vehicles if v.status != S.COMPLETED}
                if movement_errors(positions, next_pos, model.grid.is_walkable):'''),
    ],
    "sim/model.py": [
        ("class OrderedScheduler(BaseScheduler):",
         "from shared_sim.physics import reached_exit, terminal_outcome\n\n\nclass OrderedScheduler(BaseScheduler):"),
        ('''if (vehicle.status != VehicleStatus.DEAD and vehicle.charging_complete
                    and self.grid.exit_position is not None
                    and vehicle.position == self.grid.exit_position):''',
         '''if reached_exit(vehicle.position, self.grid.exit_position, vehicle.charging_complete,
                            vehicle.status == VehicleStatus.DEAD):'''),
        ('''        if self.run_trace.last_violations:
            self.finish('safety_violation', ', '.join(self.run_trace.last_violations))
        elif self.run_trace.dead_robots:
            self.finish('battery_failure', 'At least one vehicle exhausted its battery')
        elif self.vehicles and all(v.status == VehicleStatus.COMPLETED for v in self.vehicles.values()):
            self.finish('success', 'All vehicles completed the charging and exit task')''',
         '''        outcome = terminal_outcome(self.run_trace.last_violations, self.run_trace.dead_robots,
                                   self.vehicles and all(v.status == VehicleStatus.COMPLETED
                                                         for v in self.vehicles.values()))
        if outcome:
            reasons = {'safety_violation': ', '.join(self.run_trace.last_violations),
                       'battery_failure': 'At least one vehicle exhausted its battery',
                       'success': 'All vehicles completed the charging and exit task'}
            self.finish(outcome, reasons[outcome])''')
    ],
}


def prepare(destination):
    archive = ROOT / LOCK["archive"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != LOCK["sha256"]:
        raise ValueError("Centralized 9A archive does not match the official lock")
    destination.mkdir(parents=True, exist_ok=False)
    original = destination / "original"
    integrated = destination / "integrated"
    with zipfile.ZipFile(archive) as z:
        z.extractall(original)
    old = original / "multi-robot-windows"
    new = integrated / "multi-robot-windows"
    shutil.copytree(old, new)
    for rel, replacements in PATCHES.items():
        target = new / rel
        source = target.read_text(encoding="utf-8")
        for before, after in replacements:
            if source.count(before) != 1:
                raise ValueError(f"Integration anchor changed in {rel}: {before.splitlines()[0]}")
            source = source.replace(before, after)
        target.write_text(source, encoding="utf-8")
    shutil.copytree(ROOT / "shared_sim", new / "shared_sim", ignore=shutil.ignore_patterns("__pycache__"))
    return old, new
