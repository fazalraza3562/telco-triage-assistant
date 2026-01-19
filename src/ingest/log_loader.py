"""
Log file loader.

Parses plain text logs, attempting to extract timestamps and log levels.
"""
import re
from datetime import datetime
from pathlib import Path

from src.models import LogEntry


# Common log timestamp patterns
LOG_TS_PATTERNS = [
    # 2024-01-15 10:23:45.123
    (r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)", "%Y-%m-%d %H:%M:%S"),
    # 2024-01-15T10:23:45
    (r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", "%Y-%m-%dT%H:%M:%S"),
    # Jan 15 10:23:45 (syslog style)
    (r"([A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})", "%b %d %H:%M:%S"),
    # 15/Jan/2024:10:23:45 (apache style)
    (r"(\d{2}/[A-Z][a-z]{2}/\d{4}:\d{2}:\d{2}:\d{2})", "%d/%b/%Y:%H:%M:%S"),
]

# Log level patterns
LOG_LEVEL_PATTERN = re.compile(
    r"\b(DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL|TRACE)\b",
    re.IGNORECASE
)


def extract_timestamp(line: str) -> tuple[datetime | None, str]:
    """
    Try to extract a timestamp from a log line.

    Returns (timestamp or None, remaining line text).
    """
    for pattern, fmt in LOG_TS_PATTERNS:
        match = re.search(pattern, line)
        if match:
            ts_str = match.group(1)
            try:
                # Handle syslog without year - assume current year
                if "%Y" not in fmt:
                    ts_str = f"{datetime.now().year} {ts_str}"
                    fmt = "%Y " + fmt
                ts = datetime.strptime(ts_str, fmt)
                # Remove timestamp from message
                remainder = line[:match.start()] + line[match.end():]
                return ts, remainder.strip()
            except ValueError:
                continue
    return None, line


def extract_level(line: str) -> str | None:
    """Extract log level from a line."""
    match = LOG_LEVEL_PATTERN.search(line)
    if match:
        level = match.group(1).upper()
        # Normalize WARN -> WARNING
        if level == "WARN":
            level = "WARNING"
        return level
    return None


def extract_source(line: str) -> str | None:
    """
    Try to extract source/component name from log line.

    Looks for patterns like [component] or component: at start of message.
    """
    # [component_name]
    match = re.search(r"\[([a-zA-Z0-9_.-]+)\]", line)
    if match:
        return match.group(1)

    # component_name: message
    match = re.match(r"^([a-zA-Z0-9_.-]+):\s+", line)
    if match:
        return match.group(1)

    return None


def load_logs(filepath: Path | str) -> list[LogEntry]:
    """
    Load and parse a plain text log file.

    Attempts to extract:
    - Timestamp (if present)
    - Log level (DEBUG/INFO/WARN/ERROR/etc)
    - Source component
    - Message content

    Returns list of LogEntry objects with source_line set for traceability.
    """
    filepath = Path(filepath)
    entries = []

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        for line_num, line in enumerate(f, start=1):
            line = line.rstrip("\n\r")

            # Skip empty lines
            if not line.strip():
                continue

            timestamp, message = extract_timestamp(line)
            level = extract_level(line)
            source = extract_source(message)

            entries.append(LogEntry(
                timestamp=timestamp,
                message=message,
                level=level,
                source=source,
                source_line=line_num,
            ))

    return entries


def search_logs(entries: list[LogEntry], pattern: str, case_sensitive: bool = False) -> list[LogEntry]:
    """Search log entries by regex pattern."""
    flags = 0 if case_sensitive else re.IGNORECASE
    regex = re.compile(pattern, flags)

    return [e for e in entries if regex.search(e.message)]


def filter_logs_by_time(
    entries: list[LogEntry],
    start: datetime,
    end: datetime
) -> list[LogEntry]:
    """Filter log entries to a time window."""
    return [
        e for e in entries
        if e.timestamp and start <= e.timestamp <= end
    ]
