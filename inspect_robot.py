"""Read one robot's local decisions from a compressed replay."""
import argparse
import gzip
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--robot", default="vehicle_0")
    parser.add_argument("--tick", type=int, help="Exact local observation tick to show all scores")
    args = parser.parse_args()
    with gzip.open(args.trace, "rt", encoding="utf-8") as file:
        trace = json.load(file)
    frames = [frame for frame in trace["frames"] if args.robot in frame["decisions"]]
    if args.tick is not None:
        frame = next((frame for frame in frames if frame["observed_tick"] == args.tick), None)
        if frame is None:
            parser.error("No decision recorded for that robot at this tick")
        print(json.dumps(dict(view=frame["views"][args.robot], decision=frame["decisions"][args.robot],
                              next_state=frame["state"]["robots"][args.robot]), indent=2))
        return
    print("input  result  position     Soc     action            target  reason")
    for frame in frames:
        d = frame["decisions"][args.robot]
        pos, soc, phase, *_ = frame["state"]["robots"][args.robot]
        why, service = d["reason"], d["action"]["service"]
        if not (why.startswith("select_station") or why.endswith("release") or why == "yield_short"
                or service.startswith("dock") or phase in {"completed", "dead"}):
            continue
        action = d["action"]["move"] if service == "none" else service
        sid = "-" if d["target_station"] is None else d["target_station"]
        print(f"{frame['observed_tick']:5}  {frame['state']['tick']:6}  {str(pos):11}  "
              f"{soc:5.1f}%  {action:16} {sid!s:>6}  {why}")


if __name__ == "__main__":
    main()
