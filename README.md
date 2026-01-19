# TelcoTriage AI

An evidence-grounded assistant for network operations that turns telemetry (KPIs, alarms, logs) into incident triage reports.

## Problem

Network operations teams deal with massive amounts of telemetry data during incidents. When something goes wrong, engineers have to manually correlate KPIs, alarms, and logs to figure out what happened and why. This is slow, error-prone, and exhausting during critical outages.

Existing AI tools often produce plausible-sounding explanations that aren't actually supported by the data - "hallucinations" that can mislead engineers and waste time.

## Solution

TelcoTriage takes a different approach: **evidence-first analysis**. Every claim in a triage report must be backed by specific evidence from the telemetry data. If the system can't find evidence, it says "unknown" and recommends what data to collect - rather than making things up.

The system also includes an **evaluation harness** to measure hallucination rates and evidence coverage, so you can trust the results.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         TelcoTriage                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐                    │
│  │ KPI CSV  │   │ Alarms   │   │  Logs    │                    │
│  │          │   │ JSONL    │   │  .txt    │                    │
│  └────┬─────┘   └────┬─────┘   └────┬─────┘                    │
│       │              │              │                           │
│       └──────────────┼──────────────┘                           │
│                      ▼                                          │
│              ┌──────────────┐                                   │
│              │   Ingest     │  Parse & normalize                │
│              └──────┬───────┘                                   │
│                     │                                           │
│          ┌─────────┴─────────┐                                 │
│          ▼                   ▼                                  │
│  ┌──────────────┐   ┌──────────────┐                           │
│  │   Anomaly    │   │   Evidence   │                           │
│  │  Detection   │   │    Store     │                           │
│  └──────┬───────┘   └──────┬───────┘                           │
│         │                  │                                    │
│         ▼                  │                                    │
│  ┌──────────────┐          │                                    │
│  │   Incident   │          │                                    │
│  │   Builder    │──────────┤                                    │
│  └──────┬───────┘          │                                    │
│         │                  │                                    │
│         ▼                  ▼                                    │
│  ┌────────────────────────────────┐                            │
│  │         Retriever              │  Find relevant evidence    │
│  └──────────────┬─────────────────┘                            │
│                 │                                               │
│                 ▼                                               │
│  ┌────────────────────────────────┐                            │
│  │       Triage Engine            │  Generate hypotheses       │
│  │   (template-based matching)    │  with evidence citations   │
│  └──────────────┬─────────────────┘                            │
│                 │                                               │
│                 ▼                                               │
│  ┌────────────────────────────────┐                            │
│  │      Report Generator          │  Markdown + JSON           │
│  └────────────────────────────────┘                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

### Install

```bash
pip install -r requirements.txt
```

### Run Demo

```bash
python -m src demo
```

This runs the full pipeline on synthetic data and shows the results.

### Run on Your Data

```bash
python -m src triage \
    --kpi data/kpi.csv \
    --alarms data/alarms.jsonl \
    --logs data/logs.txt \
    --output reports/
```

### Run Evaluation

```bash
python -m src eval --output eval/
```

## Input Formats

### KPI CSV

```csv
timestamp,metric_name,value,node,cell
2024-03-15 10:00:00,throughput_mbps,812.5,router-01,cell-12
2024-03-15 10:00:00,latency_ms,9.8,router-01,cell-12
```

Required columns: `timestamp`, `metric_name`, `value`
Optional columns: `node`, `cell`

### Alarms JSONL

```json
{"timestamp": "2024-03-15T10:31:00", "alarm_type": "high_utilization", "node": "router-01", "severity": "major"}
{"timestamp": "2024-03-15T10:32:30", "alarm_type": "congestion_detected", "node": "router-01", "severity": "major"}
```

Required fields: `timestamp`, `alarm_type`
Optional fields: `node`, `cell`, `severity`, `description`

### Logs

Plain text, one line per entry. Timestamps are auto-detected.

```
2024-03-15 10:30:05 WARNING [qos_monitor] router-01 queue depth increasing
2024-03-15 10:31:12 ERROR [interface_mgr] router-01 buffer overflow detected
```

## Output Example

```markdown
# Incident Triage Report: INC-20240315-abc123

## Executive Summary

Incident affecting router-core-01, cell-north-12 starting at 2024-03-15 09:30.
Most likely cause: congestion (75% confidence).
Key symptoms: throughput drop, latency spike, packet loss.

## Analysis: Why This Likely Happened

### Hypothesis 1: Congestion (75% confidence)

Evidence suggests congestion: throughput_mbps=312.4, latency_ms=168.2.
Alarms: congestion_detected, high_utilization_threshold.
High utilization or queue buildup typically indicates the network segment
is operating beyond its capacity.

**Supporting evidence:**
- `kpi-kpi.csv-row22`: throughput_mbps=312.40 node=router-core-01...
- `alarm-alarms.jsonl-line2`: congestion_detected (major): Traffic congestion...

## What To Check Next

### 1. Check current traffic levels
```
show interface utilization | include router-core-01
```
*Rationale: Verify if congestion is ongoing or has cleared*
```

## Evaluation Results

Running `python -m src eval` produces metrics on the test scenarios:

| Metric | Value |
|--------|-------|
| Root Cause Accuracy | 80% |
| Evidence Coverage | 100% |
| Hallucination Rate | 0% |
| Calibration Rate | 80% |

The evaluation harness tests 5 scenario types:
- Congestion
- Link flap
- Misconfiguration
- Partial outage
- Maintenance window

## Project Structure

```
├── src/
│   ├── ingest/          # Data loaders (KPI, alarms, logs)
│   ├── detect/          # Anomaly detection, incident builder
│   ├── retrieve/        # Evidence store and retriever
│   ├── triage/          # Hypothesis generation, templates
│   ├── report/          # Markdown report generator
│   └── models/          # Pydantic schemas
├── data/                # Sample data files
├── playbooks/           # Troubleshooting runbooks
├── reports/             # Generated reports (gitignored)
├── eval/                # Evaluation harness
└── tests/               # Unit tests
```

## Key Design Decisions

**Why template-based triage instead of pure LLM?**
Templates give us control and interpretability. We know exactly why a hypothesis was generated because we can trace it to the matching evidence patterns. This is critical for trust in operations environments. LLM integration is possible later, but the template approach works well for common incident types.

**Why rolling z-score for anomaly detection?**
It's simple, interpretable, and good enough for most telco metrics. More sophisticated methods (isolation forest, etc.) can be added, but z-score catches the obvious cases and is easy to explain to operators.

**Why in-memory evidence store?**
For the MVP scale (thousands of events), in-memory is fast and simple. Vector search can be added later for larger datasets or semantic similarity queries.

## Future Work

- [ ] Vector search for semantic evidence retrieval
- [ ] Streaming ingestion for real-time data
- [ ] Web UI for interactive exploration
- [ ] LLM integration for natural language explanations
- [ ] Integration with ticketing systems (ServiceNow, Jira)
- [ ] Playbook automation

## License

MIT
