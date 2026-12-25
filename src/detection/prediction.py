"""
Prediction and simulated replay service for DriftGuard.

Loads frozen Phase 2 static models/preprocessor and Phase 3 adaptive model,
supports prequential replay (Predict -> Evaluate -> Learn) on a compact
chronological demo replay sample without requiring the 1.2 GB raw CSVs.
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.data.preprocessing import FeaturePreprocessor, clean_chunk
from src.data.stream import iter_chronological_stream
from src.detection.adaptive_ids import row_to_dict
from src.drift.drift_monitor import DriftMonitor
from src.utils.config import load_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def build_demo_replay_sample(
    cfg: dict[str, Any],
    output_path: Path = Path("data/processed/demo_replay.csv.gz"),
    per_file_rows: int = 1000,
) -> Path:
    """
    Create a compact chronological demo replay CSV.gz (~5,000 rows) from Thu-Fri
    raw files so the web dashboard can replay real CICIDS2017 traffic in production
    without bundling 1.2 GB of raw CSVs.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    test_days = cfg["static_ids"]["temporal_test_days"]
    ts_col = cfg["columns"]["timestamp_column"]

    frames: list[pd.DataFrame] = []
    # Collect balanced chronological slices per file
    raw_dir = Path(cfg["dataset"]["raw_dir"])
    for meta in cfg["dataset"]["chronological_files"]:
        if meta["day"] not in test_days:
            continue
        file_path = raw_dir / meta["name"]
        if not file_path.exists():
            continue
        df = pd.read_csv(file_path, encoding=meta["encoding"], low_memory=False)
        df.columns = [c.strip() for c in df.columns]
        df = df.dropna(subset=["Label"])
        # Take evenly spaced chronological rows
        step = max(1, len(df) // per_file_rows)
        sample = df.iloc[::step].head(per_file_rows).copy()
        sample["_source_file"] = meta["name"]
        frames.append(sample)

    if not frames:
        raise RuntimeError("No Thursday-Friday data found to build demo_replay.csv.gz")

    combined = pd.concat(frames, ignore_index=True)
    if ts_col in combined.columns:
        combined[ts_col] = combined[ts_col].astype(str)
    combined.to_csv(output_path, index=False, compression="gzip")
    logger.info("Built demo replay sample (%d rows) at %s", len(combined), output_path)
    return output_path


class DriftGuardPredictor:
    """Serves Static RF, Static LR, and Adaptive HAT predictions with drift monitoring."""

    def __init__(self, config_path: str | Path = "config.yaml") -> None:
        self.cfg = load_config(config_path)
        static_dir = Path(self.cfg["static_ids"]["models_dir"])
        versions_dir = Path(self.cfg["adaptive_ids"]["versions_dir"])
        adaptive_dir = Path(self.cfg["adaptive_ids"]["models_dir"])

        self.preprocessor: FeaturePreprocessor = FeaturePreprocessor.load(
            static_dir / "preprocessor.joblib"
        )
        self.static_rf = joblib.load(static_dir / "random_forest.joblib")
        self.static_lr = joblib.load(static_dir / "logistic_regression.joblib")

        # Start replay from v1 (Mon-Wed warmup) if available, else final adaptive model
        v1_path = versions_dir / "adaptive_v1.pkl"
        adap_path = v1_path if v1_path.exists() else (adaptive_dir / "adaptive_hat.pkl")
        with adap_path.open("rb") as f:
            self.adaptive_model = pickle.load(f)

        self.feature_names = self.preprocessor.selected_features_
        self.drift_monitor = DriftMonitor(
            adwin_delta=0.002,
            ph_threshold=50.0,
            window_size=200,
            cooldown_samples=200,
        )
        self.replay_df: pd.DataFrame | None = None
        self.cursor: int = 0
        self.current_version: int = 1

    def load_replay_data(self, replay_path: Path = Path("data/processed/demo_replay.csv.gz")) -> int:
        """Load compact demo replay dataset into memory (~2 MB)."""
        if not replay_path.exists():
            build_demo_replay_sample(self.cfg, replay_path)
        self.replay_df = pd.read_csv(replay_path, compression="gzip", low_memory=False)
        self.replay_df.columns = [c.strip() for c in self.replay_df.columns]
        return len(self.replay_df)

    def reset_replay(self) -> None:
        """Reset replay cursor and restore initial v1 adaptive model."""
        self.cursor = 0
        self.current_version = 1
        versions_dir = Path(self.cfg["adaptive_ids"]["versions_dir"])
        v1_path = versions_dir / "adaptive_v1.pkl"
        if v1_path.exists():
            with v1_path.open("rb") as f:
                self.adaptive_model = pickle.load(f)
        self.drift_monitor = DriftMonitor(
            adwin_delta=0.002,
            ph_threshold=50.0,
            window_size=200,
            cooldown_samples=200,
        )

    def step_replay(self, batch_size: int = 50) -> dict[str, Any]:
        """
        Replay the next `batch_size` chronological flows using Predict -> Evaluate -> Learn.
        """
        if self.replay_df is None:
            self.load_replay_data()
        assert self.replay_df is not None

        total_rows = len(self.replay_df)
        if self.cursor >= total_rows:
            self.cursor = 0  # Wrap around for continuous demo replay

        end_idx = min(self.cursor + batch_size, total_rows)
        batch = self.replay_df.iloc[self.cursor:end_idx].copy()
        source_files = (
            batch["_source_file"].tolist()
            if "_source_file" in batch.columns
            else ["demo_replay.csv.gz"] * len(batch)
        )
        timestamps = (
            batch["Timestamp"].astype(str).tolist()
            if "Timestamp" in batch.columns
            else [f"step_{self.cursor + i}" for i in range(len(batch))]
        )
        src_ips = batch["Source IP"].astype(str).tolist() if "Source IP" in batch.columns else ["N/A"] * len(batch)
        dst_ips = batch["Destination IP"].astype(str).tolist() if "Destination IP" in batch.columns else ["N/A"] * len(batch)
        dst_ports = batch["Destination Port"].astype(str).tolist() if "Destination Port" in batch.columns else ["0"] * len(batch)

        X_df, y_bin, y_lbl = clean_chunk(batch, self.cfg)
        X_proc = self.preprocessor.transform(X_df)

        rf_preds = self.static_rf.predict(X_proc).astype(int)
        rf_probs = self.static_rf.predict_proba(X_proc)[:, 1].astype(float)

        detections: list[dict[str, Any]] = []
        new_drifts: list[dict[str, Any]] = []

        for i in range(len(X_proc)):
            pos = self.cursor + i
            x_dict = row_to_dict(X_proc[i], self.feature_names)
            y_true = int(y_bin[i])
            lbl_str = str(y_lbl.iloc[i])

            # 1. Predict
            proba = self.adaptive_model.predict_proba_one(x_dict)
            adap_prob = float(proba.get(1, 0.0)) if proba else 0.0
            adap_pred = 1 if adap_prob >= 0.5 else 0

            # 2. Evaluate & Monitor Drift
            err = 1 if adap_pred != y_true else 0
            triggered = self.drift_monitor.update(
                error=err,
                position=pos,
                timestamp=timestamps[i],
                file_name=source_files[i],
            )
            for ev in triggered:
                self.current_version += 1
                new_drifts.append({
                    "position": ev.position,
                    "timestamp": ev.timestamp,
                    "detector": ev.detector,
                    "file_name": ev.file_name,
                    "pre_drift_error_rate": ev.pre_drift_error_rate,
                    "new_version": f"v{self.current_version}",
                })

            # 3. Learn
            w = 3.0 if y_true == 1 else 1.0
            self.adaptive_model.learn_one(x_dict, y_true, w=w)

            detections.append({
                "position": pos,
                "timestamp": timestamps[i],
                "source_file": source_files[i],
                "src_ip": src_ips[i],
                "dst_ip": dst_ips[i],
                "dst_port": dst_ports[i],
                "true_label": lbl_str,
                "true_binary": y_true,
                "adaptive_pred": adap_pred,
                "adaptive_prob": round(adap_prob, 4),
                "static_rf_pred": int(rf_preds[i]),
                "static_rf_prob": round(float(rf_probs[i]), 4),
            })

        self.cursor = end_idx
        return {
            "processed": len(detections),
            "cursor": self.cursor,
            "total_replay_rows": total_rows,
            "current_version": f"v{self.current_version}",
            "detections": detections,
            "new_drifts": new_drifts,
        }
