"""
SQLite persistence layer for DriftGuard.

Stores drift events, model version history, detection logs, and replay state.
Seeds initial research records idempotently from Phase 3/4 artifacts.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Return a SQLite connection with row_factory enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path) -> None:
    """Create DriftGuard SQLite tables if they do not exist."""
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS drift_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                position INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                detector TEXT NOT NULL,
                file_name TEXT NOT NULL,
                pre_drift_error_rate REAL NOT NULL,
                post_drift_error_rate REAL,
                recovery_samples INTEGER,
                source TEXT NOT NULL DEFAULT 'phase3_baseline'
            );

            CREATE TABLE IF NOT EXISTS model_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                version TEXT NOT NULL,
                position INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                file_name TEXT NOT NULL,
                trigger TEXT NOT NULL,
                accuracy REAL,
                f1_attack REAL,
                recall_attack REAL,
                source TEXT NOT NULL DEFAULT 'phase3_baseline'
            );

            CREATE TABLE IF NOT EXISTS detections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                position INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                source_file TEXT NOT NULL,
                src_ip TEXT,
                dst_ip TEXT,
                dst_port TEXT,
                true_label TEXT NOT NULL,
                true_binary INTEGER NOT NULL,
                adaptive_pred INTEGER NOT NULL,
                adaptive_prob REAL NOT NULL,
                static_rf_pred INTEGER NOT NULL,
                static_rf_prob REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def seed_from_reports(
    db_path: str | Path,
    phase3_path: Path = Path("data/reports/phase3_comparison_report.json"),
    versions_path: Path = Path("models/versions/version_history.json"),
) -> None:
    """Seed drift_events and model_versions once if tables are empty."""
    conn = get_connection(db_path)
    try:
        ev_count = conn.execute("SELECT COUNT(*) FROM drift_events").fetchone()[0]
        if ev_count == 0 and phase3_path.exists():
            data = json.loads(phase3_path.read_text(encoding="utf-8"))
            rows = [
                (
                    ev["position"],
                    ev["timestamp"],
                    ev["detector"],
                    ev["file_name"],
                    ev["pre_drift_error_rate"],
                    ev.get("post_drift_error_rate"),
                    ev.get("recovery_samples"),
                    "phase3_baseline",
                )
                for ev in data.get("drift_events", [])
            ]
            conn.executemany(
                """
                INSERT INTO drift_events
                (position, timestamp, detector, file_name, pre_drift_error_rate, post_drift_error_rate, recovery_samples, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        ver_count = conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0]
        if ver_count == 0 and versions_path.exists():
            versions = json.loads(versions_path.read_text(encoding="utf-8"))
            rows = [
                (
                    v["version"],
                    v["position"],
                    v["timestamp"],
                    v["file_name"],
                    v["trigger"],
                    v.get("rolling_metrics", {}).get("accuracy"),
                    v.get("rolling_metrics", {}).get("f1_attack"),
                    v.get("rolling_metrics", {}).get("recall_attack"),
                    "phase3_baseline",
                )
                for v in versions
            ]
            conn.executemany(
                """
                INSERT INTO model_versions
                (version, position, timestamp, file_name, trigger, accuracy, f1_attack, recall_attack, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        conn.commit()
    finally:
        conn.close()


def insert_replay_batch(
    db_path: str | Path,
    detections: list[dict[str, Any]],
    new_drifts: list[dict[str, Any]],
) -> None:
    """Persist a batch of replayed detections and any triggered drift/version events."""
    conn = get_connection(db_path)
    try:
        conn.executemany(
            """
            INSERT INTO detections
            (position, timestamp, source_file, src_ip, dst_ip, dst_port, true_label, true_binary,
             adaptive_pred, adaptive_prob, static_rf_pred, static_rf_prob)
            VALUES (:position, :timestamp, :source_file, :src_ip, :dst_ip, :dst_port, :true_label, :true_binary,
                    :adaptive_pred, :adaptive_prob, :static_rf_pred, :static_rf_prob)
            """,
            detections,
        )
        for ev in new_drifts:
            conn.execute(
                """
                INSERT INTO drift_events
                (position, timestamp, detector, file_name, pre_drift_error_rate, source)
                VALUES (?, ?, ?, ?, ?, 'live_replay')
                """,
                (ev["position"], ev["timestamp"], ev["detector"], ev["file_name"], ev["pre_drift_error_rate"]),
            )
            conn.execute(
                """
                INSERT INTO model_versions
                (version, position, timestamp, file_name, trigger, source)
                VALUES (?, ?, ?, ?, ?, 'live_replay')
                """,
                (ev["new_version"], ev["position"], ev["timestamp"], ev["file_name"], f"drift_detected ({ev['detector']})"),
            )
        conn.commit()
    finally:
        conn.close()


def clear_replay_records(db_path: str | Path) -> None:
    """Clear live_replay detections/drifts/versions while keeping baseline research records."""
    conn = get_connection(db_path)
    try:
        conn.execute("DELETE FROM detections")
        conn.execute("DELETE FROM drift_events WHERE source = 'live_replay'")
        conn.execute("DELETE FROM model_versions WHERE source = 'live_replay'")
        conn.commit()
    finally:
        conn.close()
