"""
REST API and Dashboard routes for DriftGuard.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from flask import Blueprint, current_app, jsonify, render_template, request, send_from_directory

from app.database.db import clear_replay_records, get_connection, insert_replay_batch

bp = Blueprint("driftguard", __name__)
_replay_lock = threading.Lock()


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@bp.route("/")
def index() -> str:
    return render_template("index.html")


@bp.route("/health")
def health() -> tuple[Any, int]:
    db_path = current_app.config["DB_PATH"]
    predictor = current_app.config.get("PREDICTOR")
    db_ok = False
    try:
        conn = get_connection(db_path)
        conn.execute("SELECT 1").fetchone()
        conn.close()
        db_ok = True
    except Exception:
        db_ok = False

    models_ok = predictor is not None
    status = "healthy" if (db_ok and models_ok) else "degraded"
    return jsonify({
        "status": status,
        "database_ok": db_ok,
        "models_loaded": models_ok,
        "mode": "simulated_dataset_replay",
    }), (200 if status == "healthy" else 503)


@bp.route("/api/overview")
def api_overview() -> Any:
    db_path = current_app.config["DB_PATH"]
    predictor = current_app.config["PREDICTOR"]
    p3 = _load_json(Path("data/reports/phase3_comparison_report.json"))

    conn = get_connection(db_path)
    try:
        drift_total = conn.execute("SELECT COUNT(*) FROM drift_events").fetchone()[0]
        version_total = conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0]
        det_total = conn.execute("SELECT COUNT(*) FROM detections").fetchone()[0]
        det_attacks = conn.execute("SELECT COUNT(*) FROM detections WHERE true_binary = 1").fetchone()[0]
        adap_tp = conn.execute("SELECT COUNT(*) FROM detections WHERE true_binary = 1 AND adaptive_pred = 1").fetchone()[0]
        rf_tp = conn.execute("SELECT COUNT(*) FROM detections WHERE true_binary = 1 AND static_rf_pred = 1").fetchone()[0]
    finally:
        conn.close()

    # Build attack category distribution from Phase 3 real stream
    p3_models = p3.get("models", {})
    adap_bd = p3_models.get("adaptive_hat", {}).get("per_attack_detection", {})
    attack_dist = [
        {
            "label": lbl,
            "total": stats["total"],
            "adaptive_rate": round(stats.get("detection_rate", stats.get("specificity", 0.0)), 4),
        }
        for lbl, stats in adap_bd.items()
    ]

    return jsonify({
        "simulation_notice": "Simulated CICIDS2017 chronological dataset replay (not live NIC packet capture).",
        "phase3_summary": {
            "stream_rows": p3.get("stream_config", {}).get("stream_rows", 0),
            "throughput_flows_per_sec": p3.get("stream_config", {}).get("throughput_flows_per_sec", 0),
            "adaptive_hat": {
                k: v for k, v in p3_models.get("adaptive_hat", {}).items()
                if k != "per_attack_detection"
            },
            "static_random_forest": {
                k: v for k, v in p3_models.get("static_random_forest", {}).items()
                if k != "per_attack_detection"
            },
            "static_logistic_regression": {
                k: v for k, v in p3_models.get("static_logistic_regression", {}).items()
                if k != "per_attack_detection"
            },
        },
        "attack_distribution": attack_dist,
        "live_replay": {
            "cursor": predictor.cursor,
            "total_replay_rows": len(predictor.replay_df) if predictor.replay_df is not None else 0,
            "current_version": f"v{predictor.current_version}",
            "detections_logged": det_total,
            "attacks_replayed": det_attacks,
            "adaptive_attacks_caught": adap_tp,
            "static_rf_attacks_caught": rf_tp,
        },
        "drift_events_total": drift_total,
        "model_versions_total": version_total,
    })


@bp.route("/api/timeline")
def api_timeline() -> Any:
    p3 = _load_json(Path("data/reports/phase3_comparison_report.json"))
    return jsonify({
        "timeline": p3.get("timeline", []),
        "drift_events": p3.get("drift_events", []),
    })


@bp.route("/api/drift-events")
def api_drift_events() -> Any:
    db_path = current_app.config["DB_PATH"]
    limit = min(int(request.args.get("limit", 100)), 500)
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM drift_events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    finally:
        conn.close()
    return jsonify({"events": [dict(r) for r in rows]})


@bp.route("/api/model-versions")
def api_model_versions() -> Any:
    db_path = current_app.config["DB_PATH"]
    limit = min(int(request.args.get("limit", 100)), 500)
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM model_versions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    finally:
        conn.close()
    return jsonify({"versions": [dict(r) for r in rows]})


@bp.route("/api/detections")
def api_detections() -> Any:
    db_path = current_app.config["DB_PATH"]
    limit = min(int(request.args.get("limit", 50)), 200)
    filter_type = request.args.get("filter", "all")
    conn = get_connection(db_path)
    try:
        if filter_type == "attack":
            rows = conn.execute(
                "SELECT * FROM detections WHERE true_binary = 1 ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        elif filter_type == "benign":
            rows = conn.execute(
                "SELECT * FROM detections WHERE true_binary = 0 ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM detections ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
    finally:
        conn.close()
    return jsonify({"detections": [dict(r) for r in rows]})


@bp.route("/api/experiments")
def api_experiments() -> Any:
    p4 = _load_json(Path("experiments/phase4_results.json"))
    scenarios = [
        {k: v for k, v in sc.items() if k not in ("rolling_curve", "drift_events")}
        for sc in p4.get("scenarios", [])
    ]
    return jsonify({"scenarios": scenarios})


@bp.route("/api/replay/step", methods=["POST"])
def api_replay_step() -> Any:
    payload = request.get_json(silent=True) or {}
    batch_size = max(1, min(int(payload.get("batch_size", 50)), 250))
    predictor = current_app.config["PREDICTOR"]
    db_path = current_app.config["DB_PATH"]

    with _replay_lock:
        result = predictor.step_replay(batch_size=batch_size)
        insert_replay_batch(db_path, result["detections"], result["new_drifts"])

    return jsonify(result)


@bp.route("/api/replay/reset", methods=["POST"])
def api_replay_reset() -> Any:
    predictor = current_app.config["PREDICTOR"]
    db_path = current_app.config["DB_PATH"]
    with _replay_lock:
        predictor.reset_replay()
        clear_replay_records(db_path)
    return jsonify({"status": "reset", "cursor": 0, "current_version": "v1"})


@bp.route("/figures/<path:filename>")
def serve_figure(filename: str) -> Any:
    fig_dir = Path("experiments/figures").resolve()
    return send_from_directory(fig_dir, filename)
