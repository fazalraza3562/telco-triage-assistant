"""Tests for anomaly detection."""
from datetime import datetime, timedelta

import pytest

from src.models import KPIReading
from src.detect.anomaly import detect_kpi_anomalies, rolling_zscore


class TestRollingZscore:
    def test_constant_series(self):
        values = [10.0] * 30
        z_scores = rolling_zscore(values, window_size=10, min_periods=5)

        # After warmup, all z-scores should be 0 for constant series
        for z in z_scores[5:]:
            if z is not None:
                assert abs(z) < 0.1

    def test_detects_spike(self):
        # Normal values around 100, then a spike to 200
        values = [100.0] * 25 + [200.0]
        z_scores = rolling_zscore(values, window_size=20, min_periods=5)

        # The spike at the end should have a high z-score
        assert z_scores[-1] is not None
        assert z_scores[-1] > 3.0

    def test_respects_min_periods(self):
        values = [10.0, 20.0, 30.0]
        z_scores = rolling_zscore(values, window_size=10, min_periods=5)

        # Not enough data, all should be None
        assert all(z is None for z in z_scores)


class TestKPIAnomalyDetection:
    def test_detects_obvious_anomaly(self):
        base_time = datetime(2024, 3, 15, 10, 0, 0)

        # Create normal readings
        readings = []
        for i in range(30):
            readings.append(KPIReading(
                timestamp=base_time + timedelta(minutes=i),
                metric_name="test_metric",
                value=100.0 + (i % 3),  # Small variation
                node="node-01",
                source_row=i + 1,
            ))

        # Add anomaly
        readings.append(KPIReading(
            timestamp=base_time + timedelta(minutes=30),
            metric_name="test_metric",
            value=500.0,  # Way higher than normal
            node="node-01",
            source_row=31,
        ))

        anomalies = detect_kpi_anomalies(readings, z_threshold=3.0)

        assert len(anomalies) >= 1
        # The spike should be detected
        spike_detected = any(a.value == 500.0 for a in anomalies)
        assert spike_detected

    def test_groups_by_metric_and_node(self):
        base_time = datetime(2024, 3, 15, 10, 0, 0)

        readings = []
        # Two different metrics on different nodes
        for i in range(20):
            readings.append(KPIReading(
                timestamp=base_time + timedelta(minutes=i),
                metric_name="metric_a",
                value=100.0,
                node="node-01",
                source_row=i * 2 + 1,
            ))
            readings.append(KPIReading(
                timestamp=base_time + timedelta(minutes=i),
                metric_name="metric_b",
                value=50.0,
                node="node-02",
                source_row=i * 2 + 2,
            ))

        # Add anomaly only for metric_a
        readings.append(KPIReading(
            timestamp=base_time + timedelta(minutes=20),
            metric_name="metric_a",
            value=500.0,
            node="node-01",
            source_row=41,
        ))

        anomalies = detect_kpi_anomalies(readings, z_threshold=3.0)

        # Should only detect anomaly in metric_a
        for a in anomalies:
            assert a.metric_name == "metric_a"
