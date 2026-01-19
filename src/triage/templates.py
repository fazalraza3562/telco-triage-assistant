"""
Template-based hypothesis and next-check generators.

These templates encode common patterns we see in network incidents.
Each template has trigger conditions and generates hypotheses/checks
when those conditions are met in the evidence.
"""

# Maps hypothesis label to conditions and reasoning templates
HYPOTHESIS_TEMPLATES = {
    "congestion": {
        "description": "Network congestion causing performance degradation",
        "triggers": {
            # Metric patterns that suggest congestion
            "metrics": ["throughput", "latency", "packet_loss", "utilization", "queue", "drop"],
            # Alarm types
            "alarms": ["congestion", "threshold", "overload", "capacity", "high_utilization"],
            # Log keywords
            "logs": ["congestion", "queue full", "buffer", "drop", "overload"],
        },
        "reasoning_template": (
            "Evidence suggests congestion: {metric_evidence}. "
            "{alarm_evidence}"
            "High utilization or queue buildup typically indicates the network segment "
            "is operating beyond its capacity."
        ),
        "base_confidence": 0.6,
        "confidence_boost_per_evidence": 0.05,
        "max_confidence": 0.9,
    },
    "link_flap": {
        "description": "Unstable link causing intermittent connectivity",
        "triggers": {
            "metrics": ["link_status", "interface", "error_count", "crc"],
            "alarms": ["link_down", "link_up", "flap", "interface", "port"],
            "logs": ["link down", "link up", "interface", "carrier", "flapping"],
        },
        "reasoning_template": (
            "Link instability detected: {alarm_evidence}. "
            "Rapid link state changes (flapping) can cause routing reconvergence, "
            "packet loss, and service degradation."
        ),
        "base_confidence": 0.65,
        "confidence_boost_per_evidence": 0.08,
        "max_confidence": 0.95,
    },
    "misconfiguration": {
        "description": "Configuration error causing service issues",
        "triggers": {
            "metrics": ["config", "parameter", "setting"],
            "alarms": ["config", "mismatch", "invalid", "unsupported", "rejected"],
            "logs": ["config", "invalid", "mismatch", "rejected", "unsupported", "parameter"],
        },
        "reasoning_template": (
            "Configuration issue suspected: {log_evidence}. "
            "Recent configuration changes or parameter mismatches can cause "
            "unexpected service behavior."
        ),
        "base_confidence": 0.5,
        "confidence_boost_per_evidence": 0.1,
        "max_confidence": 0.85,
    },
    "partial_outage": {
        "description": "Partial service outage affecting subset of users/cells",
        "triggers": {
            "metrics": ["availability", "reachability", "success_rate", "failure_rate"],
            "alarms": ["unreachable", "timeout", "failure", "outage", "unavailable"],
            "logs": ["unreachable", "timeout", "connection refused", "failed", "unavailable"],
        },
        "reasoning_template": (
            "Partial outage indicators: {alarm_evidence}. "
            "{metric_evidence}"
            "Subset of services or cells appear to be experiencing failures."
        ),
        "base_confidence": 0.55,
        "confidence_boost_per_evidence": 0.07,
        "max_confidence": 0.9,
    },
    "maintenance_window": {
        "description": "Planned maintenance activity causing expected degradation",
        "triggers": {
            "metrics": [],
            "alarms": ["maintenance", "scheduled", "planned", "upgrade"],
            "logs": ["maintenance", "scheduled", "upgrade", "restart", "reboot", "patch"],
        },
        "reasoning_template": (
            "Maintenance activity detected: {log_evidence}. "
            "Impact may be expected as part of planned work. "
            "Verify against change calendar."
        ),
        "base_confidence": 0.7,
        "confidence_boost_per_evidence": 0.1,
        "max_confidence": 0.95,
    },
    "hardware_failure": {
        "description": "Hardware component failure",
        "triggers": {
            "metrics": ["temperature", "fan", "power", "memory", "cpu"],
            "alarms": ["hardware", "failure", "fault", "temperature", "fan", "power", "memory"],
            "logs": ["hardware", "failure", "fault", "error", "failed", "temperature", "parity"],
        },
        "reasoning_template": (
            "Hardware issue indicators: {alarm_evidence}. "
            "Physical component failures require on-site intervention."
        ),
        "base_confidence": 0.6,
        "confidence_boost_per_evidence": 0.1,
        "max_confidence": 0.9,
    },
}


# Next checks mapped by hypothesis type
NEXT_CHECK_TEMPLATES = {
    "congestion": [
        {
            "step": "Check current traffic levels",
            "command": "show interface utilization | include {entity}",
            "rationale": "Verify if congestion is ongoing or has cleared",
        },
        {
            "step": "Review traffic patterns",
            "command": "show traffic history {entity} last 1h",
            "rationale": "Identify if this is a recurring pattern or one-time spike",
        },
        {
            "step": "Check queue drops",
            "command": "show qos statistics {entity}",
            "rationale": "Confirm packets are being dropped due to queue overflow",
        },
        {
            "step": "Identify top talkers",
            "command": "show flow top-n 10 interface {entity}",
            "rationale": "Find which flows are consuming bandwidth",
        },
    ],
    "link_flap": [
        {
            "step": "Check current link state",
            "command": "show interface {entity} status",
            "rationale": "Verify link is currently stable",
        },
        {
            "step": "Review link event history",
            "command": "show logging | include {entity}",
            "rationale": "Count how many flaps occurred and look for patterns",
        },
        {
            "step": "Check physical layer errors",
            "command": "show interface {entity} counters errors",
            "rationale": "High error counts may indicate cabling or transceiver issues",
        },
        {
            "step": "Verify remote end status",
            "command": "Check with NOC if remote end reports similar issues",
            "rationale": "Problem may be on the far end of the link",
        },
    ],
    "misconfiguration": [
        {
            "step": "Review recent config changes",
            "command": "show configuration history last 24h",
            "rationale": "Identify what changed before the incident started",
        },
        {
            "step": "Compare with known-good config",
            "command": "diff running-config baseline-config",
            "rationale": "Spot unexpected differences",
        },
        {
            "step": "Check for config sync issues",
            "command": "show configuration synchronization status",
            "rationale": "Verify configs are consistent across redundant nodes",
        },
    ],
    "partial_outage": [
        {
            "step": "Identify affected scope",
            "command": "show service status | include down",
            "rationale": "Determine which services/cells are impacted",
        },
        {
            "step": "Check upstream dependencies",
            "command": "ping -source {entity} upstream-node",
            "rationale": "Verify connectivity to upstream components",
        },
        {
            "step": "Review service logs",
            "command": "show logs service-name | last 100",
            "rationale": "Look for specific error messages",
        },
    ],
    "maintenance_window": [
        {
            "step": "Verify maintenance schedule",
            "command": "Check change management system for scheduled work",
            "rationale": "Confirm this matches a planned activity",
        },
        {
            "step": "Contact maintenance team",
            "command": "Call/message the team performing the work",
            "rationale": "Get status update and expected completion time",
        },
    ],
    "hardware_failure": [
        {
            "step": "Check hardware health",
            "command": "show environment all",
            "rationale": "Review temperature, power, fan status",
        },
        {
            "step": "Check system logs for hardware errors",
            "command": "show logging | include hardware|error|fault",
            "rationale": "Find specific failure messages",
        },
        {
            "step": "Prepare for failover if applicable",
            "command": "show redundancy status",
            "rationale": "Verify standby is ready if primary needs to be taken offline",
        },
    ],
    "unknown": [
        {
            "step": "Gather more data",
            "command": "Collect extended logs and metrics for deeper analysis",
            "rationale": "Insufficient evidence to determine root cause",
        },
        {
            "step": "Escalate to SME",
            "command": "Page on-call engineer with incident details",
            "rationale": "Expert review needed when automated analysis is inconclusive",
        },
    ],
}
