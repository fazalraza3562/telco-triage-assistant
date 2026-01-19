"""Tests for triage engine."""
from datetime import datetime

import pytest

from src.models import Incident, Evidence, EvidenceSource
from src.triage import TriageEngine


class TestTriageEngine:
    def test_generates_hypothesis_from_congestion_evidence(self):
        engine = TriageEngine()

        incident = Incident(
            incident_id="TEST-001",
            start_time=datetime(2024, 3, 15, 10, 0, 0),
            end_time=datetime(2024, 3, 15, 10, 30, 0),
            entities=["router-01"],
            evidence_pool=[
                Evidence(
                    evidence_id="kpi-001",
                    source=EvidenceSource.KPI,
                    pointer="kpi.csv:row 10",
                    snippet="throughput_mbps=300 (dropped from 800)",
                    timestamp=datetime(2024, 3, 15, 10, 5, 0),
                ),
                Evidence(
                    evidence_id="alarm-001",
                    source=EvidenceSource.ALARM,
                    pointer="alarms.jsonl:line 1",
                    snippet="congestion_detected: high utilization",
                    timestamp=datetime(2024, 3, 15, 10, 6, 0),
                ),
                Evidence(
                    evidence_id="log-001",
                    source=EvidenceSource.LOG,
                    pointer="logs.txt:line 15",
                    snippet="queue full, packets dropped",
                    timestamp=datetime(2024, 3, 15, 10, 7, 0),
                ),
            ],
        )

        result = engine.analyze(incident)

        assert len(result.hypotheses) > 0
        # Should identify congestion
        labels = [h.label for h in result.hypotheses]
        assert "congestion" in labels

        # Top hypothesis should have evidence
        top = result.hypotheses[0]
        assert len(top.evidence_ids) > 0

    def test_no_evidence_returns_unknown(self):
        engine = TriageEngine()

        incident = Incident(
            incident_id="TEST-002",
            start_time=datetime(2024, 3, 15, 10, 0, 0),
            end_time=datetime(2024, 3, 15, 10, 30, 0),
            entities=["router-01"],
            evidence_pool=[],
        )

        result = engine.analyze(incident)

        assert len(result.hypotheses) == 1
        assert result.hypotheses[0].label == "unknown"
        assert result.hypotheses[0].needs_more_data is not None

    def test_generates_next_checks(self):
        engine = TriageEngine()

        incident = Incident(
            incident_id="TEST-003",
            start_time=datetime(2024, 3, 15, 10, 0, 0),
            end_time=datetime(2024, 3, 15, 10, 30, 0),
            entities=["router-01", "cell-01"],
            evidence_pool=[
                Evidence(
                    evidence_id="alarm-001",
                    source=EvidenceSource.ALARM,
                    pointer="alarms.jsonl:line 1",
                    snippet="link_down: interface went down",
                    timestamp=datetime(2024, 3, 15, 10, 5, 0),
                ),
            ],
        )

        result = engine.analyze(incident)

        assert len(result.next_checks) > 0
        # Each check should have a step and rationale
        for check in result.next_checks:
            assert check.step
            assert check.rationale

    def test_summary_generated(self):
        engine = TriageEngine()

        incident = Incident(
            incident_id="TEST-004",
            start_time=datetime(2024, 3, 15, 10, 0, 0),
            end_time=datetime(2024, 3, 15, 10, 30, 0),
            entities=["router-01"],
            symptoms=["High latency detected"],
            evidence_pool=[
                Evidence(
                    evidence_id="kpi-001",
                    source=EvidenceSource.KPI,
                    pointer="kpi.csv:row 5",
                    snippet="latency_ms=150",
                    timestamp=datetime(2024, 3, 15, 10, 5, 0),
                ),
            ],
        )

        result = engine.analyze(incident)

        assert result.summary
        assert "router-01" in result.summary
