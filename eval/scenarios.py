"""
Scenario generator for evaluation.

Creates synthetic telemetry data with known ground-truth labels.
Each scenario simulates a specific type of incident so we can
measure how well the triage engine identifies it.
"""
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from src.models import KPIReading, Alarm, LogEntry, Severity


@dataclass
class Scenario:
    """A test scenario with generated data and ground truth."""
    name: str
    ground_truth_label: str
    description: str
    kpis: list[KPIReading]
    alarms: list[Alarm]
    logs: list[LogEntry]
    incident_start: datetime
    incident_end: datetime
    affected_entities: list[str]


# Scenario type registry
SCENARIO_TYPES = ["congestion", "link_flap", "misconfiguration", "partial_outage", "maintenance_window"]


def generate_scenario(scenario_type: str, seed: int | None = None) -> Scenario:
    """
    Generate a test scenario of the given type.

    Uses deterministic random seed for reproducibility.
    """
    if seed is not None:
        random.seed(seed)

    generators: dict[str, Callable] = {
        "congestion": _generate_congestion_scenario,
        "link_flap": _generate_link_flap_scenario,
        "misconfiguration": _generate_misconfiguration_scenario,
        "partial_outage": _generate_partial_outage_scenario,
        "maintenance_window": _generate_maintenance_scenario,
    }

    if scenario_type not in generators:
        raise ValueError(f"Unknown scenario type: {scenario_type}. Valid types: {list(generators.keys())}")

    return generators[scenario_type]()


def _base_time() -> datetime:
    """Get a base timestamp for scenario generation."""
    return datetime(2024, 3, 15, 10, 0, 0)


def _generate_normal_kpis(
    node: str,
    cell: str,
    start: datetime,
    duration_minutes: int,
    interval_seconds: int = 60,
) -> list[KPIReading]:
    """Generate normal baseline KPI data."""
    kpis = []
    current = start
    row = 1

    while current < start + timedelta(minutes=duration_minutes):
        # Throughput - normal around 800 Mbps
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="throughput_mbps",
            value=800 + random.gauss(0, 20),
            node=node,
            cell=cell,
            source_row=row,
        ))
        row += 1

        # Latency - normal around 10ms
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="latency_ms",
            value=10 + random.gauss(0, 1),
            node=node,
            cell=cell,
            source_row=row,
        ))
        row += 1

        # Packet loss - normal near 0%
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="packet_loss_pct",
            value=max(0, 0.1 + random.gauss(0, 0.05)),
            node=node,
            cell=cell,
            source_row=row,
        ))
        row += 1

        current += timedelta(seconds=interval_seconds)

    return kpis


def _generate_congestion_scenario() -> Scenario:
    """
    Congestion scenario: high utilization causing throughput drop and latency spike.
    """
    node = "router-core-01"
    cell = "cell-north-12"
    base = _base_time()

    # Normal period before incident
    kpis = _generate_normal_kpis(node, cell, base, duration_minutes=30)
    row_counter = len(kpis) + 1

    # Incident period: congestion kicks in
    incident_start = base + timedelta(minutes=30)
    current = incident_start

    for i in range(20):  # 20 minutes of congestion
        # Throughput drops
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="throughput_mbps",
            value=300 + random.gauss(0, 50),  # Dropped from 800 to 300
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1

        # Latency spikes
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="latency_ms",
            value=150 + random.gauss(0, 30),  # Spiked from 10 to 150
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1

        # Packet loss increases
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="packet_loss_pct",
            value=5 + random.gauss(0, 1),  # Increased from 0.1 to 5%
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1

        # Utilization high
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="utilization_pct",
            value=95 + random.gauss(0, 2),
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1

        current += timedelta(minutes=1)

    incident_end = current

    # Alarms
    alarms = [
        Alarm(
            timestamp=incident_start + timedelta(minutes=2),
            alarm_type="high_utilization_threshold",
            node=node,
            cell=cell,
            severity=Severity.MAJOR,
            description="Interface utilization exceeded 90%",
            source_line=1,
        ),
        Alarm(
            timestamp=incident_start + timedelta(minutes=5),
            alarm_type="congestion_detected",
            node=node,
            cell=cell,
            severity=Severity.MAJOR,
            description="Traffic congestion detected on uplink",
            source_line=2,
        ),
        Alarm(
            timestamp=incident_start + timedelta(minutes=8),
            alarm_type="packet_drop_threshold",
            node=node,
            cell=cell,
            severity=Severity.WARNING,
            description="Packet drop rate exceeded threshold",
            source_line=3,
        ),
    ]

    # Logs
    logs = [
        LogEntry(
            timestamp=incident_start + timedelta(minutes=1),
            message=f"WARNING: Queue depth increasing on {node} interface Gi0/1",
            level="WARNING",
            source="qos_monitor",
            source_line=1,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(minutes=3),
            message=f"ERROR: Buffer overflow on {node}, packets dropped",
            level="ERROR",
            source="interface_mgr",
            source_line=2,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(minutes=6),
            message=f"WARNING: Congestion avoidance active on {cell}",
            level="WARNING",
            source="traffic_mgr",
            source_line=3,
        ),
    ]

    return Scenario(
        name="congestion_scenario_01",
        ground_truth_label="congestion",
        description="Network congestion due to traffic spike causing throughput degradation",
        kpis=kpis,
        alarms=alarms,
        logs=logs,
        incident_start=incident_start,
        incident_end=incident_end,
        affected_entities=[node, cell],
    )


def _generate_link_flap_scenario() -> Scenario:
    """
    Link flap scenario: interface going up/down repeatedly.
    """
    node = "switch-access-05"
    cell = "cell-east-08"
    base = _base_time()

    kpis = _generate_normal_kpis(node, cell, base, duration_minutes=30)
    row_counter = len(kpis) + 1

    incident_start = base + timedelta(minutes=30)

    # During link flap, metrics become erratic
    current = incident_start
    for i in range(15):
        # Link status alternates
        link_up = (i % 3) != 0  # Down every third interval
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="link_status",
            value=1.0 if link_up else 0.0,
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1

        # Error counters increase
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="interface_errors",
            value=50 + i * 10,
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1

        current += timedelta(minutes=1)

    incident_end = current

    # Alarms - multiple link up/down events
    alarms = []
    flap_time = incident_start
    for i in range(5):
        alarms.append(Alarm(
            timestamp=flap_time,
            alarm_type="link_down",
            node=node,
            cell=cell,
            severity=Severity.CRITICAL,
            description=f"Interface Gi0/24 went down",
            source_line=i * 2 + 1,
        ))
        alarms.append(Alarm(
            timestamp=flap_time + timedelta(seconds=30),
            alarm_type="link_up",
            node=node,
            cell=cell,
            severity=Severity.INFO,
            description=f"Interface Gi0/24 came up",
            source_line=i * 2 + 2,
        ))
        flap_time += timedelta(minutes=2)

    logs = [
        LogEntry(
            timestamp=incident_start,
            message=f"CRITICAL: {node} Gi0/24 link down detected",
            level="CRITICAL",
            source="interface_mgr",
            source_line=1,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(seconds=30),
            message=f"INFO: {node} Gi0/24 link restored",
            level="INFO",
            source="interface_mgr",
            source_line=2,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(minutes=5),
            message=f"WARNING: Interface flapping detected on {node}, dampening applied",
            level="WARNING",
            source="interface_mgr",
            source_line=3,
        ),
    ]

    return Scenario(
        name="link_flap_scenario_01",
        ground_truth_label="link_flap",
        description="Interface flapping causing intermittent connectivity",
        kpis=kpis,
        alarms=alarms,
        logs=logs,
        incident_start=incident_start,
        incident_end=incident_end,
        affected_entities=[node, cell],
    )


def _generate_misconfiguration_scenario() -> Scenario:
    """
    Misconfiguration scenario: config change causes service issues.
    """
    node = "router-edge-03"
    cell = "cell-west-15"
    base = _base_time()

    kpis = _generate_normal_kpis(node, cell, base, duration_minutes=30)
    row_counter = len(kpis) + 1

    incident_start = base + timedelta(minutes=30)

    # After config change, some metrics go wrong
    current = incident_start
    for i in range(10):
        # Routing errors appear
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="routing_errors",
            value=20 + i * 5,
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1
        current += timedelta(minutes=1)

    incident_end = current

    alarms = [
        Alarm(
            timestamp=incident_start - timedelta(minutes=2),
            alarm_type="config_change",
            node=node,
            severity=Severity.INFO,
            description="Configuration change applied by admin",
            source_line=1,
        ),
        Alarm(
            timestamp=incident_start + timedelta(minutes=1),
            alarm_type="route_mismatch",
            node=node,
            cell=cell,
            severity=Severity.MAJOR,
            description="BGP route mismatch detected",
            source_line=2,
        ),
        Alarm(
            timestamp=incident_start + timedelta(minutes=3),
            alarm_type="parameter_invalid",
            node=node,
            severity=Severity.WARNING,
            description="Invalid MTU configuration on interface",
            source_line=3,
        ),
    ]

    logs = [
        LogEntry(
            timestamp=incident_start - timedelta(minutes=2),
            message=f"INFO: Configuration changed on {node} by user admin",
            level="INFO",
            source="config_mgr",
            source_line=1,
        ),
        LogEntry(
            timestamp=incident_start,
            message=f"ERROR: BGP session reset due to configuration mismatch on {node}",
            level="ERROR",
            source="bgp",
            source_line=2,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(minutes=2),
            message=f"WARNING: MTU mismatch causing fragmentation on {node}",
            level="WARNING",
            source="interface_mgr",
            source_line=3,
        ),
    ]

    return Scenario(
        name="misconfiguration_scenario_01",
        ground_truth_label="misconfiguration",
        description="Configuration error causing routing issues",
        kpis=kpis,
        alarms=alarms,
        logs=logs,
        incident_start=incident_start,
        incident_end=incident_end,
        affected_entities=[node, cell],
    )


def _generate_partial_outage_scenario() -> Scenario:
    """
    Partial outage scenario: some services/cells unavailable.
    """
    node = "core-switch-01"
    cells = ["cell-south-01", "cell-south-02"]
    base = _base_time()

    kpis = []
    row_counter = 1

    # Generate KPIs for both cells
    for cell in cells:
        kpis.extend(_generate_normal_kpis(node, cell, base, duration_minutes=30))
        row_counter = len(kpis) + 1

    incident_start = base + timedelta(minutes=30)
    current = incident_start

    # Cell-south-01 goes down, cell-south-02 stays up
    for i in range(15):
        # Affected cell shows unavailability
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="availability_pct",
            value=0.0,
            node=node,
            cell="cell-south-01",
            source_row=row_counter,
        ))
        row_counter += 1

        # Other cell still fine
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="availability_pct",
            value=99.9,
            node=node,
            cell="cell-south-02",
            source_row=row_counter,
        ))
        row_counter += 1

        current += timedelta(minutes=1)

    incident_end = current

    alarms = [
        Alarm(
            timestamp=incident_start,
            alarm_type="cell_unreachable",
            node=node,
            cell="cell-south-01",
            severity=Severity.CRITICAL,
            description="Cell unreachable - no heartbeat",
            source_line=1,
        ),
        Alarm(
            timestamp=incident_start + timedelta(minutes=2),
            alarm_type="service_failure",
            node=node,
            cell="cell-south-01",
            severity=Severity.CRITICAL,
            description="Multiple services failing health checks",
            source_line=2,
        ),
    ]

    logs = [
        LogEntry(
            timestamp=incident_start,
            message=f"CRITICAL: Connection timeout to cell-south-01",
            level="CRITICAL",
            source="cell_monitor",
            source_line=1,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(minutes=1),
            message=f"ERROR: Health check failed for cell-south-01 services",
            level="ERROR",
            source="health_checker",
            source_line=2,
        ),
    ]

    return Scenario(
        name="partial_outage_scenario_01",
        ground_truth_label="partial_outage",
        description="Partial outage affecting cell-south-01",
        kpis=kpis,
        alarms=alarms,
        logs=logs,
        incident_start=incident_start,
        incident_end=incident_end,
        affected_entities=[node, "cell-south-01"],
    )


def _generate_maintenance_scenario() -> Scenario:
    """
    Maintenance window scenario: planned work causing expected disruption.
    """
    node = "router-core-02"
    cell = "cell-central-05"
    base = _base_time()

    kpis = _generate_normal_kpis(node, cell, base, duration_minutes=30)
    row_counter = len(kpis) + 1

    incident_start = base + timedelta(minutes=30)
    current = incident_start

    # During maintenance, node goes offline briefly
    for i in range(10):
        kpis.append(KPIReading(
            timestamp=current,
            metric_name="availability_pct",
            value=0.0 if i < 5 else 100.0,
            node=node,
            cell=cell,
            source_row=row_counter,
        ))
        row_counter += 1
        current += timedelta(minutes=1)

    incident_end = current

    alarms = [
        Alarm(
            timestamp=incident_start - timedelta(minutes=5),
            alarm_type="maintenance_scheduled",
            node=node,
            severity=Severity.INFO,
            description="Scheduled maintenance window starting",
            source_line=1,
        ),
        Alarm(
            timestamp=incident_start,
            alarm_type="node_offline",
            node=node,
            severity=Severity.WARNING,
            description="Node taken offline for maintenance",
            source_line=2,
        ),
        Alarm(
            timestamp=incident_start + timedelta(minutes=5),
            alarm_type="maintenance_completed",
            node=node,
            severity=Severity.INFO,
            description="Maintenance completed, node restored",
            source_line=3,
        ),
    ]

    logs = [
        LogEntry(
            timestamp=incident_start - timedelta(minutes=5),
            message=f"INFO: Scheduled maintenance starting on {node} per CHG-12345",
            level="INFO",
            source="maintenance_mgr",
            source_line=1,
        ),
        LogEntry(
            timestamp=incident_start,
            message=f"INFO: {node} restart initiated for software upgrade",
            level="INFO",
            source="system",
            source_line=2,
        ),
        LogEntry(
            timestamp=incident_start + timedelta(minutes=5),
            message=f"INFO: {node} boot completed, services restored",
            level="INFO",
            source="system",
            source_line=3,
        ),
    ]

    return Scenario(
        name="maintenance_scenario_01",
        ground_truth_label="maintenance_window",
        description="Planned maintenance causing expected downtime",
        kpis=kpis,
        alarms=alarms,
        logs=logs,
        incident_start=incident_start,
        incident_end=incident_end,
        affected_entities=[node, cell],
    )
