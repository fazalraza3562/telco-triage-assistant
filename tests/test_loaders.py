"""Tests for data loaders."""
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from src.ingest import load_kpi_csv, load_alarms_jsonl, load_logs


class TestKPILoader:
    def test_load_basic_csv(self):
        csv_content = """timestamp,metric_name,value,node,cell
2024-03-15 10:00:00,throughput_mbps,800.5,router-01,cell-01
2024-03-15 10:01:00,latency_ms,12.3,router-01,cell-01
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write(csv_content)
            f.flush()
            path = Path(f.name)

        try:
            kpis = load_kpi_csv(path)
            assert len(kpis) == 2
            assert kpis[0].metric_name == "throughput_mbps"
            assert kpis[0].value == 800.5
            assert kpis[0].node == "router-01"
            assert kpis[1].metric_name == "latency_ms"
        finally:
            path.unlink()

    def test_handles_missing_optional_fields(self):
        csv_content = """timestamp,metric_name,value
2024-03-15 10:00:00,cpu_pct,45.2
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write(csv_content)
            f.flush()
            path = Path(f.name)

        try:
            kpis = load_kpi_csv(path)
            assert len(kpis) == 1
            assert kpis[0].node is None
            assert kpis[0].cell is None
        finally:
            path.unlink()

    def test_tracks_source_row(self):
        csv_content = """timestamp,metric_name,value
2024-03-15 10:00:00,metric_a,1.0
2024-03-15 10:01:00,metric_b,2.0
2024-03-15 10:02:00,metric_c,3.0
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write(csv_content)
            f.flush()
            path = Path(f.name)

        try:
            kpis = load_kpi_csv(path)
            # Row numbers should be 2, 3, 4 (1 is header)
            assert kpis[0].source_row == 2
            assert kpis[1].source_row == 3
            assert kpis[2].source_row == 4
        finally:
            path.unlink()


class TestAlarmLoader:
    def test_load_basic_jsonl(self):
        jsonl_content = """{"timestamp": "2024-03-15T10:00:00", "alarm_type": "link_down", "node": "router-01", "severity": "critical"}
{"timestamp": "2024-03-15T10:05:00", "alarm_type": "threshold", "node": "router-02", "severity": "warning"}
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(jsonl_content)
            f.flush()
            path = Path(f.name)

        try:
            alarms = load_alarms_jsonl(path)
            assert len(alarms) == 2
            assert alarms[0].alarm_type == "link_down"
            assert alarms[0].severity.value == "critical"
            assert alarms[1].alarm_type == "threshold"
        finally:
            path.unlink()

    def test_tracks_source_line(self):
        jsonl_content = """{"timestamp": "2024-03-15T10:00:00", "alarm_type": "alarm_a"}
{"timestamp": "2024-03-15T10:01:00", "alarm_type": "alarm_b"}
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(jsonl_content)
            f.flush()
            path = Path(f.name)

        try:
            alarms = load_alarms_jsonl(path)
            assert alarms[0].source_line == 1
            assert alarms[1].source_line == 2
        finally:
            path.unlink()


class TestLogLoader:
    def test_load_logs_with_timestamps(self):
        log_content = """2024-03-15 10:00:00 INFO [system] Starting up
2024-03-15 10:01:00 ERROR [network] Connection failed
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(log_content)
            f.flush()
            path = Path(f.name)

        try:
            logs = load_logs(path)
            assert len(logs) == 2
            assert logs[0].level == "INFO"
            assert logs[1].level == "ERROR"
            assert logs[0].timestamp is not None
        finally:
            path.unlink()

    def test_extracts_source_component(self):
        log_content = """2024-03-15 10:00:00 INFO [mycomponent] Some message
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(log_content)
            f.flush()
            path = Path(f.name)

        try:
            logs = load_logs(path)
            assert logs[0].source == "mycomponent"
        finally:
            path.unlink()
