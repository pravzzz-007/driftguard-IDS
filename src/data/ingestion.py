"""
Chunk-based CSV ingestion for the existing CICIDS2017 dataset.

Reads directly from the configured raw dataset directory without modifying,
duplicating, or moving original files.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd

from src.utils.logger import get_logger

logger = get_logger(__name__)


def iter_csv_chunks(
    file_path: Path,
    encoding: str = "utf-8",
    chunk_size: int = 100_000,
) -> Iterator[pd.DataFrame]:
    """Yield DataFrame chunks from a single CSV file with stripped column names."""
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")

    reader = pd.read_csv(
        file_path,
        chunksize=chunk_size,
        encoding=encoding,
        low_memory=False,
    )
    for chunk in reader:
        chunk.columns = [c.strip() for c in chunk.columns]
        # Drop completely empty trailing rows (e.g., Thursday WebAttacks)
        if "Label" in chunk.columns:
            chunk = chunk.dropna(subset=["Label"])
        if not chunk.empty:
            yield chunk


def load_dataset_chunks(
    cfg: dict[str, Any],
    days: list[str] | None = None,
) -> Iterator[tuple[dict[str, Any], pd.DataFrame]]:
    """
    Stream chunks across configured chronological CSV files.

    Args:
        cfg: Loaded YAML configuration dictionary.
        days: Optional list of day names (e.g. ['Monday', 'Tuesday']) to filter.

    Yields:
        Tuples of (file_metadata_dict, chunk_dataframe).
    """
    ds_cfg = cfg["dataset"]
    raw_dir = Path(ds_cfg["raw_dir"])
    chunk_size = int(ds_cfg.get("chunk_size", 100_000))
    files_meta = ds_cfg["chronological_files"]

    for meta in files_meta:
        if days is not None and meta["day"] not in days:
            continue
        file_path = raw_dir / meta["name"]
        logger.info("Streaming %s (day=%s, encoding=%s)", meta["name"], meta["day"], meta["encoding"])
        for chunk in iter_csv_chunks(
            file_path=file_path,
            encoding=meta["encoding"],
            chunk_size=chunk_size,
        ):
            yield meta, chunk
