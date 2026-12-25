"""
DriftGuard Unified CLI Entrypoint.

Supports running the web dashboard (Waitress/Flask) or executing any pipeline phase.
"""

from __future__ import annotations

import argparse
import os
import sys

from src.utils.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description="DriftGuard Adaptive IDS CLI")
    parser.add_argument(
        "--mode",
        choices=["serve", "train-static", "run-adaptive", "run-experiments", "build-replay"],
        default="serve",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 5000)))
    args = parser.parse_args()

    cfg = load_config("config.yaml")

    if args.mode == "serve":
        from waitress import serve
        from app.app import app

        print(f"Serving DriftGuard on http://{args.host}:{args.port} (Waitress WSGI)")
        serve(app, host=args.host, port=args.port, threads=4)
        return 0
    if args.mode == "train-static":
        from src.detection.static_ids import run_static_pipeline
        run_static_pipeline(cfg)
        return 0
    if args.mode == "run-adaptive":
        from src.detection.adaptive_ids import run_adaptive_comparison
        run_adaptive_comparison(cfg)
        return 0
    if args.mode == "run-experiments":
        from src.evaluation.experiments import run_all_phase4_experiments
        from src.evaluation.visualization import generate_all_figures
        run_all_phase4_experiments(cfg)
        generate_all_figures()
        return 0
    if args.mode == "build-replay":
        from src.detection.prediction import build_demo_replay_sample
        build_demo_replay_sample(cfg)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
