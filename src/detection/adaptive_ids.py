"""
Phase 3: Adaptive Learning Engine & Static vs. Adaptive Comparison.

Implements strict prequential evaluation (Predict -> Evaluate -> Learn) using
River's HoeffdingAdaptiveTreeClassifier paired with ADWIN and Page-Hinkley
drift detection, model versioning, and fair comparison against Phase 2 static models.
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from river import tree

from src.data.preprocessing import FeaturePreprocessor
from src.data.stream import iter_chronological_stream
from src.drift.drift_monitor import DriftMonitor
from src.evaluation.metrics import compute_binary_metrics, compute_per_attack_detection
from src.utils.config import load_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def row_to_dict(row: np.ndarray, feature_names: list[str]) -> dict[str, float]:
    """Convert a 1D numpy feature vector to a River-compatible dict."""
    return {name: float(val) for name, val in zip(feature_names, row)}


def save_model_version(
    model: Any,
    versions_dir: Path,
    version_num: int,
    position: int,
    timestamp: str,
    file_name: str,
    trigger: str,
    rolling_metrics: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Persist an adaptive model snapshot and return its version metadata."""
    versions_dir.mkdir(parents=True, exist_ok=True)
    version_tag = f"v{version_num}"
    model_path = versions_dir / f"adaptive_{version_tag}.pkl"
    with model_path.open("wb") as f:
        pickle.dump(model, f)

    return {
        "version": version_tag,
        "model_path": str(model_path),
        "position": position,
        "timestamp": timestamp,
        "file_name": file_name,
        "trigger": trigger,
        "rolling_metrics": rolling_metrics or {},
    }


def build_adaptive_model(seed: int) -> tree.HoeffdingAdaptiveTreeClassifier:
    """Create a River HoeffdingAdaptiveTreeClassifier configured for concept drift."""
    return tree.HoeffdingAdaptiveTreeClassifier(
        grace_period=100,
        delta=1e-4,
        leaf_prediction="nba",
        seed=seed,
    )


def run_adaptive_comparison(
    cfg: dict[str, Any],
    stride_override: int | None = None,
) -> dict[str, Any]:
    """
    Warm-up adaptive model on Mon-Wed, then run strict prequential comparison
    against Phase 2 Static RF & Static LR on the chronological Thu-Fri stream.
    """
    seed = int(cfg["project"]["random_seed"])
    static_dir = Path(cfg["static_ids"]["models_dir"])
    adaptive_cfg = cfg["adaptive_ids"]
    adaptive_dir = Path(adaptive_cfg["models_dir"])
    versions_dir = Path(adaptive_cfg["versions_dir"])
    adaptive_dir.mkdir(parents=True, exist_ok=True)
    versions_dir.mkdir(parents=True, exist_ok=True)

    # Load Phase 2 frozen preprocessor and static baselines
    preprocessor = FeaturePreprocessor.load(static_dir / "preprocessor.joblib")
    static_rf = joblib.load(static_dir / "random_forest.joblib")
    static_lr = joblib.load(static_dir / "logistic_regression.joblib")
    feature_names = preprocessor.selected_features_

    train_days = cfg["static_ids"]["temporal_train_days"]
    test_days = cfg["static_ids"]["temporal_test_days"]
    warmup_stride = int(stride_override or adaptive_cfg.get("warmup_stride", 5))
    stream_stride = int(stride_override or adaptive_cfg.get("stream_stride", 5))
    window_size = int(adaptive_cfg.get("window_size", 2000))

    model = build_adaptive_model(seed)

    # --- 1. Chronological Warm-up on Mon-Wed (same historical period as static models) ---
    logger.info("Warming up adaptive model chronologically on %s (stride=%d)...", train_days, warmup_stride)
    warmup_count = 0
    t_warm0 = time.perf_counter()
    for _meta, X_df, y_bin, _y_lbl, _ts in iter_chronological_stream(
        cfg, days=train_days, stride=warmup_stride
    ):
        X_proc = preprocessor.transform(X_df)
        for i in range(len(X_proc)):
            x_dict = row_to_dict(X_proc[i], feature_names)
            y = int(y_bin[i])
            w = 3.0 if y == 1 else 1.0
            model.learn_one(x_dict, y, w=w)
            warmup_count += 1
    logger.info("Warm-up complete: %d flows in %.2fs", warmup_count, time.perf_counter() - t_warm0)

    version_history: list[dict[str, Any]] = []
    version_num = 1
    version_history.append(
        save_model_version(
            model=model,
            versions_dir=versions_dir,
            version_num=version_num,
            position=0,
            timestamp="warmup_end",
            file_name="Mon-Wed",
            trigger="initial_warmup",
        )
    )

    # --- 2. Prequential Evaluation on Chronological Thu-Fri Stream ---
    logger.info("Starting prequential stream on %s (stride=%d)...", test_days, stream_stride)
    drift_monitor = DriftMonitor(
        adwin_delta=float(adaptive_cfg.get("adwin_delta", 0.002)),
        ph_threshold=float(adaptive_cfg.get("ph_threshold", 50.0)),
        window_size=500,
        cooldown_samples=int(adaptive_cfg.get("cooldown_samples", 1000)),
    )

    y_true_all: list[int] = []
    y_lbl_all: list[str] = []
    pred_adap_all: list[int] = []
    prob_adap_all: list[float] = []
    pred_rf_all: list[int] = []
    prob_rf_all: list[float] = []
    pred_lr_all: list[int] = []
    prob_lr_all: list[float] = []

    timeline: list[dict[str, Any]] = []
    pos = 0
    t_stream0 = time.perf_counter()

    for meta, X_df, y_bin, y_lbl, ts_series in iter_chronological_stream(
        cfg, days=test_days, stride=stream_stride
    ):
        X_proc = preprocessor.transform(X_df)
        # Vectorized static predictions for this chunk (strictly frozen)
        rf_preds = static_rf.predict(X_proc).astype(int)
        rf_probs = static_rf.predict_proba(X_proc)[:, 1].astype(float)
        lr_preds = static_lr.predict(X_proc).astype(int)
        lr_probs = static_lr.predict_proba(X_proc)[:, 1].astype(float)

        for i in range(len(X_proc)):
            x_dict = row_to_dict(X_proc[i], feature_names)
            y_true = int(y_bin[i])
            lbl_str = str(y_lbl.iloc[i])
            ts_str = str(ts_series.iloc[i]) if i < len(ts_series) else ""

            # 1. PREDICT
            proba_dict = model.predict_proba_one(x_dict)
            y_prob_adap = float(proba_dict.get(1, 0.0)) if proba_dict else 0.0
            y_pred_adap = 1 if y_prob_adap >= 0.5 else 0

            # 2. EVALUATE & MONITOR DRIFT
            y_true_all.append(y_true)
            y_lbl_all.append(lbl_str)
            pred_adap_all.append(y_pred_adap)
            prob_adap_all.append(y_prob_adap)
            pred_rf_all.append(int(rf_preds[i]))
            prob_rf_all.append(float(rf_probs[i]))
            pred_lr_all.append(int(lr_preds[i]))
            prob_lr_all.append(float(lr_probs[i]))

            error = 1 if y_pred_adap != y_true else 0
            triggered = drift_monitor.update(
                error=error,
                position=pos,
                timestamp=ts_str,
                file_name=meta["name"],
            )
            if triggered:
                version_num += 1
                triggers_str = ", ".join(ev.detector for ev in triggered)
                w_start = max(0, len(y_true_all) - window_size)
                w_metrics = compute_binary_metrics(
                    np.array(y_true_all[w_start:]),
                    np.array(pred_adap_all[w_start:]),
                )
                version_history.append(
                    save_model_version(
                        model=model,
                        versions_dir=versions_dir,
                        version_num=version_num,
                        position=pos,
                        timestamp=ts_str,
                        file_name=meta["name"],
                        trigger=f"drift_detected ({triggers_str})",
                        rolling_metrics={
                            "accuracy": round(w_metrics["accuracy"], 4),
                            "f1_attack": round(w_metrics["f1_attack"], 4),
                            "recall_attack": round(w_metrics["recall_attack"], 4),
                        },
                    )
                )

            # 3. LEARN (after prediction & evaluation, cost-sensitive for class imbalance)
            w = 3.0 if y_true == 1 else 1.0
            model.learn_one(x_dict, y_true, w=w)
            pos += 1

            # Record rolling window metrics for timeline
            if pos % window_size == 0:
                yt_w = np.array(y_true_all[-window_size:])
                adap_w = compute_binary_metrics(yt_w, np.array(pred_adap_all[-window_size:]))
                rf_w = compute_binary_metrics(yt_w, np.array(pred_rf_all[-window_size:]))
                lr_w = compute_binary_metrics(yt_w, np.array(pred_lr_all[-window_size:]))
                timeline.append({
                    "position": pos,
                    "timestamp": ts_str,
                    "file_name": meta["name"],
                    "adaptive_accuracy": round(adap_w["accuracy"], 4),
                    "adaptive_f1": round(adap_w["f1_attack"], 4),
                    "adaptive_recall": round(adap_w["recall_attack"], 4),
                    "adaptive_fpr": round(adap_w["false_positive_rate"], 4),
                    "static_rf_accuracy": round(rf_w["accuracy"], 4),
                    "static_rf_f1": round(rf_w["f1_attack"], 4),
                    "static_rf_recall": round(rf_w["recall_attack"], 4),
                    "static_rf_fpr": round(rf_w["false_positive_rate"], 4),
                    "static_lr_accuracy": round(lr_w["accuracy"], 4),
                    "static_lr_f1": round(lr_w["f1_attack"], 4),
                    "static_lr_recall": round(lr_w["recall_attack"], 4),
                    "static_lr_fpr": round(lr_w["false_positive_rate"], 4),
                })

    elapsed = time.perf_counter() - t_stream0
    throughput = pos / elapsed if elapsed > 0 else 0.0
    logger.info("Stream finished: %d flows in %.2fs (%.1f flows/s)", pos, elapsed, throughput)

    # Save final adaptive model & version history
    with (adaptive_dir / "adaptive_hat.pkl").open("wb") as f:
        pickle.dump(model, f)
    with (versions_dir / "version_history.json").open("w", encoding="utf-8") as f:
        json.dump(version_history, f, indent=2)

    y_true_arr = np.array(y_true_all, dtype=np.int8)
    y_lbl_ser = pd.Series(y_lbl_all)

    adap_metrics = compute_binary_metrics(y_true_arr, np.array(pred_adap_all), np.array(prob_adap_all))
    adap_metrics["per_attack_detection"] = compute_per_attack_detection(y_lbl_ser, np.array(pred_adap_all))

    rf_metrics = compute_binary_metrics(y_true_arr, np.array(pred_rf_all), np.array(prob_rf_all))
    rf_metrics["per_attack_detection"] = compute_per_attack_detection(y_lbl_ser, np.array(pred_rf_all))

    lr_metrics = compute_binary_metrics(y_true_arr, np.array(pred_lr_all), np.array(prob_lr_all))
    lr_metrics["per_attack_detection"] = compute_per_attack_detection(y_lbl_ser, np.array(pred_lr_all))

    report = {
        "stream_config": {
            "train_days": train_days,
            "test_days": test_days,
            "warmup_rows": warmup_count,
            "stream_rows": pos,
            "stride": stream_stride,
            "elapsed_seconds": round(elapsed, 2),
            "throughput_flows_per_sec": round(throughput, 2),
        },
        "models": {
            "adaptive_hat": adap_metrics,
            "static_random_forest": rf_metrics,
            "static_logistic_regression": lr_metrics,
        },
        "drift_events": drift_monitor.to_dicts(),
        "total_drift_events": len(drift_monitor.events),
        "model_versions_count": len(version_history),
        "timeline": timeline,
    }

    reports_dir = Path(cfg["dataset"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    with (reports_dir / "phase3_comparison_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    with (reports_dir / "phase3_comparison_report.md").open("w", encoding="utf-8") as f:
        f.write(render_phase3_report_md(report))

    logger.info("Saved Phase 3 comparison report to %s", reports_dir)
    return report


def render_phase3_report_md(report: dict[str, Any]) -> str:
    """Render Phase 3 Static vs. Adaptive comparison report as Markdown."""
    sc = report["stream_config"]
    lines = [
        "# DriftGuard — Phase 3: Concept Drift & Adaptive Learning Report",
        "",
        f"- **Warm-up Stream:** {sc['warmup_rows']:,} flows ({', '.join(sc['train_days'])})",
        f"- **Evaluation Stream (Prequential Predict→Evaluate→Learn):** {sc['stream_rows']:,} flows ({', '.join(sc['test_days'])}, stride={sc['stride']})",
        f"- **Throughput:** {sc['throughput_flows_per_sec']:.1f} flows/sec ({sc['elapsed_seconds']:.2f}s total)",
        f"- **Drift Events Detected:** {report['total_drift_events']} (Model Versions Saved: {report['model_versions_count']})",
        "",
        "## 1. Static vs. Adaptive Performance (Identical Chronological Stream)",
        "",
        "| Model | Accuracy | Precision | Recall | F1 (Attack) | F1 (Macro) | FPR | Specificity | ROC-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, m in report["models"].items():
        auc = f"{m['roc_auc']:.4f}" if m["roc_auc"] is not None else "N/A"
        lines.append(
            f"| `{name}` | {m['accuracy']:.4f} | {m['precision_attack']:.4f} | "
            f"{m['recall_attack']:.4f} | {m['f1_attack']:.4f} | {m['f1_macro']:.4f} | "
            f"{m['false_positive_rate']:.4f} | {m['specificity']:.4f} | {auc} |"
        )

    lines.extend([
        "",
        "## 2. Per-Attack Detection Rate (Adaptive HAT vs. Static RF)",
        "",
        "| Traffic Label | Total Flows | Adaptive HAT Rate | Static RF Rate |",
        "|---|---:|---:|---:|",
    ])
    adap_bd = report["models"]["adaptive_hat"]["per_attack_detection"]
    rf_bd = report["models"]["static_random_forest"]["per_attack_detection"]
    for lbl in adap_bd:
        a_rate = adap_bd[lbl].get("detection_rate", adap_bd[lbl].get("specificity", 0.0))
        r_rate = rf_bd[lbl].get("detection_rate", rf_bd[lbl].get("specificity", 0.0))
        lines.append(f"| `{lbl}` | {adap_bd[lbl]['total']:,} | {a_rate:.4f} | {r_rate:.4f} |")

    lines.extend([
        "",
        "## 3. Sample Drift Events (First 15)",
        "",
        "| ID | Position | Timestamp | File | Detector | Pre-Drift Err | Post-Drift Err | Recovery (samples) |",
        "|---:|---:|---|---|---|---:|---:|---:|",
    ])
    for ev in report["drift_events"][:15]:
        post_err = f"{ev['post_drift_error_rate']:.4f}" if ev["post_drift_error_rate"] is not None else "N/A"
        rec = str(ev["recovery_samples"]) if ev["recovery_samples"] is not None else "N/A"
        lines.append(
            f"| {ev['event_id']} | {ev['position']:,} | {ev['timestamp']} | `{ev['file_name']}` | "
            f"`{ev['detector']}` | {ev['pre_drift_error_rate']:.4f} | {post_err} | {rec} |"
        )

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 3 Adaptive IDS vs Static IDS comparison.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--stride", type=int, default=None)
    args = parser.parse_args()
    cfg = load_config(args.config)
    run_adaptive_comparison(cfg, stride_override=args.stride)
    return 0


if __name__ == "__main__":
    sys.exit(main())
