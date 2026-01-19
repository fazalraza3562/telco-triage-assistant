"""
Incident builder: correlates anomalies and alarms into incidents.

The basic idea is to cluster anomalies/alarms that occur close together in time
and affect the same entities (nodes, cells). Each cluster becomes an incident.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Sequence
from uuid import uuid4

from src.models import Alarm, Incident
from .anomaly import AnomalyPoint


def build_incidents(
    anomalies: Sequence[AnomalyPoint],
    alarms: Sequence[Alarm],
    time_window: timedelta = timedelta(minutes=15),
    min_events: int = 2,
) -> list[Incident]:
    """
    Group anomalies and alarms into incidents.

    Two events belong to the same incident if:
    1. They occur within time_window of each other, AND
    2. They share at least one entity (node or cell), OR one has no entity specified

    Args:
        anomalies: Detected KPI anomalies
        alarms: Alarm events
        time_window: Max time gap between events in same incident
        min_events: Minimum events required to form an incident

    Returns:
        List of Incident objects (without triage details yet)
    """
    # Convert everything to a common event format for clustering
    events = []

    for a in anomalies:
        events.append({
            "timestamp": a.timestamp,
            "type": "anomaly",
            "metric": a.metric_name,
            "node": a.node,
            "cell": a.cell,
            "source_row": a.source_row,
            "description": f"Anomaly in {a.metric_name}: {a.value:.2f} (z={a.z_score:.1f})",
        })

    for a in alarms:
        events.append({
            "timestamp": a.timestamp,
            "type": "alarm",
            "alarm_type": a.alarm_type,
            "node": a.node,
            "cell": a.cell,
            "source_line": a.source_line,
            "severity": a.severity.value,
            "description": f"Alarm: {a.alarm_type} ({a.severity.value})",
        })

    if not events:
        return []

    # Sort by timestamp
    events.sort(key=lambda x: x["timestamp"])

    # Simple clustering: greedy approach
    clusters: list[list[dict]] = []

    for event in events:
        merged = False

        for cluster in clusters:
            # Check if this event fits in the cluster
            if can_merge(event, cluster, time_window):
                cluster.append(event)
                merged = True
                break

        if not merged:
            clusters.append([event])

    # Convert clusters to incidents
    incidents = []

    for cluster in clusters:
        if len(cluster) < min_events:
            continue

        incident = cluster_to_incident(cluster)
        incidents.append(incident)

    return incidents


def can_merge(event: dict, cluster: list[dict], time_window: timedelta) -> bool:
    """Check if event can be merged into an existing cluster."""
    # Time check: must be within window of at least one event in cluster
    time_match = False
    for c_event in cluster:
        if abs(event["timestamp"] - c_event["timestamp"]) <= time_window:
            time_match = True
            break

    if not time_match:
        return False

    # Entity check: must share node or cell (or one is unspecified)
    event_entities = get_entities(event)
    cluster_entities = set()
    for c_event in cluster:
        cluster_entities.update(get_entities(c_event))

    # If either has no entities, allow merge (could be related)
    if not event_entities or not cluster_entities:
        return True

    # Otherwise need at least one common entity
    return bool(event_entities & cluster_entities)


def get_entities(event: dict) -> set[str]:
    """Extract entity identifiers from an event."""
    entities = set()
    if event.get("node"):
        entities.add(f"node:{event['node']}")
    if event.get("cell"):
        entities.add(f"cell:{event['cell']}")
    return entities


def cluster_to_incident(cluster: list[dict]) -> Incident:
    """Convert a cluster of events into an Incident object."""
    timestamps = [e["timestamp"] for e in cluster]
    start = min(timestamps)
    end = max(timestamps)

    # Collect all entities
    entities = set()
    for event in cluster:
        if event.get("node"):
            entities.add(event["node"])
        if event.get("cell"):
            entities.add(event["cell"])

    # Collect symptoms
    symptoms = []
    for event in cluster:
        symptoms.append(event["description"])

    incident_id = f"INC-{start.strftime('%Y%m%d%H%M')}-{uuid4().hex[:6]}"

    return Incident(
        incident_id=incident_id,
        start_time=start,
        end_time=end,
        entities=sorted(entities),
        symptoms=symptoms,
    )
