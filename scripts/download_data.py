"""Download the large artifacts from Hugging Face into this repository's layout.

    python scripts/download_data.py --dataset hhgbao/charging-mapf-benchmark \
                                    --model   hhgbao/charging-mapf-d-learn   (optional)
"""
import argparse
from pathlib import Path
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1]

ap = argparse.ArgumentParser()
ap.add_argument("--dataset", required=True, help="HF dataset repo id")
ap.add_argument("--model", help="HF model repo id (checkpoints are already in git; use to refresh)")
args = ap.parse_args()

snapshot_download(repo_id=args.dataset, repo_type="dataset", local_dir=str(ROOT))
print("dataset restored into", ROOT)
if args.model:
    snapshot_download(repo_id=args.model, repo_type="model", local_dir=str(ROOT / "checkpoints"))
    print("checkpoints restored into", ROOT / "checkpoints")
