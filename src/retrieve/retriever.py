"""
Evidence retriever for incident triage.

Given an incident (time window, entities), retrieves relevant evidence
from KPIs, alarms, and logs.
"""
from datetime import timedelta

from src.models import Incident, Evidence
from .evidence_store import (
    EvidenceStore,
    kpi_to_evidence,
    alarm_to_evidence,
    log_to_evidence,
)


class IncidentRetriever:
    """
    Retrieves evidence relevant to a given incident.

    Uses time-window and entity-based filtering to find related telemetry.
    """

    def __init__(
        self,
        store: EvidenceStore,
        kpi_file: str = "kpi.csv",
        alarm_file: str = "alarms.jsonl",
        log_file: str = "logs.txt",
    ):
        self.store = store
        self.kpi_file = kpi_file
        self.alarm_file = alarm_file
        self.log_file = log_file

    def retrieve(
        self,
        incident: Incident,
        time_buffer: timedelta = timedelta(minutes=5),
        max_kpis: int = 50,
        max_alarms: int = 20,
        max_logs: int = 30,
    ) -> list[Evidence]:
        """
        Retrieve evidence relevant to an incident.

        Args:
            incident: The incident to find evidence for
            time_buffer: Extra time to search before/after incident window
            max_kpis: Maximum KPI evidence items to return
            max_alarms: Maximum alarm evidence items
            max_logs: Maximum log evidence items

        Returns:
            List of Evidence objects
        """
        start = incident.start_time - time_buffer
        end = incident.end_time + time_buffer
        entities = incident.entities if incident.entities else None

        evidence = []

        # Get KPI evidence
        kpis = self.store.query_kpis(start=start, end=end, entities=entities)
        for kpi in kpis[:max_kpis]:
            evidence.append(kpi_to_evidence(kpi, self.kpi_file))

        # Get alarm evidence
        alarms = self.store.query_alarms(start=start, end=end, entities=entities)
        for alarm in alarms[:max_alarms]:
            evidence.append(alarm_to_evidence(alarm, self.alarm_file))

        # Get log evidence
        # For logs, we search by entity names as keywords
        keywords = list(entities) if entities else None
        logs = self.store.query_logs(start=start, end=end, keywords=keywords)

        # Also get ERROR/WARN logs in the time window
        error_logs = self.store.query_logs(start=start, end=end, level="ERROR")
        warn_logs = self.store.query_logs(start=start, end=end, level="WARNING")

        # Combine and dedupe
        all_logs = {log.source_line: log for log in logs}
        for log in error_logs + warn_logs:
            all_logs[log.source_line] = log

        log_list = sorted(all_logs.values(), key=lambda x: (x.timestamp or x.source_line))
        for log in log_list[:max_logs]:
            evidence.append(log_to_evidence(log, self.log_file))

        return evidence

    def retrieve_for_hypothesis(
        self,
        incident: Incident,
        hypothesis_label: str,
    ) -> list[Evidence]:
        """
        Retrieve evidence specifically relevant to a hypothesis.

        Different hypothesis types benefit from different evidence:
        - congestion: throughput, latency, queue metrics
        - link_flap: interface up/down alarms, error counters
        - misconfiguration: config change logs, parameter alarms
        """
        start = incident.start_time - timedelta(minutes=10)
        end = incident.end_time + timedelta(minutes=5)

        evidence = []

        # Hypothesis-specific metrics and alarm types
        relevance_map = {
            "congestion": {
                "metrics": ["throughput", "latency", "packet_loss", "utilization", "queue"],
                "alarms": ["congestion", "overload", "threshold", "capacity"],
                "log_patterns": ["congestion", "overload", "queue", "drop"],
            },
            "link_flap": {
                "metrics": ["link_status", "error_rate", "crc_errors", "interface"],
                "alarms": ["link_down", "link_up", "flap", "interface"],
                "log_patterns": ["link", "interface", "down", "up", "flap"],
            },
            "misconfiguration": {
                "metrics": ["config", "parameter"],
                "alarms": ["config", "mismatch", "invalid", "parameter"],
                "log_patterns": ["config", "changed", "mismatch", "invalid", "parameter"],
            },
            "partial_outage": {
                "metrics": ["availability", "reachability", "success_rate"],
                "alarms": ["unreachable", "timeout", "failure", "outage"],
                "log_patterns": ["unreachable", "timeout", "failed", "outage", "down"],
            },
            "maintenance": {
                "metrics": [],
                "alarms": ["maintenance", "scheduled", "planned"],
                "log_patterns": ["maintenance", "scheduled", "upgrade", "restart"],
            },
        }

        hints = relevance_map.get(hypothesis_label.lower(), {})

        # Query with hypothesis-specific filters
        if hints.get("metrics"):
            for metric_pattern in hints["metrics"]:
                kpis = self.store.query_kpis(start=start, end=end)
                for kpi in kpis:
                    if metric_pattern.lower() in kpi.metric_name.lower():
                        evidence.append(kpi_to_evidence(kpi, self.kpi_file))

        if hints.get("alarms"):
            alarms = self.store.query_alarms(start=start, end=end)
            for alarm in alarms:
                for pattern in hints["alarms"]:
                    if pattern.lower() in alarm.alarm_type.lower():
                        evidence.append(alarm_to_evidence(alarm, self.alarm_file))
                        break

        if hints.get("log_patterns"):
            for pattern in hints["log_patterns"]:
                logs = self.store.search_logs_text(pattern)
                for log in logs:
                    if log.timestamp and start <= log.timestamp <= end:
                        evidence.append(log_to_evidence(log, self.log_file))

        # Dedupe by evidence_id
        seen = set()
        unique = []
        for e in evidence:
            if e.evidence_id not in seen:
                seen.add(e.evidence_id)
                unique.append(e)

        return unique
