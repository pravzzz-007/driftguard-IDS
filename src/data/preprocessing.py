"""
Data cleaning, leakage removal, and feature preprocessing for DriftGuard.

All stateful transformations (imputation, variance filtering, scaling, feature
selection) are fit strictly on training data to prevent data leakage.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import VarianceThreshold
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler


def get_drop_columns(cfg: dict[str, Any]) -> set[str]:
    """Return the set of identifier, constant, duplicate, and target columns to exclude from X."""
    col_cfg = cfg.get("columns", {})
    drop_cols: set[str] = set()
    drop_cols.update(col_cfg.get("identifier_candidates", []))
    drop_cols.update(col_cfg.get("constant_columns", []))
    drop_cols.update(col_cfg.get("duplicate_columns", []))
    drop_cols.add(col_cfg.get("label_column", "Label"))
    drop_cols.add(col_cfg.get("timestamp_column", "Timestamp"))
    return drop_cols


def clean_chunk(
    df: pd.DataFrame,
    cfg: dict[str, Any],
) -> tuple[pd.DataFrame, np.ndarray, pd.Series]:
    """
    Clean a raw chunk and separate features from binary and multiclass labels.

    Returns:
        X_df: Numeric float32 DataFrame with leakage/constant columns removed and +/-inf replaced by NaN.
        y_binary: int8 numpy array (0 = BENIGN, 1 = ATTACK).
        y_label: Stripped string Series of original labels.
    """
    work = df.copy()
    work.columns = [c.strip() for c in work.columns]
    label_col = cfg.get("columns", {}).get("label_column", "Label")

    work = work.dropna(subset=[label_col])
    y_label = work[label_col].astype(str).str.strip()
    y_binary = (y_label != "BENIGN").astype(np.int8).to_numpy()

    drop_cols = get_drop_columns(cfg)
    feature_cols = [c for c in work.columns if c not in drop_cols]

    X_df = work[feature_cols].apply(pd.to_numeric, errors="coerce")
    X_df = X_df.replace([np.inf, -np.inf], np.nan).astype(np.float32)
    return X_df, y_binary, y_label


class FeaturePreprocessor:
    """Fit-once preprocessing pipeline: Imputation -> VarianceThreshold -> Top-K Selection -> Scaling."""

    def __init__(self, top_k: int | None = 40, random_seed: int = 42) -> None:
        self.top_k = top_k
        self.random_seed = random_seed
        self.input_columns_: list[str] = []
        self.imputer = SimpleImputer(strategy="median")
        self.var_filter = VarianceThreshold(threshold=0.0)
        self.scaler = StandardScaler()
        self.selected_indices_: np.ndarray | None = None
        self.selected_features_: list[str] = []
        self.feature_importances_: dict[str, float] = {}

    def fit(self, X_df: pd.DataFrame, y_binary: np.ndarray) -> "FeaturePreprocessor":
        """Fit imputer, variance filter, feature selector, and scaler on training data only."""
        self.input_columns_ = list(X_df.columns)
        X_imp = self.imputer.fit_transform(X_df.to_numpy(dtype=np.float32))
        X_var = self.var_filter.fit_transform(X_imp)

        kept_mask = self.var_filter.get_support()
        kept_cols = [c for c, keep in zip(self.input_columns_, kept_mask) if keep]

        if self.top_k is not None and self.top_k < len(kept_cols):
            # Lightweight RF on a deterministic subset for feature importance ranking
            n_rank = min(len(X_var), 100_000)
            rng = np.random.default_rng(self.random_seed)
            idx = rng.choice(len(X_var), size=n_rank, replace=False) if len(X_var) > n_rank else np.arange(len(X_var))
            rf_rank = RandomForestClassifier(
                n_estimators=40,
                max_depth=14,
                class_weight="balanced",
                n_jobs=-1,
                random_state=self.random_seed,
            )
            rf_rank.fit(X_var[idx], y_binary[idx])
            importances = rf_rank.feature_importances_
            ranked_order = np.argsort(importances)[::-1]
            self.selected_indices_ = np.sort(ranked_order[: self.top_k])
            self.selected_features_ = [kept_cols[i] for i in self.selected_indices_]
            self.feature_importances_ = {
                kept_cols[i]: float(importances[i]) for i in ranked_order
            }
            X_sel = X_var[:, self.selected_indices_]
        else:
            self.selected_indices_ = np.arange(len(kept_cols))
            self.selected_features_ = kept_cols
            X_sel = X_var

        self.scaler.fit(X_sel)
        return self

    def transform(self, X_df: pd.DataFrame) -> np.ndarray:
        """Transform a cleaned feature DataFrame into a scaled float32 numpy array."""
        X_aligned = X_df[self.input_columns_].to_numpy(dtype=np.float32)
        X_imp = self.imputer.transform(X_aligned)
        X_var = self.var_filter.transform(X_imp)
        X_sel = X_var[:, self.selected_indices_] if self.selected_indices_ is not None else X_var
        return self.scaler.transform(X_sel).astype(np.float32)

    def fit_transform(self, X_df: pd.DataFrame, y_binary: np.ndarray) -> np.ndarray:
        """Fit and transform training features."""
        return self.fit(X_df, y_binary).transform(X_df)

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "FeaturePreprocessor":
        return joblib.load(path)
