"""
Chronological network traffic stream simulator for DriftGuard.

Preserves true temporal order across CICIDS2017 files, corrects the 12-hour
afternoon timestamp quirk (01:00-06:59 -> 13:00-18:59), and yields
reproducible chunks without random shuffling.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np
import pandas as pd

from src.data.ingestion import load_dataset_chunks
from src.data.preprocessing import clean_chunk


def parse_cicids_timestamps(ts_series: pd.Series) -> pd.Series:
    """
    Parse CICIDS2017 timestamps and adjust afternoon hours (1..6) by +12h
    because CICIDS2017 uses 12-hour clock without AM/PM markers during working hours.
    """
    parsed = pd.to_datetime(ts_series, errors="coerce", dayfirst=True)
    pm_mask = parsed.dt.hour.isin([1, 2, 3, 4, 5, 6])
    return parsed + pd.to_timedelta(np.where(pm_mask, 12, 0), unit="h")


def iter_chronological_stream(
    cfg: dict[str, Any],
    days: list[str] | None = None,
    stride: int = 1,
) -> Iterator[tuple[dict[str, Any], pd.DataFrame, np.ndarray, pd.Series, pd.Series]]:
    """
    Yield chronologically ordered (meta, X_df, y_binary, y_label, timestamps) tuples.

    Args:
        cfg: Loaded YAML config.
        days: Optional day filter (e.g., ['Thursday', 'Friday']).
        stride: Deterministic subsampling stride (>=1). Stride=1 yields every row
                in exact chronological order; stride>1 preserves temporal progression
                while reducing CPU runtime on large streams.
    """
    ts_col = cfg.get("columns", {}).get("timestamp_column", "Timestamp")

    for meta, chunk in load_dataset_chunks(cfg, days=days):
        if ts_col in chunk.columns:
            ts = parse_cicids_timestamps(chunk[ts_col])
            chunk = chunk.assign(_parsed_ts=ts).sort_values("_parsed_ts", kind="mergesort")
            ts_sorted = chunk.pop("_parsed_ts").reset_index(drop=True)
        else:
            ts_sorted = pd.Series([pd.NaT] * len(chunk))

        if stride > 1:
            chunk = chunk.iloc[::stride]
            ts_sorted = ts_sorted.iloc[::stride].reset_index(drop=True)

        X_df, y_bin, y_lbl = clean_chunk(chunk, cfg)
        X_df = X_df.reset_index(drop=True)
        y_lbl = y_lbl.reset_index(drop=True)
        yield meta, X_df, y_bin, y_lbl, ts_sorted
