"""
Phase 4: Controlled Experimental Evaluation for DriftGuard.

Evaluates Static vs. Adaptive IDS across 5 controlled scenarios:
1. Stable network traffic (real_dataset)
2. Abrupt changes in traffic (real_dataset)
3. Gradually changing traffic (simulated_drift)
4. Changes in attack distribution (real_dataset)
5. Changes in normal network behaviour (simulated_drift)

Measures detection performance, precision, recall, F1, FPR, drift detection delay,
recovery time, model update frequency, and processing throughput.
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

from src.data.ingestion import iter_csv_chunks
from src.data.preprocessing import FeaturePreprocessor, clean_chunk
from src.detection.adaptive_ids import row_to_dict
from src.drift.drift_monitor import DriftMonitor
from src.evaluation.metrics import compute_binary_metrics
from src.utils.config import load_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def load_file_slice(
    raw_dir: Path,
    file_name: str,
    encoding: str,
    cfg: dict[str, Any],
    max_rows: int,
    stride: int = 2,
) -> tuple[np.ndarray, np.ndarray, pd.Series]:
    """Load and clean up to max_rows from a single CSV file with deterministic stride."""
    prep = FeaturePreprocessor.load(Path(cfg["static_ids"]["models_dir"]) / "preprocessor.joblib")
    X_parts: list[np.ndarray] = []
    y_parts: list[np.ndarray] = []
    lbl_parts: list[pd.Series] = []
    collected = 0

    for chunk in iter_csv_chunks(raw_dir / file_name, encoding=encoding, chunk_size=50_000):
        if stride > 1:
            chunk = chunk.iloc[::stride]
        X_df, y_bin, y_lbl = clean_chunk(chunk, cfg)
        X_proc = prep.transform(X_df)
        need = max_rows - collected
        if len(X_proc) > need:
            X_proc = X_proc[:need]
            y_bin = y_bin[:need]
            y_lbl = y_lbl.iloc[:need]
        X_parts.append(X_proc)
        y_parts.append(y_bin)
        lbl_parts.append(y_lbl.reset_index(drop=True))
        collected += len(X_proc)
        if collected >= max_rows:
            break

    return np.vstack(X_parts), np.concatenate(y_parts), pd.concat(lbl_parts, ignore_index=True)


def run_controlled_scenario(
    name: str,
    origin_type: str,
    description: str,
    X_stream: np.ndarray,
    y_stream: np.ndarray,
    drift_onset_pos: int | None,
    feature_names: list[str],
    static_rf: Any,
    static_lr: Any,
    base_adaptive_path: Path,
    window_size: int = 500,
) -> dict[str, Any]:
    """Run a single controlled scenario comparing Static RF, Static LR, and Adaptive HAT."""
    logger.info("Running scenario '%s' (%s, n=%d, onset=%s)...", name, origin_type, len(X_stream), drift_onset_pos)

    with base_adaptive_path.open("rb") as f:
        adaptive_model = pickle.load(f)

    monitor = DriftMonitor(
        adwin_delta=0.002,
        ph_threshold=50.0,
        window_size=window_size,
        recovery_error_target=0.08,
        cooldown_samples=500,
    )

    rf_preds = static_rf.predict(X_stream).astype(int)
    lr_preds = static_lr.predict(X_stream).astype(int)

    adap_preds = np.zeros(len(X_stream), dtype=np.int8)
    adap_probs = np.zeros(len(X_stream), dtype=np.float32)

    updates_count = 0
    rolling_curve: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for i in range(len(X_stream)):
        x_dict = row_to_dict(X_stream[i], feature_names)
        y_true = int(y_stream[i])

        # Predict
        proba = adaptive_model.predict_proba_one(x_dict)
        p1 = float(proba.get(1, 0.0)) if proba else 0.0
        y_pred = 1 if p1 >= 0.5 else 0
        adap_preds[i] = y_pred
        adap_probs[i] = p1

        # Evaluate & Monitor
        err = 1 if y_pred != y_true else 0
        monitor.update(err, position=i, timestamp=f"step_{i}", file_name=name)

        # Learn (cost-sensitive)
        w = 3.0 if y_true == 1 else 1.0
        adaptive_model.learn_one(x_dict, y_true, w=w)
        updates_count += 1

        if (i + 1) % window_size == 0:
            s = i + 1 - window_size
            e = i + 1
            yt_w = y_stream[s:e]
            m_ad = compute_binary_metrics(yt_w, adap_preds[s:e])
            m_rf = compute_binary_metrics(yt_w, rf_preds[s:e])
            m_lr = compute_binary_metrics(yt_w, lr_preds[s:e])
            rolling_curve.append({
                "position": e,
                "adaptive_accuracy": round(m_ad["accuracy"], 4),
                "adaptive_f1": round(m_ad["f1_attack"], 4),
                "adaptive_fpr": round(m_ad["false_positive_rate"], 4),
                "static_rf_accuracy": round(m_rf["accuracy"], 4),
                "static_rf_f1": round(m_rf["f1_attack"], 4),
                "static_rf_fpr": round(m_rf["false_positive_rate"], 4),
                "static_lr_accuracy": round(m_lr["accuracy"], 4),
                "static_lr_f1": round(m_lr["f1_attack"], 4),
            })

    elapsed = time.perf_counter() - t0
    throughput = len(X_stream) / elapsed if elapsed > 0 else 0.0

    # Compute drift detection delay & recovery after known onset
    detection_delay: int | None = None
    recovery_time: int | None = None
    if drift_onset_pos is not None:
        post_events = [ev for ev in monitor.events if ev.position >= drift_onset_pos]
        if post_events:
            first_ev = post_events[0]
            detection_delay = int(first_ev.position - drift_onset_pos)
            recovery_time = first_ev.recovery_samples

    return {
        "name": name,
        "origin_type": origin_type,
        "description": description,
        "total_samples": int(len(X_stream)),
        "drift_onset_pos": drift_onset_pos,
        "elapsed_seconds": round(elapsed, 2),
        "throughput_flows_per_sec": round(throughput, 2),
        "model_updates": updates_count,
        "update_frequency_per_1k": round(updates_count / max(len(X_stream) / 1000.0, 1.0), 1),
        "drift_events_count": len(monitor.events),
        "drift_detection_delay_samples": detection_delay,
        "recovery_time_samples": recovery_time,
        "drift_events": monitor.to_dicts(),
        "models": {
            "adaptive_hat": compute_binary_metrics(y_stream, adap_preds, adap_probs),
            "static_random_forest": compute_binary_metrics(y_stream, rf_preds),
            "static_logistic_regression": compute_binary_metrics(y_stream, lr_preds),
        },
        "rolling_curve": rolling_curve,
    }


def run_all_phase4_experiments(cfg: dict[str, Any]) -> dict[str, Any]:
    """Execute all 5 controlled Phase 4 experiments with fixed seed."""
    seed = int(cfg["project"]["random_seed"])
    rng = np.random.default_rng(seed)

    raw_dir = Path(cfg["dataset"]["raw_dir"])
    static_dir = Path(cfg["static_ids"]["models_dir"])
    base_adaptive_path = Path(cfg["adaptive_ids"]["versions_dir"]) / "adaptive_v1.pkl"

    prep = FeaturePreprocessor.load(static_dir / "preprocessor.joblib")
    static_rf = joblib.load(static_dir / "random_forest.joblib")
    static_lr = joblib.load(static_dir / "logistic_regression.joblib")
    feature_names = prep.selected_features_

    # Load slices for controlled experiments
    X_tue, y_tue, _ = load_file_slice(raw_dir, "Tuesday-WorkingHours.pcap_ISCX.csv", "utf-8", cfg, 20_000, stride=4)
    X_wed, y_wed, _ = load_file_slice(raw_dir, "Wednesday-workingHours.pcap_ISCX.csv", "utf-8", cfg, 15_000, stride=4)
    X_web, y_web, _ = load_file_slice(raw_dir, "Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv", "cp1252", cfg, 12_000, stride=3)
    X_ps, y_ps, _ = load_file_slice(raw_dir, "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv", "utf-8", cfg, 15_000, stride=3)
    X_ddos, y_ddos, _ = load_file_slice(raw_dir, "Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv", "utf-8", cfg, 15_000, stride=3)

    scenarios: list[dict[str, Any]] = []

    # 1. Stable Traffic (Real Dataset)
    scenarios.append(
        run_controlled_scenario(
            name="1_stable_traffic",
            origin_type="real_dataset",
            description="Real Tuesday traffic (in-distribution BENIGN + Patator attacks seen during Mon-Wed training).",
            X_stream=X_tue[:15_000],
            y_stream=y_tue[:15_000],
            drift_onset_pos=None,
            feature_names=feature_names,
            static_rf=static_rf,
            static_lr=static_lr,
            base_adaptive_path=base_adaptive_path,
        )
    )

    # 2. Abrupt Drift (Real Dataset: Tuesday -> Friday DDoS)
    X_abrupt = np.vstack([X_tue[:8_000], X_ddos[:12_000]])
    y_abrupt = np.concatenate([y_tue[:8_000], y_ddos[:12_000]])
    scenarios.append(
        run_controlled_scenario(
            name="2_abrupt_drift",
            origin_type="real_dataset",
            description="Abrupt transition at step 8,000 from Tuesday traffic to unseen Friday DDoS traffic.",
            X_stream=X_abrupt,
            y_stream=y_abrupt,
            drift_onset_pos=8_000,
            feature_names=feature_names,
            static_rf=static_rf,
            static_lr=static_lr,
            base_adaptive_path=base_adaptive_path,
        )
    )

    # 3. Gradual Drift (Simulated mixture: Tuesday -> linear mix -> Friday PortScan)
    n_pre, n_mix, n_post = 5_000, 10_000, 8_000
    X_mix_list, y_mix_list = [], []
    idx_old, idx_new = 5_000, 0
    for step in range(n_mix):
        p_new = (step + 1) / n_mix
        if rng.random() < p_new:
            X_mix_list.append(X_ps[idx_new % len(X_ps)])
            y_mix_list.append(y_ps[idx_new % len(y_ps)])
            idx_new += 1
        else:
            X_mix_list.append(X_tue[idx_old % len(X_tue)])
            y_mix_list.append(y_tue[idx_old % len(y_tue)])
            idx_old += 1
    X_grad = np.vstack([X_tue[:n_pre], np.array(X_mix_list), X_ps[idx_new:idx_new + n_post]])
    y_grad = np.concatenate([y_tue[:n_pre], np.array(y_mix_list), y_ps[idx_new:idx_new + n_post]])
    scenarios.append(
        run_controlled_scenario(
            name="3_gradual_drift",
            origin_type="simulated_drift",
            description="Simulated gradual transition (linear mixing p_new: 0->1 over steps 5,000..15,000) from Tuesday to Friday PortScan.",
            X_stream=X_grad,
            y_stream=y_grad,
            drift_onset_pos=n_pre,
            feature_names=feature_names,
            static_rf=static_rf,
            static_lr=static_lr,
            base_adaptive_path=base_adaptive_path,
        )
    )

    # 4. Attack Distribution Shift (Real Dataset: Wednesday DoS -> Thursday WebAttacks -> Friday PortScan)
    X_atk_shift = np.vstack([X_wed[:8_000], X_web[:8_000], X_ps[:8_000]])
    y_atk_shift = np.concatenate([y_wed[:8_000], y_web[:8_000], y_ps[:8_000]])
    scenarios.append(
        run_controlled_scenario(
            name="4_attack_distribution_shift",
            origin_type="real_dataset",
            description="Sequential shift across attack families: Wednesday DoS -> Thursday WebAttacks (step 8,000) -> Friday PortScan (step 16,000).",
            X_stream=X_atk_shift,
            y_stream=y_atk_shift,
            drift_onset_pos=8_000,
            feature_names=feature_names,
            static_rf=static_rf,
            static_lr=static_lr,
            base_adaptive_path=base_adaptive_path,
        )
    )

    # 5. Normal Behaviour Shift (Simulated covariate shift on BENIGN flows at step 8,000)
    X_norm_pre = X_tue[:8_000].copy()
    y_norm_pre = y_tue[:8_000].copy()
    X_norm_post = X_tue[8_000:18_000].copy()
    y_norm_post = y_tue[8_000:18_000].copy()
    benign_mask = y_norm_post == 0
    # Shift first 10 scaled features of BENIGN traffic by +1.5 std to simulate new normal workload
    X_norm_post[benign_mask, :10] += 1.5
    scenarios.append(
        run_controlled_scenario(
            name="5_normal_behaviour_shift",
            origin_type="simulated_drift",
            description="Simulated normal traffic shift (+1.5 std on top 10 features for BENIGN flows at step 8,000).",
            X_stream=np.vstack([X_norm_pre, X_norm_post]),
            y_stream=np.concatenate([y_norm_pre, y_norm_post]),
            drift_onset_pos=8_000,
            feature_names=feature_names,
            static_rf=static_rf,
            static_lr=static_lr,
            base_adaptive_path=base_adaptive_path,
        )
    )

    results = {
        "random_seed": seed,
        "scenarios": scenarios,
    }

    exp_dir = Path("experiments")
    exp_dir.mkdir(parents=True, exist_ok=True)
    with (exp_dir / "phase4_results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    reports_dir = Path(cfg["dataset"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    with (reports_dir / "phase4_experimental_report.md").open("w", encoding="utf-8") as f:
        f.write(render_phase4_report_md(results))

    logger.info("Saved Phase 4 results to experiments/phase4_results.json and %s", reports_dir)
    return results


def render_phase4_report_md(results: dict[str, Any]) -> str:
    """Render Phase 4 controlled experiments summary as Markdown."""
    lines = [
        "# DriftGuard — Phase 4: Controlled Experimental Evaluation",
        "",
        f"- **Random Seed:** `{results['random_seed']}`",
        "- **Note:** Scenarios explicitly distinguish `real_dataset` observations from `simulated_drift` perturbations.",
        "",
        "## Scenario Summary (Adaptive HAT vs. Static RF)",
        "",
        "| Scenario | Origin | Samples | Adaptive F1 | Static RF F1 | Adaptive FPR | Static RF FPR | Drift Events | Delay (samples) | Recovery (samples) | Throughput (flows/s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sc in results["scenarios"]:
        ad = sc["models"]["adaptive_hat"]
        rf = sc["models"]["static_random_forest"]
        delay = str(sc["drift_detection_delay_samples"]) if sc["drift_detection_delay_samples"] is not None else "N/A"
        rec = str(sc["recovery_time_samples"]) if sc["recovery_time_samples"] is not None else "N/A"
        lines.append(
            f"| `{sc['name']}` | `{sc['origin_type']}` | {sc['total_samples']:,} | "
            f"{ad['f1_attack']:.4f} | {rf['f1_attack']:.4f} | "
            f"{ad['false_positive_rate']:.4f} | {rf['false_positive_rate']:.4f} | "
            f"{sc['drift_events_count']} | {delay} | {rec} | {sc['throughput_flows_per_sec']:.1f} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 4 controlled drift experiments.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    run_all_phase4_experiments(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
