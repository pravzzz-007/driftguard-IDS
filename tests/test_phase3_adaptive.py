"""Unit tests for Phase 3 chronological stream, drift detectors, and adaptive IDS."""

from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from src.data.stream import parse_cicids_timestamps
from src.detection.adaptive_ids import build_adaptive_model, row_to_dict
from src.drift.drift_monitor import DriftMonitor


class TestPhase3Adaptive(unittest.TestCase):
    def test_parse_cicids_timestamps_fixes_afternoon_hours(self) -> None:
        raw = pd.Series([
            "06/07/2017 09:00",
            "06/07/2017 12:30",
            "06/07/2017 01:15",
            "06/07/2017 05:00",
        ])
        parsed = parse_cicids_timestamps(raw)
        self.assertTrue(parsed.is_monotonic_increasing)
        self.assertEqual(parsed.iloc[2].hour, 13)
        self.assertEqual(parsed.iloc[3].hour, 17)

    def test_drift_monitor_detects_abrupt_error_shift(self) -> None:
        rng = np.random.default_rng(42)
        monitor = DriftMonitor(adwin_delta=0.01, ph_threshold=20.0, window_size=100, cooldown_samples=100)

        # Stable low-error phase (1% error)
        for pos in range(400):
            err = 1 if rng.random() < 0.01 else 0
            monitor.update(err, pos, f"2017-07-06T09:00:{pos%60:02d}", "test.csv")

        self.assertEqual(len(monitor.events), 0)

        # Abrupt drift phase (60% error)
        for pos in range(400, 900):
            err = 1 if rng.random() < 0.60 else 0
            monitor.update(err, pos, f"2017-07-06T10:00:{pos%60:02d}", "test.csv")

        detectors_triggered = {ev.detector for ev in monitor.events}
        self.assertGreaterEqual(len(monitor.events), 1)
        self.assertTrue("ADWIN" in detectors_triggered or "Page-Hinkley" in detectors_triggered)

    def test_adaptive_model_prequential_step(self) -> None:
        model = build_adaptive_model(seed=42)
        feat_names = ["f1", "f2", "f3"]
        rng = np.random.default_rng(42)
        for i in range(60):
            y = 1 if i % 2 == 0 else 0
            vec = rng.normal(loc=float(y * 3), scale=0.5, size=3).astype(np.float32)
            x_dict = row_to_dict(vec, feat_names)
            proba = model.predict_proba_one(x_dict)
            self.assertIsInstance(proba, dict)
            model.learn_one(x_dict, y)


if __name__ == "__main__":
    unittest.main()
