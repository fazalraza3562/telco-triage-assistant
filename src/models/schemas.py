"""
Core data models for TelcoTriage.

These schemas define the structure for telemetry data (KPIs, alarms, logs)
and the incident/evidence objects used throughout the triage pipeline.
"""
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class EvidenceSource(str, Enum):
    KPI = "kpi"
    ALARM = "alarm"
    LOG = "log"
    PLAYBOOK = "playbook"


class Severity(str, Enum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    WARNING = "warning"
    INFO = "info"


# Raw telemetry models

class KPIReading(BaseModel):
    """Single KPI measurement from time-series data."""
    timestamp: datetime
    metric_name: str
    value: float
    node: Optional[str] = None
    cell: Optional[str] = None

    # For tracking where this came from in source file
    source_row: Optional[int] = None


class Alarm(BaseModel):
    """Network alarm event."""
    timestamp: datetime
    alarm_type: str
    node: Optional[str] = None
    cell: Optional[str] = None
    severity: Severity = Severity.WARNING
    description: Optional[str] = None

    source_line: Optional[int] = None


class LogEntry(BaseModel):
    """Single log line, parsed."""
    timestamp: Optional[datetime] = None
    message: str
    level: Optional[str] = None  # ERROR, WARN, INFO, etc.
    source: Optional[str] = None  # component or service name

    source_line: int


# Evidence and incident models

class Evidence(BaseModel):
    """
    A piece of evidence supporting (or contradicting) a hypothesis.

    Every claim in a triage report must reference one or more Evidence objects.
    This is how we track whether statements are grounded or hallucinated.
    """
    evidence_id: str
    source: EvidenceSource
    pointer: str = Field(description="Row number, line number, or doc+section reference")
    snippet: str = Field(max_length=200, description="Short excerpt from the source")
    timestamp: Optional[datetime] = None

    # Optional: entities mentioned in this evidence
    entities: list[str] = Field(default_factory=list)


class Hypothesis(BaseModel):
    """
    A possible explanation for the incident.

    Confidence should be between 0 and 1. If evidence is weak or conflicting,
    keep confidence low and note what additional data would help.
    """
    label: str  # e.g. "congestion", "link_flap", "misconfiguration"
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    evidence_ids: list[str]  # must not be empty unless explicitly "needs more data"

    # If we can't be certain, say what would help
    needs_more_data: Optional[str] = None


class NextCheck(BaseModel):
    """
    A verification step the operator should perform.

    Could be a CLI command, a query, or a manual check.
    """
    step: str
    command_or_query: Optional[str] = None
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)


class Incident(BaseModel):
    """
    Complete incident record with triage results.

    This is the main output of the triage pipeline. Every hypothesis and
    recommended action must be backed by evidence from the evidence_pool.
    """
    incident_id: str
    start_time: datetime
    end_time: datetime

    # Affected entities
    entities: list[str] = Field(default_factory=list, description="Nodes, cells, sites involved")

    # What triggered the incident
    symptoms: list[str] = Field(default_factory=list, description="Observed anomalies and alarms")

    # Triage output
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    next_checks: list[NextCheck] = Field(default_factory=list)

    # All evidence used (for verification and hallucination detection)
    evidence_pool: list[Evidence] = Field(default_factory=list)

    # Human-readable summary
    summary: str = ""

    def get_evidence_by_id(self, evidence_id: str) -> Optional[Evidence]:
        """Look up evidence by ID."""
        for e in self.evidence_pool:
            if e.evidence_id == evidence_id:
                return e
        return None

    def validate_citations(self) -> tuple[int, int, list[str]]:
        """
        Check that all cited evidence IDs actually exist.

        Returns (valid_count, invalid_count, list_of_missing_ids)
        """
        valid_ids = {e.evidence_id for e in self.evidence_pool}

        all_cited = set()
        for h in self.hypotheses:
            all_cited.update(h.evidence_ids)
        for nc in self.next_checks:
            all_cited.update(nc.evidence_ids)

        missing = [eid for eid in all_cited if eid not in valid_ids]
        valid = len(all_cited) - len(missing)

        return valid, len(missing), missing
