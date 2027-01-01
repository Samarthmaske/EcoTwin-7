"""Run a reproducible Phase 9.5 training and held-out comparison experiment."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
SUMO_HOME = Path(__import__("os").environ.get("SUMO_HOME", r"C:\Program Files\SUMO"))
if (SUMO_HOME / "tools").is_dir():
    sys.path.insert(0, str(SUMO_HOME / "tools"))
sys.path.insert(0, str(BACKEND_DIR))

from app.services.phase95_experiment import run_phase95_experiment  # noqa: E402
from app.services.q_learning import LearningParameters  # noqa: E402


def parse_seeds(value: str) -> list[int]:
    try:
        return [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as error:
        raise argparse.ArgumentTypeError("Seeds must be comma-separated integers.") from error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-episodes", type=int, default=50)
    parser.add_argument("--training-seed-base", type=int, default=92000)
    parser.add_argument("--held-out-seeds", type=parse_seeds, default=[93001, 93002, 93003, 93004])
    parser.add_argument("--epsilon-decay", type=float, default=0.995)
    parser.add_argument("--epsilon-min", type=float, default=0.05)
    parser.add_argument("--output-root", type=Path, default=None)
    args = parser.parse_args()
    parameters = LearningParameters(epsilon_decay=args.epsilon_decay, epsilon_min=args.epsilon_min)
    parameters.validate()
    try:
        report = run_phase95_experiment(
            episode_count=args.training_episodes,
            training_seed_base=args.training_seed_base,
            held_out_seeds=args.held_out_seeds,
            parameters=parameters,
            **({"output_root": args.output_root} if args.output_root else {}),
        )
    except KeyboardInterrupt:
        print("Experiment interrupted. Completed episode checkpoints and the latest atomic policy were preserved.", file=sys.stderr)
        return 130
    except Exception as error:
        print(f"Experiment failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "run_id": report["run_id"],
        "status": report["status"],
        "training_episode_count_completed": report["training_episode_count_completed"],
        "held_out_seed_count": report["held_out_seed_count"],
        "training_wall_time_seconds": report["training_wall_time_seconds"],
        "summary_path": str(Path(report["experiment_directory"]) / "summary.json"),
        "latest_policy_path": report["latest_policy_path"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
