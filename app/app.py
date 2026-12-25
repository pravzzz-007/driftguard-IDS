"""
Flask Application Factory for DriftGuard.
"""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify

from app.database.db import init_db, seed_from_reports
from app.routes.api import bp
from src.detection.prediction import DriftGuardPredictor
from src.utils.logger import get_logger

logger = get_logger(__name__)


def create_app(
    db_path: str | Path | None = None,
    config_path: str | Path = "config.yaml",
    load_replay: bool = True,
) -> Flask:
    """Create and configure the DriftGuard Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    env = os.environ.get("DRIFTGUARD_ENV", "production")
    app.config["ENV"] = env
    app.config["DEBUG"] = env == "development"
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", os.urandom(24).hex())

    resolved_db = Path(db_path or os.environ.get("DRIFTGUARD_DB_PATH", "app/database/driftguard.db"))
    app.config["DB_PATH"] = resolved_db

    init_db(resolved_db)
    seed_from_reports(resolved_db)

    predictor = DriftGuardPredictor(config_path=config_path)
    if load_replay:
        rows = predictor.load_replay_data()
        logger.info("Loaded compact demo replay dataset (%d rows).", rows)
    app.config["PREDICTOR"] = predictor

    app.register_blueprint(bp)

    @app.after_request
    def add_security_headers(response):  # type: ignore[no-untyped-def]
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.errorhandler(404)
    def not_found(_err):  # type: ignore[no-untyped-def]
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(500)
    def internal_error(_err):  # type: ignore[no-untyped-def]
        return jsonify({"error": "Internal server error"}), 500

    return app


# WSGI entrypoint for Gunicorn / Waitress
app = create_app()
