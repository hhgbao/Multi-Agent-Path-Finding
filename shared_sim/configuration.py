"""Read the shared physics configuration with only Python standard library."""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "centralized.lock.json").read_text(encoding="utf-8"))
