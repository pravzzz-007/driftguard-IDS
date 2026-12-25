"""Unit tests for Phase 2 preprocessing, metrics, and static IDS modules."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.preprocessing import FeaturePreprocessor, clean_chunk
from src.evaluation.metrics import compute_binary_metrics, compute_per_attack_detection


class TestPhase2Modules(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "columns": {
                "identifier_candidates": ["Flow ID", "Source IP", "Timestamp"],
                "constant_columns": ["Bwd PSH Flags"],
                "duplicate_columns": ["Fwd Header Length.1"],
                "label_column": "Label",
                "timestamp_column": "Timestamp",
            }
        }

    def test_clean_chunk_removes_leakage_and_inf(self) -> None:
        df = pd.DataFrame({
            " Flow ID ": ["1", "2", "3"],
            "Source IP": ["10.0.0.1", "10.0.0.2", "10.0.0.3"],
            "Timestamp": ["03/07/2017 08:59", "03/07/2017 09:00", None],
            "Bwd PSH Flags": [0, 0, np.nan],
            "Fwd Header Length.1": [20, 40, np.nan],
            " Flow Duration ": [100, 200, np.nan],
            "Flow Bytes/s": [10.5, np.inf, np.nan],
            " Label ": ["BENIGN", "DoS Hulk", None],
        })
        X_df, y_bin, y_lbl = clean_chunk(df, self.cfg)
        self.assertEqual(len(X_df), 2)
        self.assertListEqual(list(X_df.columns), ["Flow Duration", "Flow Bytes/s"])
        self.assertTrue(np.isnan(X_df.loc[1, "Flow Bytes/s"]))
        np.testing.assert_array_equal(y_bin, np.array([0, 1], dtype=np.int8))
        self.assertListEqual(list(y_lbl), ["BENIGN", "DoS Hulk"])

    def test_preprocessor_fit_transform_and_roundtrip(self) -> None:
        rng = np.random.default_rng(42)
        X_df = pd.DataFrame({
            "f1": rng.normal(0, 1, 50).astype(np.float32),
            "f2": rng.normal(5, 2, 50).astype(np.float32),
            "f_const": np.zeros(50, dtype=np.float32),
        })
        X_df.loc[0, "f1"] = np.nan
        y_bin = np.array([0] * 25 + [1] * 25, dtype=np.int8)

        prep = FeaturePreprocessor(top_k=2, random_seed=42)
        X_out = prep.fit_transform(X_df, y_bin)
        self.assertEqual(X_out.shape, (50, 2))
        self.assertFalse(np.isnan(X_out).any())
        self.assertNotIn("f_const", prep.selected_features_)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prep.joblib"
            prep.save(path)
            loaded = FeaturePreprocessor.load(path)
            np.testing.assert_allclose(X_out, loaded.transform(X_df), rtol=1e-5)

    def test_metrics_computation(self) -> None:
        y_true = np.array([0, 0, 0, 1, 1, 1], dtype=np.int8)
        y_pred = np.array([0, 0, 1, 1, 1, 0], dtype=np.int8)
        y_prob = np.array([0.1, 0.2, 0.8, 0.9, 0.7, 0.3], dtype=np.float32)

        m = compute_binary_metrics(y_true, y_pred, y_prob)
        self.assertAlmostEqual(m["accuracy"], 4 / 6)
        self.assertAlmostEqual(m["false_positive_rate"], 1 / 3)
        self.assertAlmostEqual(m["specificity"], 2 / 3)
        self.assertAlmostEqual(m["recall_attack"], 2 / 3)
        self.assertAlmostEqual(m["precision_attack"], 2 / 3)
        self.assertIsNotNone(m["roc_auc"])

        y_lbl = pd.Series(["BENIGN", "BENIGN", "BENIGN", "DDoS", "DDoS", "PortScan"])
        bd = compute_per_attack_detection(y_lbl, y_pred)
        self.assertAlmostEqual(bd["DDoS"]["detection_rate"], 1.0)
        self.assertAlmostEqual(bd["PortScan"]["detection_rate"], 0.0)


if __name__ == "__main__":
    unittest.main()
