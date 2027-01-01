"""Run the controlled Phase 9.6 Q-learning refinement and evaluation suite."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
SUMO_HOME = Path(os.environ.get("SUMO_HOME", r"C:\Program Files\SUMO"))
if (SUMO_HOME / "tools").is_dir():
    sys.path.insert(0, str(SUMO_HOME / "tools"))
sys.path.insert(0, str(BACKEND_DIR))

from app.services.phase96_experiment import run_phase96_experiments  # noqa: E402


def parse_seeds(value: str) -> list[int]:
    try:
        return [int(item.strip()) for item in value.split(",") if item.strip()]
    except ValueError as error:
        raise argparse.ArgumentTypeError("Seeds must be comma-separated integers.") from error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-episodes", type=int, default=75)
    parser.add_argument("--training-seed-base", type=int, default=96000)
    parser.add_argument("--held-out-seeds", type=parse_seeds, default=list(range(97001, 97013)))
    args = parser.parse_args()
    try:
        report = run_phase96_experiments(args.training_episodes, args.training_seed_base, args.held_out_seeds)
    except KeyboardInterrupt:
        print("Phase 9.6 interrupted; completed policy and episode checkpoints remain available.", file=sys.stderr)
        return 130
    except Exception as error:
        print(f"Phase 9.6 failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "run_id": report["run_id"],
        "status": report["status"],
        "wall_time_seconds": report["wall_time_seconds"],
        "summary_path": str(Path(report["experiment_directory"]) / "summary.json"),
        "original_phase95_policy_preserved": report["original_phase95_policy_preserved"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
