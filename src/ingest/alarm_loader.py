"""
Alarm JSONL loader.

Expects one JSON object per line with alarm data.
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.models import Alarm, Severity


def normalize_severity(sev: str | None) -> Severity:
    """Map various severity strings to our enum."""
    if sev is None:
        return Severity.WARNING

    sev_lower = sev.lower().strip()

    mappings = {
        "critical": Severity.CRITICAL,
        "crit": Severity.CRITICAL,
        "major": Severity.MAJOR,
        "error": Severity.MAJOR,
        "minor": Severity.MINOR,
        "warn": Severity.WARNING,
        "warning": Severity.WARNING,
        "info": Severity.INFO,
        "informational": Severity.INFO,
    }

    return mappings.get(sev_lower, Severity.WARNING)


def parse_alarm_timestamp(data: dict[str, Any]) -> datetime:
    """Extract timestamp from alarm data, trying common field names."""
    ts_fields = ["timestamp", "time", "ts", "datetime", "event_time", "alarm_time"]

    for field in ts_fields:
        if field in data and data[field]:
            val = data[field]
            if isinstance(val, datetime):
                return val
            if isinstance(val, (int, float)):
                # Assume unix timestamp
                return datetime.fromtimestamp(val)
            if isinstance(val, str):
                # Try ISO format first
                try:
                    return datetime.fromisoformat(val.replace("Z", "+00:00"))
                except ValueError:
                    pass
                # Try common formats
                for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"]:
                    try:
                        return datetime.strptime(val, fmt)
                    except ValueError:
                        continue

    raise ValueError("No valid timestamp found in alarm data")


def load_alarms_jsonl(filepath: Path | str) -> list[Alarm]:
    """
    Load alarms from a JSONL file.

    Each line should be a JSON object with at least:
    - timestamp (or time, ts, etc.)
    - alarm_type (or type, name, etc.)

    Optional fields: node, cell, severity, description
    """
    filepath = Path(filepath)
    alarms = []

    with open(filepath, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                data = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"Warning: invalid JSON on line {line_num}: {e}")
                continue

            try:
                ts = parse_alarm_timestamp(data)

                # Get alarm type - try several field names
                alarm_type = None
                for field in ["alarm_type", "type", "name", "alarm_name", "event_type"]:
                    if field in data and data[field]:
                        alarm_type = str(data[field]).strip()
                        break
                if not alarm_type:
                    print(f"Warning: no alarm type on line {line_num}, skipping")
                    continue

                # Optional fields
                node = data.get("node") or data.get("ne") or data.get("network_element")
                cell = data.get("cell") or data.get("cell_id")
                severity = normalize_severity(data.get("severity") or data.get("sev"))
                description = data.get("description") or data.get("desc") or data.get("message")

                alarms.append(Alarm(
                    timestamp=ts,
                    alarm_type=alarm_type,
                    node=str(node).strip() if node else None,
                    cell=str(cell).strip() if cell else None,
                    severity=severity,
                    description=str(description).strip() if description else None,
                    source_line=line_num,
                ))

            except ValueError as e:
                print(f"Warning: could not parse alarm on line {line_num}: {e}")
                continue

    return alarms
