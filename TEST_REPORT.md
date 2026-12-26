# DriftGuard — Test & Verification Report (Stage 5 & Stage 6)

**Verification Date:** 2026-12-26  
**Public URL Tested:** `https://driftguard-ids.onrender.com`

## 1. Local Automated Test Suite (`unittest`)
Command: `python -m unittest discover -s tests -v`  
Result: **8 / 8 tests passed (`3.439s`)**

- `tests/test_phase2_static.py` (3 tests): `clean_chunk` leakage/inf removal, `FeaturePreprocessor` fit/transform/roundtrip, binary & per-attack metrics.
- `tests/test_phase3_adaptive.py` (3 tests): 12h CICIDS2017 timestamp correction, `DriftMonitor` abrupt shift detection, River prequential step.
- `tests/test_phase4_eval.py` (1 test): Controlled scenario runner & 6-figure generation.
- `tests/test_phase5_app.py` (1 test): Flask endpoints, SQLite seeding, replay step/reset, PNG serving, 404 handling.

## 2. Live Public Production Verification (`https://driftguard-ids.onrender.com`)

| Check | Endpoint | Expected | Observed Result | Status |
|---|---|---|---|---|
| Health Check | `GET /health` | `200` healthy | `200` (`database_ok: True`, `models_loaded: True`, `mode: simulated_dataset_replay`) | **PASS** |
| Dashboard HTML | `GET /` | `200` HTML | `200` (`DriftGuard` rendered) | **PASS** |
| Overview & KPIs | `GET /api/overview` | `200` JSON | `200` (`AdapF1: 0.8028`, `Drifts: 81`, `Versions: 82`) | **PASS** |
| Timeline Data | `GET /api/timeline` | `200` JSON | `200` (`116` rolling checkpoints) | **PASS** |
| Drift Events | `GET /api/drift-events?limit=10` | `200` JSON | `200` (`10` events returned) | **PASS** |
| Model Versions | `GET /api/model-versions?limit=10` | `200` JSON | `200` (`10` versions returned) | **PASS** |
| Phase 4 Experiments | `GET /api/experiments` | `200` JSON | `200` (`5` controlled scenarios) | **PASS** |
| Figure Serving | `GET /figures/performance_over_time.png` | `200` PNG | `200` (`130,468` bytes) | **PASS** |
| Traffic Replay (3x50) | `POST /api/replay/step` | `200` JSON | `200` (`50` flows/batch, cursor advanced) | **PASS** |
| DB Persistence & Filters | `GET /api/detections` | `200` JSON | `200` (`50` all, `10` attack filter, `50` benign filter) | **PASS** |
| Error Handling | `GET /nonexistent-route` | `404` JSON | `404` (`{'error': 'Resource not found'}`) | **PASS** |
| Replay Reset | `POST /api/replay/reset` | `200` JSON | `200` (`cursor: 0, current_version: v1`) | **PASS** |
