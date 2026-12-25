"""Integration tests for Phase 5 Flask app, SQLite persistence, and replay API."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.app import create_app


class TestPhase5FlaskApp(unittest.TestCase):
    def test_dashboard_and_api_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_driftguard.db"
            app = create_app(db_path=db_path, load_replay=True)
            client = app.test_client()

            # Health & HTML
            r_health = client.get("/health")
            self.assertEqual(r_health.status_code, 200)
            self.assertEqual(r_health.get_json()["status"], "healthy")
            self.assertEqual(r_health.headers.get("X-Content-Type-Options"), "nosniff")

            r_idx = client.get("/")
            self.assertEqual(r_idx.status_code, 200)
            self.assertIn(b"DriftGuard", r_idx.data)

            # Overview, Timeline, Drift, Versions, Experiments
            self.assertEqual(client.get("/api/overview").status_code, 200)
            self.assertEqual(client.get("/api/timeline").status_code, 200)
            self.assertGreater(len(client.get("/api/drift-events").get_json()["events"]), 0)
            self.assertGreater(len(client.get("/api/model-versions").get_json()["versions"]), 0)
            self.assertEqual(len(client.get("/api/experiments").get_json()["scenarios"]), 5)

            # Replay step & persistence
            r_step = client.post("/api/replay/step", json={"batch_size": 25})
            self.assertEqual(r_step.status_code, 200)
            self.assertEqual(r_step.get_json()["processed"], 25)

            r_det = client.get("/api/detections?limit=25")
            self.assertEqual(len(r_det.get_json()["detections"]), 25)

            # Reset replay
            r_reset = client.post("/api/replay/reset")
            self.assertEqual(r_reset.status_code, 200)
            self.assertEqual(len(client.get("/api/detections").get_json()["detections"]), 0)

            # Figure serving & 404
            self.assertEqual(client.get("/figures/performance_over_time.png").status_code, 200)
            self.assertEqual(client.get("/nonexistent-route").status_code, 404)


if __name__ == "__main__":
    unittest.main()
