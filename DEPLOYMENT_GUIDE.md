# DriftGuard — Production Deployment Guide (Stages 2–3)

## 1. Environment Variables
| Variable | Default | Description |
|---|---|---|
| `DRIFTGUARD_ENV` | `production` | Controls Flask debug mode (`development` enables debug; keep `production` in hosting). |
| `SECRET_KEY` | Random 24-byte hex | Flask session signing key (set explicitly in production). |
| `DRIFTGUARD_DB_PATH` | `app/database/driftguard.db` | Path to SQLite database (set to `/tmp/driftguard.db` on ephemeral filesystems or a mounted volume path like `/var/data/driftguard.db` on persistent disks). |
| `PORT` | `5000` | Port bound by Gunicorn/Waitress. |

## 2. Hosting Platform Evaluation (Stage 3)

| Platform | Free Tier | RAM | Persistent Disk | Sleep/Cold Start | Suitability |
|---|---|---|---|---|---|
| **Render (Web Service)** | Yes (Free) | 512 MB | Paid add-on ($7/mo starter + disk) | Sleeps after 15 min idle | **Recommended for Free Academic Demo** (with ephemeral `/tmp/driftguard.db` caveat). |
| **Railway** | $5 trial credit | 512 MB+ | Volumes available (paid) | No sleep while credit lasts | Good alternative, but requires paid plan after trial credit expires. |
| **VPS (e.g., DigitalOcean/Hetzner)** | No ($4–6/mo) | 1–2 GB | Full local SSD | Never sleeps | Best for true 24/7 persistent SQLite & zero cold starts (requires paid subscription). |

### Recommendation
- **Recommended Option:** **Render Free Web Service** using the included [render.yaml](file:///d:/Projects/Driftguard%20IDS/render.yaml) (or [Dockerfile](file:///d:/Projects/Driftguard%20IDS/Dockerfile)).
- **Explicit Limitations on Free Tier:**
  1. **Ephemeral SQLite on Restart:** Without a paid Persistent Disk, SQLite resets to the seeded Phase 3/4 baseline state whenever the container restarts or redeploys (live replay detections are not preserved across restarts).
  2. **Cold Start Delay:** Free instances spin down after 15 minutes of inactivity (~30–50s cold start on first request).
  3. **512 MB RAM Ceiling:** Safe with `--workers 1 --threads 4` (~250–320 MB used), but concurrent heavy requests must remain single-worker.

## 3. Local Production Verification (Windows)
```powershell
python main.py --mode serve --port 5000
```
Then open `http://127.0.0.1:5000` and verify `/health` returns `200 OK`.

## 4. Cloud Deployment Steps (After Approval)
1. Push repository to GitHub (`.gitignore` excludes `TrafficLabelling/` and `.db` files).
2. Connect GitHub repo to Render using Blueprint (`render.yaml`) or Docker (`Dockerfile`).
3. Verify `/health`, `/api/overview`, `/api/replay/step`, and dashboard charts on the public URL.
