"""
Phase 1: Dataset Analysis & Report Generation for DriftGuard (CICIDS2017)

Consumes the chunked inspection summary and performs deeper feature, class-imbalance,
data-leakage, and chronological ordering analysis, generating `dataset_report.md`.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("dataset_analysis")


def load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def analyze_constant_and_negative_features(
    data_dir: Path,
    files_meta: list[dict[str, Any]],
    chunk_size: int,
) -> dict[str, Any]:
    """Scan numeric features in chunks to detect constant columns and negative values."""
    col_mins: dict[str, float] = {}
    col_maxs: dict[str, float] = {}
    negative_counts: dict[str, int] = {}

    skip_cols = {"Flow ID", "Source IP", "Destination IP", "Timestamp", "Label"}

    for meta in files_meta:
        file_path = data_dir / meta["file_name"]
        encoding = meta["encoding"]
        for chunk in pd.read_csv(
            file_path, chunksize=chunk_size, encoding=encoding, low_memory=False
        ):
            chunk.columns = [c.strip() for c in chunk.columns]
            for col in chunk.columns:
                if col in skip_cols:
                    continue
                s = pd.to_numeric(chunk[col], errors="coerce")
                s_finite = s.replace([np.inf, -np.inf], np.nan).dropna()
                if s_finite.empty:
                    continue
                c_min = float(s_finite.min())
                c_max = float(s_finite.max())
                col_mins[col] = min(col_mins.get(col, c_min), c_min)
                col_maxs[col] = max(col_maxs.get(col, c_max), c_max)
                neg = int((s_finite < 0).sum())
                if neg > 0:
                    negative_counts[col] = negative_counts.get(col, 0) + neg

    constant_cols = sorted(
        [col for col in col_mins if col_mins[col] == col_maxs[col]]
    )
    return {
        "constant_columns": constant_cols,
        "negative_value_columns": dict(sorted(negative_counts.items())),
        "feature_ranges": {
            col: {"min": col_mins[col], "max": col_maxs[col]}
            for col in sorted(col_mins)
        },
    }


def build_chronological_order(files_meta: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order files chronologically based on parsed minimum timestamp."""
    ordered = sorted(
        files_meta,
        key=lambda m: m["timestamp_stats"]["min"] or "9999-12-31",
    )
    return [
        {
            "order": idx + 1,
            "file_name": m["file_name"],
            "rows": m["total_rows"],
            "min_ts": m["timestamp_stats"]["min"],
            "max_ts": m["timestamp_stats"]["max"],
            "monotonic": m["timestamp_stats"]["is_monotonic_increasing"],
        }
        for idx, m in enumerate(ordered)
    ]


def identify_leakage_risks(columns: list[str], cfg: dict[str, Any]) -> list[dict[str, str]]:
    """Document identifier and potential data-leakage columns."""
    id_candidates = set(cfg.get("columns", {}).get("identifier_candidates", []))
    risks = []
    descriptions = {
        "Flow ID": "Unique flow identifier encoding IPs, ports, and protocol; memorizes specific flows.",
        "Source IP": "Host IP address; causes model to memorize lab attacker/victim IPs rather than traffic behavior.",
        "Destination IP": "Target IP address; leaks lab network topology and target servers.",
        "Source Port": "Ephemeral/service port; can act as a proxy for lab script behavior if not carefully justified.",
        "Destination Port": "Service port; useful domain signal (e.g., 80/443/22), but can overfit to lab services—evaluate with and without.",
        "Timestamp": "Exact capture time; must be preserved for chronological streaming/drift, NEVER used as an input feature (direct temporal leakage).",
    }
    for col in columns:
        if col in id_candidates or col in descriptions:
            risks.append({
                "column": col,
                "reason": descriptions.get(col, "Identifier / metadata column."),
            })
    return risks


def generate_markdown_report(
    summary: dict[str, Any],
    feature_stats: dict[str, Any],
    chrono_order: list[dict[str, Any]],
    leakage_risks: list[dict[str, str]],
) -> str:
    """Render a comprehensive Markdown dataset report."""
    total_rows = summary["total_rows"]
    labels = summary["aggregate_label_distribution"]
    benign_cnt = labels.get("BENIGN", 0)
    attack_cnt = total_rows - benign_cnt

    lines: list[str] = [
        "# DriftGuard — Phase 1: CICIDS2017 Dataset Inspection & Analysis Report",
        "",
        "## 1. Dataset Location & Integrity",
        f"- **Dataset Directory:** `{summary['dataset_directory']}`",
        f"- **Total CSV Files:** {summary['total_files']}",
        f"- **Total Records:** {total_rows:,}",
        f"- **Approximate Unique Records (64-bit hash):** {summary['total_unique_rows_approx']:,}",
        f"- **Schema Consistent Across All Files:** `{summary['schema_consistent_across_files']}`",
        f"- **Columns per File:** {summary['num_columns']}",
        "",
        "## 2. File Inventory & Chronological Ordering",
        "",
        "| Order | File Name | Encoding | Rows | Size (MB) | Min Timestamp | Max Timestamp | Monotonic | Within-File Dups |",
        "|---:|---|---|---:|---:|---|---|---|---:|",
    ]

    meta_by_name = {m["file_name"]: m for m in summary["files"]}
    for item in chrono_order:
        m = meta_by_name[item["file_name"]]
        size_mb = m["size_bytes"] / (1024 * 1024)
        lines.append(
            f"| {item['order']} | `{m['file_name']}` | `{m['encoding']}` | "
            f"{m['total_rows']:,} | {size_mb:.2f} | {item['min_ts']} | "
            f"{item['max_ts']} | `{item['monotonic']}` | {m['within_file_duplicate_rows']:,} |"
        )

    lines.extend([
        "",
        "## 3. Class Distribution & Imbalance Analysis",
        f"- **BENIGN:** {benign_cnt:,} ({benign_cnt / total_rows * 100:.2f}%)",
        f"- **Malicious (All Attacks):** {attack_cnt:,} ({attack_cnt / total_rows * 100:.2f}%)",
        "",
        "| Label | Count | Percentage |",
        "|---|---:|---:|",
    ])
    for lbl, cnt in labels.items():
        pct = cnt / total_rows * 100 if total_rows else 0.0
        lines.append(f"| `{lbl}` | {cnt:,} | {pct:.4f}% |")

    lines.extend([
        "",
        "## 4. Data Quality Issues",
        "### 4.1 Column Name Whitespace",
        f"- Files contain leading/trailing whitespace in column headers (e.g., ` Destination Port`, ` Label`). All pipeline stages must strip column names.",
        "",
        "### 4.2 Missing Values (NaN)",
    ])
    if summary["aggregate_missing_values"]:
        for col, cnt in summary["aggregate_missing_values"].items():
            lines.append(f"- `{col}`: {cnt:,} missing values")
    else:
        lines.append("- None detected.")

    lines.extend(["", "### 4.3 Infinite Values (+Inf / -Inf)"])
    if summary["aggregate_infinite_values"]:
        for col, cnt in summary["aggregate_infinite_values"].items():
            lines.append(f"- `{col}`: {cnt:,} infinite values")
    else:
        lines.append("- None detected.")

    lines.extend([
        "",
        "### 4.4 Constant (Zero-Variance) Columns",
    ])
    if feature_stats["constant_columns"]:
        for col in feature_stats["constant_columns"]:
            lines.append(f"- `{col}` (constant value: {feature_stats['feature_ranges'][col]['min']})")
    else:
        lines.append("- None detected.")

    lines.extend([
        "",
        "### 4.5 Columns Containing Negative Values",
    ])
    if feature_stats["negative_value_columns"]:
        for col, cnt in feature_stats["negative_value_columns"].items():
            lines.append(f"- `{col}`: {cnt:,} negative entries (min={feature_stats['feature_ranges'][col]['min']})")
    else:
        lines.append("- None detected.")

    lines.extend([
        "",
        "## 5. Potential Data Leakage & Identifier Columns",
        "| Column | Risk & Handling Recommendation |",
        "|---|---|",
    ])
    for r in leakage_risks:
        lines.append(f"| `{r['column']}` | {r['reason']} |")

    lines.extend([
        "",
        "## 6. Key Findings for Phase 2 & Phase 3",
        "1. **Encoding:** `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` requires `cp1252`/`latin1` fallback due to non-UTF-8 characters in Web Attack labels.",
        "2. **Chronological Stream:** Ordering files Monday → Tuesday → Wednesday → Thursday (Morning, Afternoon) → Friday (Morning, Afternoon) naturally yields a multi-day chronological stream with evolving attack types (concept drift).",
        "3. **Leakage Prevention:** Drop `Flow ID`, `Source IP`, `Destination IP`, and exclude `Timestamp` from model features (use `Timestamp` solely for ordering and drift tracking).",
        "4. **Class Imbalance:** Extreme imbalance (e.g., Heartbleed, Infiltration, Web Attacks are <0.1%). Use class-weighted models and macro/per-class Precision, Recall, F1, FPR, and Specificity.",
    ])

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze CICIDS2017 inspection summary.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path("data/reports/inspection_summary.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("dataset_report.md"),
    )
    args = parser.parse_args()

    if not args.summary.exists():
        logger.error("Inspection summary not found at %s. Run dataset_inspection.py first.", args.summary)
        return 1

    cfg = load_config(args.config)
    with args.summary.open("r", encoding="utf-8") as f:
        summary = json.load(f)

    data_dir = Path(summary["dataset_directory"])
    chunk_size = int(cfg.get("dataset", {}).get("chunk_size", 100_000))

    logger.info("Analyzing constant columns and negative value ranges across CSVs...")
    feature_stats = analyze_constant_and_negative_features(
        data_dir=data_dir,
        files_meta=summary["files"],
        chunk_size=chunk_size,
    )

    chrono_order = build_chronological_order(summary["files"])
    leakage_risks = identify_leakage_risks(summary["stripped_columns"], cfg)

    analysis_out = {
        "chronological_order": chrono_order,
        "feature_stats": feature_stats,
        "leakage_risks": leakage_risks,
    }
    analysis_json_path = Path("data/reports/analysis_summary.json")
    analysis_json_path.parent.mkdir(parents=True, exist_ok=True)
    with analysis_json_path.open("w", encoding="utf-8") as f:
        json.dump(analysis_out, f, indent=2)

    report_md = generate_markdown_report(
        summary=summary,
        feature_stats=feature_stats,
        chrono_order=chrono_order,
        leakage_risks=leakage_risks,
    )
    with args.report.open("w", encoding="utf-8") as f:
        f.write(report_md)

    logger.info("Generated %s and %s", args.report, analysis_json_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
