"""
Phase 2: Static Intrusion Detection System (Baseline).

Trains Logistic Regression and Random Forest models using Scikit-learn on
preprocessed CICIDS2017 traffic, evaluates with class-aware metrics, and saves
models, preprocessors, and evaluation reports for Phase 3 comparison.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

from src.data.ingestion import load_dataset_chunks
from src.data.preprocessing import FeaturePreprocessor, clean_chunk
from src.evaluation.metrics import compute_binary_metrics, compute_per_attack_detection
from src.utils.config import load_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def collect_stratified_sample(
    cfg: dict[str, Any],
    days: list[str] | None,
    max_rows: int,
    random_seed: int,
) -> tuple[pd.DataFrame, np.ndarray, pd.Series]:
    """
    Stream chunks for the specified days and build a deterministic sample up to max_rows.
    Preserves rare attack classes while subsampling abundant classes uniformly.
    """
    rng = np.random.default_rng(random_seed)
    X_parts: list[pd.DataFrame] = []
    y_bin_parts: list[np.ndarray] = []
    y_lbl_parts: list[pd.Series] = []

    # First pass: collect chunks with per-chunk cap to keep memory bounded
    per_chunk_cap = max(20_000, max_rows // 10)
    for _meta, chunk in load_dataset_chunks(cfg, days=days):
        X_df, y_bin, y_lbl = clean_chunk(chunk, cfg)
        if len(X_df) > per_chunk_cap:
            # Keep all rare attacks (< 5000 in chunk), subsample BENIGN / huge attacks
            keep_indices: list[np.ndarray] = []
            for lbl, grp_idx in y_lbl.groupby(y_lbl).groups.items():
                idx_arr = np.asarray(list(grp_idx), dtype=np.int64)
                # Map DataFrame index to positional index
                pos_arr = X_df.index.get_indexer(idx_arr)
                if len(pos_arr) > 5000:
                    take = max(1000, int(len(pos_arr) * (per_chunk_cap / len(X_df))))
                    take = min(take, len(pos_arr))
                    pos_arr = rng.choice(pos_arr, size=take, replace=False)
                keep_indices.append(pos_arr)
            sel = np.sort(np.concatenate(keep_indices))
            X_df = X_df.iloc[sel].reset_index(drop=True)
            y_bin = y_bin[sel]
            y_lbl = y_lbl.iloc[sel].reset_index(drop=True)
        else:
            X_df = X_df.reset_index(drop=True)
            y_lbl = y_lbl.reset_index(drop=True)

        X_parts.append(X_df)
        y_bin_parts.append(y_bin)
        y_lbl_parts.append(y_lbl)

    X_all = pd.concat(X_parts, ignore_index=True)
    y_bin_all = np.concatenate(y_bin_parts)
    y_lbl_all = pd.concat(y_lbl_parts, ignore_index=True)

    # Final cap if total exceeds max_rows
    if len(X_all) > max_rows:
        keep_indices = []
        ratio = max_rows / len(X_all)
        for lbl, grp_idx in y_lbl_all.groupby(y_lbl_all).groups.items():
            pos_arr = np.asarray(list(grp_idx), dtype=np.int64)
            if len(pos_arr) <= 2000:
                keep_indices.append(pos_arr)
            else:
                take = max(2000, int(len(pos_arr) * ratio))
                take = min(take, len(pos_arr))
                keep_indices.append(rng.choice(pos_arr, size=take, replace=False))
        sel = np.sort(np.concatenate(keep_indices))
        X_all = X_all.iloc[sel].reset_index(drop=True)
        y_bin_all = y_bin_all[sel]
        y_lbl_all = y_lbl_all.iloc[sel].reset_index(drop=True)

    return X_all, y_bin_all, y_lbl_all


def build_models(random_seed: int) -> dict[str, Any]:
    """Instantiate baseline Scikit-learn models."""
    return {
        "logistic_regression": LogisticRegression(
            max_iter=500,
            class_weight="balanced",
            solver="lbfgs",
            random_state=random_seed,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=20,
            class_weight="balanced",
            n_jobs=-1,
            random_state=random_seed,
        ),
    }


def evaluate_models_in_memory(
    models: dict[str, Any],
    X_test: np.ndarray,
    y_test_bin: np.ndarray,
    y_test_lbl: pd.Series,
) -> dict[str, Any]:
    """Evaluate fitted models on an in-memory test array."""
    results: dict[str, Any] = {}
    for name, model in models.items():
        t0 = time.perf_counter()
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None
        elapsed = time.perf_counter() - t0

        metrics = compute_binary_metrics(y_test_bin, y_pred, y_prob)
        metrics["inference_seconds"] = round(elapsed, 3)
        metrics["per_attack_detection"] = compute_per_attack_detection(y_test_lbl, y_pred)
        results[name] = metrics
    return results


def evaluate_models_streaming(
    models: dict[str, Any],
    preprocessor: FeaturePreprocessor,
    cfg: dict[str, Any],
    days: list[str],
) -> dict[str, Any]:
    """Evaluate fitted models across all rows of specified days in chunks."""
    y_true_all: list[np.ndarray] = []
    y_lbl_all: list[pd.Series] = []
    preds: dict[str, list[np.ndarray]] = {name: [] for name in models}
    probs: dict[str, list[np.ndarray]] = {name: [] for name in models}
    inf_time: dict[str, float] = {name: 0.0 for name in models}

    for _meta, chunk in load_dataset_chunks(cfg, days=days):
        X_df, y_bin, y_lbl = clean_chunk(chunk, cfg)
        X_proc = preprocessor.transform(X_df)
        y_true_all.append(y_bin)
        y_lbl_all.append(y_lbl.reset_index(drop=True))

        for name, model in models.items():
            t0 = time.perf_counter()
            preds[name].append(model.predict(X_proc).astype(np.int8))
            if hasattr(model, "predict_proba"):
                probs[name].append(model.predict_proba(X_proc)[:, 1].astype(np.float32))
            inf_time[name] += time.perf_counter() - t0

    y_true_cat = np.concatenate(y_true_all)
    y_lbl_cat = pd.concat(y_lbl_all, ignore_index=True)

    results: dict[str, Any] = {}
    for name in models:
        y_pred_cat = np.concatenate(preds[name])
        y_prob_cat = np.concatenate(probs[name]) if probs[name] else None
        metrics = compute_binary_metrics(y_true_cat, y_pred_cat, y_prob_cat)
        metrics["inference_seconds"] = round(inf_time[name], 3)
        metrics["per_attack_detection"] = compute_per_attack_detection(y_lbl_cat, y_pred_cat)
        results[name] = metrics
    return results


def render_static_report_md(report: dict[str, Any]) -> str:
    """Render Phase 2 static baseline report as Markdown."""
    lines = [
        "# DriftGuard — Phase 2: Static IDS Baseline Report",
        "",
        f"- **Selected Features ({len(report['selected_features'])}):** `{', '.join(report['selected_features'][:10])}` ... (see JSON for full list)",
        "",
        "## 1. Stratified 80/20 Holdout (In-Distribution Static Capacity)",
        "",
        "| Model | Accuracy | Precision | Recall | F1 (Attack) | F1 (Macro) | FPR | Specificity | ROC-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, m in report["stratified_holdout"]["models"].items():
        auc = f"{m['roc_auc']:.4f}" if m["roc_auc"] is not None else "N/A"
        lines.append(
            f"| `{name}` | {m['accuracy']:.4f} | {m['precision_attack']:.4f} | "
            f"{m['recall_attack']:.4f} | {m['f1_attack']:.4f} | {m['f1_macro']:.4f} | "
            f"{m['false_positive_rate']:.4f} | {m['specificity']:.4f} | {auc} |"
        )

    lines.extend([
        "",
        "## 2. Temporal Holdout (Train: Mon–Wed, Test: Full Thu–Fri Stream)",
        "_Evaluated on all valid Thursday & Friday flows to measure static performance under real concept drift._",
        "",
        "| Model | Accuracy | Precision | Recall | F1 (Attack) | F1 (Macro) | FPR | Specificity | ROC-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for name, m in report["temporal_holdout"]["models"].items():
        auc = f"{m['roc_auc']:.4f}" if m["roc_auc"] is not None else "N/A"
        lines.append(
            f"| `{name}` | {m['accuracy']:.4f} | {m['precision_attack']:.4f} | "
            f"{m['recall_attack']:.4f} | {m['f1_attack']:.4f} | {m['f1_macro']:.4f} | "
            f"{m['false_positive_rate']:.4f} | {m['specificity']:.4f} | {auc} |"
        )

    lines.extend([
        "",
        "### Temporal Holdout — Per-Attack Detection Rate (Random Forest)",
        "",
        "| Traffic Label | Total Flows | Predicted Attack | Detection Rate / Specificity |",
        "|---|---:|---:|---:|",
    ])
    rf_breakdown = report["temporal_holdout"]["models"]["random_forest"]["per_attack_detection"]
    for lbl, stats in rf_breakdown.items():
        rate = stats.get("detection_rate", stats.get("specificity", 0.0))
        lines.append(f"| `{lbl}` | {stats['total']:,} | {stats['predicted_attack']:,} | {rate:.4f} |")

    return "\n".join(lines) + "\n"


def run_static_pipeline(cfg: dict[str, Any]) -> dict[str, Any]:
    """Execute both Stratified 80/20 and Temporal Mon-Wed -> Thu-Fri static baselines."""
    seed = int(cfg["project"]["random_seed"])
    static_cfg = cfg["static_ids"]
    models_dir = Path(static_cfg["models_dir"])
    models_dir.mkdir(parents=True, exist_ok=True)
    cap = int(static_cfg.get("train_sample_cap", 350_000))
    top_k = int(static_cfg.get("top_k_features", 40))

    # --- 1. Stratified 80/20 Benchmark ---
    logger.info("Building stratified sample across all days (cap=%d)...", cap)
    X_all, y_bin_all, y_lbl_all = collect_stratified_sample(
        cfg, days=None, max_rows=cap, random_seed=seed
    )
    X_tr_df, X_te_df, y_tr_bin, y_te_bin, _y_tr_lbl, y_te_lbl = train_test_split(
        X_all, y_bin_all, y_lbl_all,
        test_size=0.20,
        stratify=y_bin_all,
        random_state=seed,
    )
    strat_prep = FeaturePreprocessor(top_k=top_k, random_seed=seed)
    X_tr_proc = strat_prep.fit_transform(X_tr_df, y_tr_bin)
    X_te_proc = strat_prep.transform(X_te_df)

    strat_models = build_models(seed)
    for name, model in strat_models.items():
        logger.info("Training stratified %s on %d rows...", name, len(X_tr_proc))
        model.fit(X_tr_proc, y_tr_bin)
    strat_eval = evaluate_models_in_memory(strat_models, X_te_proc, y_te_bin, y_te_lbl)

    # --- 2. Temporal Holdout (Mon-Wed -> Full Thu-Fri) ---
    train_days = static_cfg["temporal_train_days"]
    test_days = static_cfg["temporal_test_days"]
    logger.info("Collecting temporal training sample from %s (cap=%d)...", train_days, cap)
    X_temp_df, y_temp_bin, _y_temp_lbl = collect_stratified_sample(
        cfg, days=train_days, max_rows=cap, random_seed=seed
    )
    temp_prep = FeaturePreprocessor(top_k=top_k, random_seed=seed)
    X_temp_proc = temp_prep.fit_transform(X_temp_df, y_temp_bin)

    temp_models = build_models(seed)
    for name, model in temp_models.items():
        logger.info("Training temporal %s on %d rows (%s)...", name, len(X_temp_proc), train_days)
        model.fit(X_temp_proc, y_temp_bin)
        joblib.dump(model, models_dir / f"{name}.joblib")
    temp_prep.save(models_dir / "preprocessor.joblib")

    logger.info("Evaluating temporal models on full %s stream...", test_days)
    temp_eval = evaluate_models_streaming(temp_models, temp_prep, cfg, days=test_days)

    report = {
        "random_seed": seed,
        "top_k_features": top_k,
        "selected_features": temp_prep.selected_features_,
        "stratified_holdout": {
            "train_rows": int(len(X_tr_proc)),
            "test_rows": int(len(X_te_proc)),
            "models": strat_eval,
        },
        "temporal_holdout": {
            "train_days": train_days,
            "test_days": test_days,
            "train_rows": int(len(X_temp_proc)),
            "models": temp_eval,
        },
    }

    reports_dir = Path(cfg["dataset"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    with (reports_dir / "static_baseline_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    with (reports_dir / "static_baseline_report.md").open("w", encoding="utf-8") as f:
        f.write(render_static_report_md(report))

    logger.info("Saved static models to %s and reports to %s", models_dir, reports_dir)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Train and evaluate Phase 2 Static IDS.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    run_static_pipeline(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
