# DriftGuard — Deployment Status (Stage 6)

- **Status:** **LIVE & VERIFIED**
- **Public URL:** https://driftguard-ids.onrender.com
- **Hosting Platform:** Render (Free Web Service via `render.yaml` Blueprint)
- **Runtime:** Python `3.13.2`, Gunicorn (`--workers 1 --threads 4 --timeout 120`)
- **Database:** SQLite at `/tmp/driftguard.db` (auto-seeded from Phase 3/4 reports on startup)

## Deployment Architecture
- **Frontend:** Bootstrap 5 + Chart.js (`app/templates/index.html`, `app/static/js/dashboard.js`)
- **Backend:** Flask (`app/app.py`, `app/routes/api.py`) + SQLite (`app/database/db.py`)
- **ML & Drift Engine:** `FeaturePreprocessor` + Phase 2 Static RF & LR (`models/static/`) + Phase 3 Adaptive HAT (`models/versions/adaptive_v1.pkl`) + ADWIN & Page-Hinkley (`src/drift/`)
- **Demo Stream:** Compact chronological CICIDS2017 Thu–Fri sample (`data/processed/demo_replay.csv.gz`, 5,000 rows, `0.52 MB`)

## Known Limitations (Render Free Tier)
1. **Ephemeral SQLite on Restart:** `/tmp/driftguard.db` resets to the seeded Phase 3/4 baseline whenever the container sleeps, restarts, or redeploys (live replay rows are not persisted across container restarts).
2. **Cold Starts:** Free instances spin down after 15 minutes of inactivity (~30–50s wake-up delay on first request).
3. **Single-Worker Concurrency:** Configured with `--workers 1 --threads 4` to stay within 512 MB RAM and keep the in-memory River model + replay cursor consistent.
4. **Simulation Scope:** Replay operates strictly on chronological CICIDS2017 dataset records, not live NIC packet capture.

## Maintenance & Redeployment
Push updates to the `main` branch on GitHub:
```powershell
git add .
git commit -m "Update DriftGuard"
git push origin main
```
Render automatically rebuilds and redeploys from `render.yaml`.
