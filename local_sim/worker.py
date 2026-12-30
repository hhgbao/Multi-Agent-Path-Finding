"""One process per robot. Stdin receives one LocalView per line."""
from pathlib import Path
import sys

if __package__ in (None, ""):
    # The isolated Python interpreter does not add the script directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_sim.policy import POLICIES
from local_sim.wire import encode, read_view


def main():
    actor = POLICIES[sys.argv[1]]()
    for line in sys.stdin:
        view = read_view(line)
        print(encode(actor.decide(view)), flush=True)


if __name__ == "__main__":
    main()
