"""
Phase 1: Dataset Inspection Script for DriftGuard (CICIDS2017)

Performs chunk-based, read-only inspection of all existing CSV files in the
configured dataset directory without modifying, moving, or duplicating raw files.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("dataset_inspection")


def load_config(config_path: Path) -> dict[str, Any]:
    """Load YAML configuration file."""
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def detect_encoding(file_path: Path, candidates: list[str]) -> str:
    """Detect a working text encoding for a CSV file by validating the full file."""
    for enc in candidates:
        try:
            with file_path.open("r", encoding=enc) as f:
                while f.read(4 * 1024 * 1024):
                    pass
            return enc
        except UnicodeDecodeError:
            continue
    return "latin1"


def inspect_csv_file(
    file_path: Path,
    chunk_size: int,
    encoding_candidates: list[str],
    global_row_hashes: set[int],
) -> dict[str, Any]:
    """Inspect a single CSV file in chunks and return structured metadata."""
    encoding = detect_encoding(file_path, encoding_candidates)
    logger.info("Inspecting %s (encoding=%s, size=%.2f MB)",
                file_path.name, encoding, file_path.stat().st_size / (1024 * 1024))

    # Read header only first
    header_df = pd.read_csv(file_path, nrows=0, encoding=encoding)
    raw_columns = list(header_df.columns)
    stripped_columns = [c.strip() for c in raw_columns]
    whitespace_columns = [
        {"raw": r, "stripped": s}
        for r, s in zip(raw_columns, stripped_columns)
        if r != s
    ]

    # Identify Label and Timestamp columns
    label_col = next((c for c in stripped_columns if c.lower() == "label"), None)
    ts_col = next((c for c in stripped_columns if c.lower() == "timestamp"), None)

    total_rows = 0
    within_file_hashes: set[int] = set()
    within_file_dups = 0
    cross_file_dups = 0

    missing_counts: Counter[str] = Counter()
    inf_counts: Counter[str] = Counter()
    label_counts: Counter[str] = Counter()
    dtype_samples: dict[str, str] = {}

    ts_min: pd.Timestamp | None = None
    ts_max: pd.Timestamp | None = None
    ts_invalid = 0
    ts_monotonic = True
    prev_last_ts: pd.Timestamp | None = None
    ts_format_samples: list[str] = []

    chunk_iter = pd.read_csv(
        file_path,
        chunksize=chunk_size,
        encoding=encoding,
        low_memory=False,
    )

    for chunk_idx, chunk in enumerate(chunk_iter):
        # Standardize column names on the chunk copy in memory
        chunk.columns = [c.strip() for c in chunk.columns]
        n_rows = len(chunk)
        total_rows += n_rows

        if chunk_idx == 0:
            dtype_samples = {col: str(dtype) for col, dtype in chunk.dtypes.items()}
            if ts_col and ts_col in chunk.columns:
                ts_format_samples = (
                    chunk[ts_col].dropna().astype(str).head(5).tolist()
                )

        # Missing values per column (including empty/whitespace strings for object cols)
        na_series = chunk.isna().sum()
        for col, cnt in na_series.items():
            if cnt > 0:
                missing_counts[col] += int(cnt)

        # Numeric & string-encoded Inf checks
        for col in chunk.columns:
            if col == label_col or col == ts_col:
                continue
            s = chunk[col]
            if pd.api.types.is_numeric_dtype(s):
                inf_cnt = int(np.isinf(s.to_numpy(dtype="float64", copy=False)).sum())
                if inf_cnt > 0:
                    inf_counts[col] += inf_cnt
            elif s.dtype == object or pd.api.types.is_string_dtype(s):
                # Attempt numeric coercion for columns like Flow Bytes/s if mixed
                coerced = pd.to_numeric(s, errors="coerce")
                non_na_orig = s.notna().sum()
                non_na_coerced = coerced.notna().sum()
                if non_na_coerced > 0 and non_na_coerced >= 0.5 * max(non_na_orig, 1):
                    inf_cnt = int(np.isinf(coerced.to_numpy(dtype="float64", copy=False)).sum())
                    if inf_cnt > 0:
                        inf_counts[col] += inf_cnt

        # Label distribution
        if label_col and label_col in chunk.columns:
            vc = chunk[label_col].fillna("<MISSING>").astype(str).value_counts()
            for lbl, cnt in vc.items():
                label_counts[lbl] += int(cnt)

        # Timestamp inspection
        if ts_col and ts_col in chunk.columns:
            parsed_ts = pd.to_datetime(chunk[ts_col], errors="coerce", dayfirst=True)
            invalid_cnt = int(parsed_ts.isna().sum())
            ts_invalid += invalid_cnt
            valid_ts = parsed_ts.dropna()
            if not valid_ts.empty:
                c_min = valid_ts.min()
                c_max = valid_ts.max()
                if ts_min is None or c_min < ts_min:
                    ts_min = c_min
                if ts_max is None or c_max > ts_max:
                    ts_max = c_max
                if not valid_ts.is_monotonic_increasing:
                    ts_monotonic = False
                if prev_last_ts is not None and valid_ts.iloc[0] < prev_last_ts:
                    ts_monotonic = False
                prev_last_ts = valid_ts.iloc[-1]

        # Memory-efficient duplicate detection using 64-bit row hashes
        row_hashes = pd.util.hash_pandas_object(chunk, index=False).to_numpy()
        for h in row_hashes:
            h_int = int(h)
            if h_int in within_file_hashes:
                within_file_dups += 1
            else:
                within_file_hashes.add(h_int)
            if h_int in global_row_hashes:
                cross_file_dups += 1
            else:
                global_row_hashes.add(h_int)

    return {
        "file_name": file_path.name,
        "size_bytes": file_path.stat().st_size,
        "encoding": encoding,
        "total_rows": total_rows,
        "num_columns": len(raw_columns),
        "raw_columns": raw_columns,
        "stripped_columns": stripped_columns,
        "whitespace_columns_count": len(whitespace_columns),
        "whitespace_columns_sample": whitespace_columns[:10],
        "label_column": label_col,
        "timestamp_column": ts_col,
        "dtype_samples": dtype_samples,
        "missing_values": dict(missing_counts),
        "total_missing_cells": sum(missing_counts.values()),
        "infinite_values": dict(inf_counts),
        "total_infinite_cells": sum(inf_counts.values()),
        "within_file_duplicate_rows": within_file_dups,
        "cross_file_cumulative_duplicate_rows": cross_file_dups,
        "label_distribution": dict(label_counts),
        "timestamp_stats": {
            "min": ts_min.isoformat() if ts_min is not None else None,
            "max": ts_max.isoformat() if ts_max is not None else None,
            "invalid_count": ts_invalid,
            "is_monotonic_increasing": ts_monotonic,
            "sample_raw_values": ts_format_samples,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect CICIDS2017 CSV files.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/reports/inspection_summary.json"),
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    ds_cfg = cfg.get("dataset", {})

    data_dir = args.data_dir or Path(ds_cfg.get("raw_dir", "TrafficLabelling"))
    if not data_dir.exists() or not data_dir.is_dir():
        logger.error("Dataset directory not found: %s", data_dir.resolve())
        return 1

    csv_files = sorted(data_dir.glob("*.csv"))
    if not csv_files:
        logger.error("No CSV files found in %s", data_dir.resolve())
        return 1

    chunk_size = int(ds_cfg.get("chunk_size", 100_000))
    encoding_candidates = ds_cfg.get("encoding_candidates", ["utf-8", "cp1252", "latin1"])

    global_row_hashes: set[int] = set()
    file_reports: list[dict[str, Any]] = []

    for csv_path in csv_files:
        report = inspect_csv_file(
            file_path=csv_path,
            chunk_size=chunk_size,
            encoding_candidates=encoding_candidates,
            global_row_hashes=global_row_hashes,
        )
        file_reports.append(report)

    # Schema consistency check across files
    base_cols = file_reports[0]["stripped_columns"]
    schema_consistent = all(r["stripped_columns"] == base_cols for r in file_reports)

    # Aggregate totals
    total_rows = sum(r["total_rows"] for r in file_reports)
    total_labels: Counter[str] = Counter()
    total_missing: Counter[str] = Counter()
    total_inf: Counter[str] = Counter()

    for r in file_reports:
        total_labels.update(r["label_distribution"])
        total_missing.update(r["missing_values"])
        total_inf.update(r["infinite_values"])

    summary = {
        "dataset_directory": str(data_dir.resolve()),
        "total_files": len(file_reports),
        "total_rows": total_rows,
        "schema_consistent_across_files": schema_consistent,
        "num_columns": len(base_cols),
        "stripped_columns": base_cols,
        "aggregate_label_distribution": dict(total_labels.most_common()),
        "aggregate_missing_values": dict(total_missing),
        "aggregate_infinite_values": dict(total_inf),
        "total_unique_rows_approx": len(global_row_hashes),
        "files": file_reports,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    logger.info("Inspection complete. Total rows: %d across %d files.", total_rows, len(file_reports))
    logger.info("Saved inspection summary to %s", args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
