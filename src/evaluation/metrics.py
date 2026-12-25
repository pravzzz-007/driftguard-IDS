"""
Class-aware evaluation metrics for imbalanced Network Intrusion Detection.

Computes Accuracy, Precision, Recall, F1 (binary, macro, weighted), Confusion Matrix,
ROC-AUC, False Positive Rate (FPR), Specificity, and per-attack-category recall.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def compute_binary_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute comprehensive class-aware binary IDS metrics."""
    y_true = np.asarray(y_true, dtype=np.int8)
    y_pred = np.asarray(y_pred, dtype=np.int8)

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0

    metrics: dict[str, Any] = {
        "total_samples": int(len(y_true)),
        "benign_count": int((y_true == 0).sum()),
        "attack_count": int((y_true == 1).sum()),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_attack": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "recall_attack": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1_attack": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "precision_macro": float(precision_score(y_true, y_pred, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "false_positive_rate": float(fpr),
        "specificity": float(specificity),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "roc_auc": None,
    }

    if y_prob is not None and len(np.unique(y_true)) == 2:
        try:
            metrics["roc_auc"] = float(roc_auc_score(y_true, y_prob))
        except ValueError:
            metrics["roc_auc"] = None

    return metrics


def compute_per_attack_detection(
    y_label: pd.Series | np.ndarray,
    y_pred: np.ndarray,
) -> dict[str, dict[str, Any]]:
    """Compute detection rate (recall) for each original CICIDS2017 traffic label."""
    labels_arr = np.asarray(y_label, dtype=str)
    y_pred_arr = np.asarray(y_pred, dtype=np.int8)
    breakdown: dict[str, dict[str, Any]] = {}

    for lbl in sorted(np.unique(labels_arr)):
        mask = labels_arr == lbl
        total = int(mask.sum())
        predicted_attack = int((y_pred_arr[mask] == 1).sum())
        predicted_benign = total - predicted_attack
        if lbl == "BENIGN":
            correct_rate = predicted_benign / total if total > 0 else 0.0
            metric_name = "specificity"
        else:
            correct_rate = predicted_attack / total if total > 0 else 0.0
            metric_name = "detection_rate"
        breakdown[lbl] = {
            "total": total,
            "predicted_attack": predicted_attack,
            "predicted_benign": predicted_benign,
            metric_name: float(correct_rate),
        }
    return breakdown
