"""Unit tests for Phase 4 controlled experiments and visualization."""

from __future__ import annotations

import json
import pickle
import tempfile
import unittest
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression

from src.detection.adaptive_ids import build_adaptive_model
from src.evaluation.experiments import run_controlled_scenario
from src.evaluation.visualization import generate_all_figures


class TestPhase4Evaluation(unittest.TestCase):
    def test_controlled_scenario_and_visualization(self) -> None:
        rng = np.random.default_rng(42)
        X = rng.normal(size=(200, 4)).astype(np.float32)
        y = np.array([0] * 100 + [1] * 100, dtype=np.int8)
        X[100:] += 2.5

        rf = RandomForestClassifier(n_estimators=5, random_state=42).fit(X, y)
        lr = LogisticRegression(random_state=42).fit(X, y)
        adap = build_adaptive_model(42)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            adap_path = tmp_path / "v1.pkl"
            with adap_path.open("wb") as f:
                pickle.dump(adap, f)

            sc = run_controlled_scenario(
                name="test_sc",
                origin_type="simulated_drift",
                description="test",
                X_stream=X,
                y_stream=y,
                drift_onset_pos=100,
                feature_names=["f1", "f2", "f3", "f4"],
                static_rf=rf,
                static_lr=lr,
                base_adaptive_path=adap_path,
                window_size=50,
            )
            self.assertEqual(sc["total_samples"], 200)
            self.assertEqual(len(sc["rolling_curve"]), 4)

            p3_path = tmp_path / "p3.json"
            p4_path = tmp_path / "p4.json"
            fig_dir = tmp_path / "figs"
            p3_data = {
                "timeline": [
                    {
                        "position": 50,
                        "adaptive_f1": 0.8,
                        "static_rf_f1": 0.2,
                        "static_lr_f1": 0.5,
                        "adaptive_accuracy": 0.85,
                        "adaptive_recall": 0.9,
                        "static_rf_recall": 0.1,
                        "adaptive_fpr": 0.1,
                    }
                ],
                "drift_events": [{"position": 50, "detector": "ADWIN"}],
                "models": {
                    "adaptive_hat": {"confusion_matrix": {"tn": 80, "fp": 20, "fn": 5, "tp": 95}},
                    "static_random_forest": {"confusion_matrix": {"tn": 99, "fp": 1, "fn": 90, "tp": 10}},
                    "static_logistic_regression": {"confusion_matrix": {"tn": 85, "fp": 15, "fn": 50, "tp": 50}},
                },
            }
            p4_data = {"scenarios": [sc]}
            p3_path.write_text(json.dumps(p3_data), encoding="utf-8")
            p4_path.write_text(json.dumps(p4_data), encoding="utf-8")

            figs = generate_all_figures(p3_path, p4_path, fig_dir)
            self.assertEqual(len(figs), 6)


if __name__ == "__main__":
    unittest.main()
