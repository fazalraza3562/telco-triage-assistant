"""
KPI CSV loader.

Expected format: timestamp, metric_name, value, [node], [cell]
Handles common timestamp formats and missing optional columns.
"""
import csv
from datetime import datetime
from pathlib import Path
from typing import Iterator

from src.models import KPIReading


# Common timestamp formats we might see in telco data
TIMESTAMP_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y/%m/%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
]


def parse_timestamp(ts_str: str) -> datetime:
    """Try multiple formats to parse a timestamp string."""
    ts_str = ts_str.strip()

    for fmt in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(ts_str, fmt)
        except ValueError:
            continue

    # Last resort: try ISO format parser
    try:
        return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except ValueError:
        pass

    raise ValueError(f"Could not parse timestamp: {ts_str}")


def load_kpi_csv(filepath: Path | str) -> list[KPIReading]:
    """
    Load KPI data from a CSV file.

    Required columns: timestamp, metric_name, value
    Optional columns: node, cell

    Returns list of KPIReading objects with source_row set for traceability.
    """
    filepath = Path(filepath)
    readings = []

    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        # Normalize header names (lowercase, strip whitespace)
        if reader.fieldnames is None:
            raise ValueError(f"Empty or invalid CSV: {filepath}")

        # Build column name mapping (handle variations)
        col_map = {}
        for col in reader.fieldnames:
            normalized = col.lower().strip().replace(" ", "_")
            col_map[normalized] = col

        # Check required columns
        required = ["timestamp", "metric_name", "value"]
        for req in required:
            if req not in col_map:
                # Try alternate names
                alternates = {
                    "timestamp": ["time", "ts", "datetime"],
                    "metric_name": ["metric", "name", "kpi"],
                    "value": ["val", "measurement"],
                }
                found = False
                for alt in alternates.get(req, []):
                    if alt in col_map:
                        col_map[req] = col_map[alt]
                        found = True
                        break
                if not found:
                    raise ValueError(f"Missing required column: {req}")

        for row_num, row in enumerate(reader, start=2):  # start=2 because row 1 is header
            try:
                ts = parse_timestamp(row[col_map["timestamp"]])
                metric = row[col_map["metric_name"]].strip()
                value = float(row[col_map["value"]])

                # Optional fields
                node = row.get(col_map.get("node", ""), "").strip() or None
                cell = row.get(col_map.get("cell", ""), "").strip() or None

                readings.append(KPIReading(
                    timestamp=ts,
                    metric_name=metric,
                    value=value,
                    node=node,
                    cell=cell,
                    source_row=row_num,
                ))

            except (ValueError, KeyError) as e:
                # Log and skip bad rows rather than failing entirely
                print(f"Warning: skipping row {row_num}: {e}")
                continue

    return readings


def iter_kpi_csv(filepath: Path | str) -> Iterator[KPIReading]:
    """Memory-efficient iterator version for large files."""
    filepath = Path(filepath)

    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames is None:
            return

        col_map = {}
        for col in reader.fieldnames:
            normalized = col.lower().strip().replace(" ", "_")
            col_map[normalized] = col

        for row_num, row in enumerate(reader, start=2):
            try:
                ts = parse_timestamp(row[col_map.get("timestamp", "timestamp")])
                metric = row[col_map.get("metric_name", "metric_name")].strip()
                value = float(row[col_map.get("value", "value")])
                node = row.get(col_map.get("node", ""), "").strip() or None
                cell = row.get(col_map.get("cell", ""), "").strip() or None

                yield KPIReading(
                    timestamp=ts,
                    metric_name=metric,
                    value=value,
                    node=node,
                    cell=cell,
                    source_row=row_num,
                )
            except (ValueError, KeyError):
                continue
