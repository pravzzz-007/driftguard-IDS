"""
Phase 4: Visualization Generator for DriftGuard.

Generates all required research plots in `experiments/figures/`:
1. performance_over_time.png
2. drift_event_timeline.png
3. static_vs_adaptive_comparison.png
4. precision_recall_trends.png
5. confusion_matrices.png
6. recovery_behaviour.png
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

from src.utils.logger import get_logger

logger = get_logger(__name__)


def plot_performance_over_time(phase3: dict[str, Any], out_dir: Path) -> None:
    tl = phase3.get("timeline", [])
    if not tl:
        return
    pos = [row["position"] for row in tl]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(pos, [r["adaptive_f1"] for r in tl], label="Adaptive HAT (F1)", linewidth=2.0, color="#2563eb")
    ax.plot(pos, [r["static_rf_f1"] for r in tl], label="Static RF (F1)", linewidth=1.8, linestyle="--", color="#dc2626")
    ax.plot(pos, [r["static_lr_f1"] for r in tl], label="Static LR (F1)", linewidth=1.5, linestyle=":", color="#d97706")
    ax.set_title("Model F1-Score Over Chronological Thu–Fri Stream (Rolling Window = 2,000)")
    ax.set_xlabel("Stream Position (Flows)")
    ax.set_ylabel("F1-Score (Attack Class)")
    ax.set_ylim(-0.05, 1.05)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "performance_over_time.png", dpi=150)
    plt.close(fig)


def plot_drift_event_timeline(phase3: dict[str, Any], out_dir: Path) -> None:
    tl = phase3.get("timeline", [])
    events = phase3.get("drift_events", [])
    if not tl:
        return
    pos = [row["position"] for row in tl]
    err_rate = [1.0 - row["adaptive_accuracy"] for row in tl]

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(pos, err_rate, label="Adaptive Rolling Error Rate", color="#0f766e", linewidth=1.8)

    adwin_pos = [e["position"] for e in events if e["detector"] == "ADWIN"]
    ph_pos = [e["position"] for e in events if e["detector"] == "Page-Hinkley"]
    for idx, p in enumerate(adwin_pos):
        ax.axvline(p, color="#ef4444", alpha=0.35, linestyle="--", label="ADWIN Drift" if idx == 0 else None)
    for idx, p in enumerate(ph_pos):
        ax.axvline(p, color="#7c3aed", alpha=0.35, linestyle=":", label="Page-Hinkley Drift" if idx == 0 else None)

    ax.set_title(f"Drift Event Timeline (Total Detected: {len(events)})")
    ax.set_xlabel("Stream Position (Flows)")
    ax.set_ylabel("Error Rate (1 - Accuracy)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "drift_event_timeline.png", dpi=150)
    plt.close(fig)


def plot_static_vs_adaptive_comparison(phase4: dict[str, Any], out_dir: Path) -> None:
    scenarios = phase4.get("scenarios", [])
    if not scenarios:
        return
    names = [s["name"].replace("_", " ").title() for s in scenarios]
    ad_f1 = [s["models"]["adaptive_hat"]["f1_attack"] for s in scenarios]
    rf_f1 = [s["models"]["static_random_forest"]["f1_attack"] for s in scenarios]
    lr_f1 = [s["models"]["static_logistic_regression"]["f1_attack"] for s in scenarios]

    x = np.arange(len(names))
    w = 0.25
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(x - w, ad_f1, width=w, label="Adaptive HAT", color="#2563eb")
    ax.bar(x, rf_f1, width=w, label="Static RF", color="#dc2626")
    ax.bar(x + w, lr_f1, width=w, label="Static LR", color="#d97706")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right")
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("F1-Score (Attack)")
    ax.set_title("Static vs. Adaptive F1-Score Across Controlled Drift Scenarios")
    ax.grid(axis="y", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "static_vs_adaptive_comparison.png", dpi=150)
    plt.close(fig)


def plot_precision_recall_trends(phase3: dict[str, Any], out_dir: Path) -> None:
    tl = phase3.get("timeline", [])
    if not tl:
        return
    pos = [row["position"] for row in tl]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(pos, [r["adaptive_recall"] for r in tl], label="Adaptive HAT Recall", color="#16a34a", linewidth=2.0)
    ax.plot(pos, [r["static_rf_recall"] for r in tl], label="Static RF Recall", color="#dc2626", linestyle="--", linewidth=1.8)
    ax.plot(pos, [1.0 - r["adaptive_fpr"] for r in tl], label="Adaptive HAT Specificity", color="#2563eb", alpha=0.75)
    ax.set_title("Recall & Specificity Trends Over Chronological Thu–Fri Stream")
    ax.set_xlabel("Stream Position (Flows)")
    ax.set_ylabel("Score")
    ax.set_ylim(-0.05, 1.05)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "precision_recall_trends.png", dpi=150)
    plt.close(fig)


def plot_confusion_matrices(phase3: dict[str, Any], out_dir: Path) -> None:
    models = phase3.get("models", {})
    if not models:
        return
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    order = [
        ("adaptive_hat", "Adaptive HAT"),
        ("static_random_forest", "Static Random Forest"),
        ("static_logistic_regression", "Static Logistic Regression"),
    ]
    for ax, (key, title) in zip(axes, order):
        cm_dict = models[key]["confusion_matrix"]
        mat = np.array([[cm_dict["tn"], cm_dict["fp"]], [cm_dict["fn"], cm_dict["tp"]]])
        sns.heatmap(
            mat,
            annot=True,
            fmt=",",
            cmap="Blues",
            cbar=False,
            xticklabels=["Pred BENIGN", "Pred ATTACK"],
            yticklabels=["True BENIGN", "True ATTACK"],
            ax=ax,
        )
        ax.set_title(title)
    fig.suptitle("Confusion Matrices on Chronological Thu–Fri Stream", y=1.02)
    fig.tight_layout()
    fig.savefig(out_dir / "confusion_matrices.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_recovery_behaviour(phase4: dict[str, Any], out_dir: Path) -> None:
    scenarios = {s["name"]: s for s in phase4.get("scenarios", [])}
    targets = [
        ("2_abrupt_drift", "Abrupt Drift (Tuesday → DDoS at 8,000)"),
        ("5_normal_behaviour_shift", "Normal Behaviour Shift (+1.5 std at 8,000)"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    for ax, (key, title) in zip(axes, targets):
        sc = scenarios.get(key)
        if not sc:
            continue
        curve = sc["rolling_curve"]
        pos = [r["position"] for r in curve]
        ax.plot(pos, [r["adaptive_accuracy"] for r in curve], label="Adaptive HAT Acc", color="#2563eb", linewidth=2.0)
        ax.plot(pos, [r["static_rf_accuracy"] for r in curve], label="Static RF Acc", color="#dc2626", linestyle="--", linewidth=1.8)
        if sc["drift_onset_pos"] is not None:
            ax.axvline(sc["drift_onset_pos"], color="#000000", linestyle=":", label="Drift Onset")
        ax.set_title(title)
        ax.set_xlabel("Stream Position")
        ax.set_ylabel("Rolling Accuracy")
        ax.set_ylim(0.0, 1.05)
        ax.grid(alpha=0.3)
        ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "recovery_behaviour.png", dpi=150)
    plt.close(fig)


def generate_all_figures(
    phase3_path: Path = Path("data/reports/phase3_comparison_report.json"),
    phase4_path: Path = Path("experiments/phase4_results.json"),
    out_dir: Path = Path("experiments/figures"),
) -> list[str]:
    """Generate all 6 Phase 4 figures and return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with phase3_path.open("r", encoding="utf-8") as f:
        phase3 = json.load(f)
    with phase4_path.open("r", encoding="utf-8") as f:
        phase4 = json.load(f)

    plot_performance_over_time(phase3, out_dir)
    plot_drift_event_timeline(phase3, out_dir)
    plot_static_vs_adaptive_comparison(phase4, out_dir)
    plot_precision_recall_trends(phase3, out_dir)
    plot_confusion_matrices(phase3, out_dir)
    plot_recovery_behaviour(phase4, out_dir)

    generated = sorted(str(p) for p in out_dir.glob("*.png"))
    logger.info("Generated %d figures in %s", len(generated), out_dir)
    return generated


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Phase 4 figures.")
    parser.add_argument("--phase3", type=Path, default=Path("data/reports/phase3_comparison_report.json"))
    parser.add_argument("--phase4", type=Path, default=Path("experiments/phase4_results.json"))
    parser.add_argument("--out-dir", type=Path, default=Path("experiments/figures"))
    args = parser.parse_args()
    generate_all_figures(args.phase3, args.phase4, args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
