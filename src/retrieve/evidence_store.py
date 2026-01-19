"""
In-memory evidence store for telemetry data.

Keeps all loaded telemetry indexed for fast retrieval by time window and entity.
This is the "dumb" version - we can add vector search later if needed.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Iterable

from src.models import KPIReading, Alarm, LogEntry, Evidence, EvidenceSource


class EvidenceStore:
    """
    Stores and indexes telemetry data for evidence retrieval.

    Provides methods to query by time range and/or entity (node, cell).
    All data is kept in memory - fine for our sample sizes.
    """

    def __init__(self):
        self.kpis: list[KPIReading] = []
        self.alarms: list[Alarm] = []
        self.logs: list[LogEntry] = []

        # Indexes for faster lookup
        self._kpi_by_entity: dict[str, list[KPIReading]] = defaultdict(list)
        self._alarm_by_entity: dict[str, list[Alarm]] = defaultdict(list)
        self._log_keywords: dict[str, list[LogEntry]] = defaultdict(list)

    def add_kpis(self, readings: Iterable[KPIReading]) -> None:
        """Add KPI readings to the store."""
        for r in readings:
            self.kpis.append(r)
            if r.node:
                self._kpi_by_entity[r.node.lower()].append(r)
            if r.cell:
                self._kpi_by_entity[r.cell.lower()].append(r)

    def add_alarms(self, alarms: Iterable[Alarm]) -> None:
        """Add alarm events to the store."""
        for a in alarms:
            self.alarms.append(a)
            if a.node:
                self._alarm_by_entity[a.node.lower()].append(a)
            if a.cell:
                self._alarm_by_entity[a.cell.lower()].append(a)

    def add_logs(self, logs: Iterable[LogEntry]) -> None:
        """Add log entries and index by keywords."""
        for log in logs:
            self.logs.append(log)
            # Index by words in the message (simple tokenization)
            words = log.message.lower().split()
            for word in words:
                # Only index words that look like identifiers
                if len(word) >= 3 and word.isalnum():
                    self._log_keywords[word].append(log)

    def query_kpis(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        entities: list[str] | None = None,
        metrics: list[str] | None = None,
    ) -> list[KPIReading]:
        """
        Query KPI readings by time range, entities, and/or metric names.
        """
        results = self.kpis

        # Filter by entity if specified
        if entities:
            entity_set = set(e.lower() for e in entities)
            results = [
                r for r in results
                if (r.node and r.node.lower() in entity_set) or
                   (r.cell and r.cell.lower() in entity_set)
            ]

        # Filter by metric name
        if metrics:
            metric_set = set(m.lower() for m in metrics)
            results = [r for r in results if r.metric_name.lower() in metric_set]

        # Filter by time
        if start:
            results = [r for r in results if r.timestamp >= start]
        if end:
            results = [r for r in results if r.timestamp <= end]

        return sorted(results, key=lambda x: x.timestamp)

    def query_alarms(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        entities: list[str] | None = None,
        alarm_types: list[str] | None = None,
    ) -> list[Alarm]:
        """
        Query alarms by time range, entities, and/or alarm types.
        """
        results = self.alarms

        if entities:
            entity_set = set(e.lower() for e in entities)
            results = [
                a for a in results
                if (a.node and a.node.lower() in entity_set) or
                   (a.cell and a.cell.lower() in entity_set)
            ]

        if alarm_types:
            type_set = set(t.lower() for t in alarm_types)
            results = [a for a in results if a.alarm_type.lower() in type_set]

        if start:
            results = [a for a in results if a.timestamp >= start]
        if end:
            results = [a for a in results if a.timestamp <= end]

        return sorted(results, key=lambda x: x.timestamp)

    def query_logs(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        keywords: list[str] | None = None,
        level: str | None = None,
    ) -> list[LogEntry]:
        """
        Query log entries by time range, keywords, and/or log level.
        """
        # If keywords specified, use index
        if keywords:
            candidates = set()
            for kw in keywords:
                kw_lower = kw.lower()
                if kw_lower in self._log_keywords:
                    candidates.update(self._log_keywords[kw_lower])
                # Also check partial matches in case of entity names
                for word, logs in self._log_keywords.items():
                    if kw_lower in word or word in kw_lower:
                        candidates.update(logs)
            results = list(candidates)
        else:
            results = self.logs

        # Filter by level
        if level:
            results = [
                log for log in results
                if log.level and log.level.upper() == level.upper()
            ]

        # Filter by time
        if start:
            results = [log for log in results if log.timestamp and log.timestamp >= start]
        if end:
            results = [log for log in results if log.timestamp and log.timestamp <= end]

        return sorted(results, key=lambda x: (x.timestamp or datetime.min, x.source_line))

    def search_logs_text(self, pattern: str, case_sensitive: bool = False) -> list[LogEntry]:
        """
        Search logs by text pattern (substring match).
        For regex, use the log_loader.search_logs function.
        """
        if not case_sensitive:
            pattern = pattern.lower()

        results = []
        for log in self.logs:
            text = log.message if case_sensitive else log.message.lower()
            if pattern in text:
                results.append(log)

        return results


def kpi_to_evidence(kpi: KPIReading, source_file: str = "kpi.csv") -> Evidence:
    """Convert a KPI reading to an Evidence object."""
    snippet = f"{kpi.metric_name}={kpi.value:.2f}"
    if kpi.node:
        snippet += f" node={kpi.node}"
    if kpi.cell:
        snippet += f" cell={kpi.cell}"

    entities = []
    if kpi.node:
        entities.append(kpi.node)
    if kpi.cell:
        entities.append(kpi.cell)

    return Evidence(
        evidence_id=f"kpi-{source_file}-row{kpi.source_row}",
        source=EvidenceSource.KPI,
        pointer=f"{source_file}:row {kpi.source_row}",
        snippet=snippet[:200],
        timestamp=kpi.timestamp,
        entities=entities,
    )


def alarm_to_evidence(alarm: Alarm, source_file: str = "alarms.jsonl") -> Evidence:
    """Convert an Alarm to an Evidence object."""
    snippet = f"{alarm.alarm_type} ({alarm.severity.value})"
    if alarm.description:
        snippet += f": {alarm.description[:100]}"

    entities = []
    if alarm.node:
        entities.append(alarm.node)
    if alarm.cell:
        entities.append(alarm.cell)

    return Evidence(
        evidence_id=f"alarm-{source_file}-line{alarm.source_line}",
        source=EvidenceSource.ALARM,
        pointer=f"{source_file}:line {alarm.source_line}",
        snippet=snippet[:200],
        timestamp=alarm.timestamp,
        entities=entities,
    )


def log_to_evidence(log: LogEntry, source_file: str = "logs.txt") -> Evidence:
    """Convert a LogEntry to an Evidence object."""
    snippet = log.message[:200]

    return Evidence(
        evidence_id=f"log-{source_file}-line{log.source_line}",
        source=EvidenceSource.LOG,
        pointer=f"{source_file}:line {log.source_line}",
        snippet=snippet,
        timestamp=log.timestamp,
        entities=[],  # Would need NER to extract these reliably
    )
