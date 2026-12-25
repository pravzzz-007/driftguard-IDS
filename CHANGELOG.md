# Changelog

## [1.0.0] - 2026-12-24
### Added
- Phase 5 Flask + SQLite + Bootstrap 5 + Chart.js dashboard (`app/app.py`, `app/routes/api.py`, `app/database/db.py`, `app/templates/index.html`, `app/static/js/dashboard.js`, `app/static/css/style.css`).
- `src/detection/prediction.py` & `data/processed/demo_replay.csv.gz` (5,000-row compact chronological replay sample, `0.52 MB`).
- `main.py` unified CLI + Waitress WSGI server.
- `tests/test_phase5_app.py` integration tests (8/8 total tests passing).
- Production deployment artifacts: `requirements.txt`, `Procfile`, `render.yaml`, `Dockerfile`, `.gitignore`, `PRODUCTION_AUDIT.md`, `DEPLOYMENT_GUIDE.md`, `README.md`.
