"""
Anomaly detection for KPI time series.

Uses rolling z-score as the primary method - simple, interpretable, and good enough
for most telco metrics. Can add more sophisticated methods later if needed.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from src.models import KPIReading


@dataclass
class AnomalyPoint:
    """A detected anomaly in KPI data."""
    timestamp: datetime
    metric_name: str
    value: float
    z_score: float
    node: str | None
    cell: str | None
    source_row: int | None

    @property
    def severity(self) -> str:
        """Rough severity based on z-score magnitude."""
        abs_z = abs(self.z_score)
        if abs_z >= 4.0:
            return "critical"
        elif abs_z >= 3.0:
            return "major"
        elif abs_z >= 2.5:
            return "minor"
        return "warning"


def rolling_zscore(
    values: list[float],
    window_size: int = 20,
    min_periods: int = 5
) -> list[float | None]:
    """
    Compute rolling z-score for a series of values.

    Returns list of z-scores, with None for positions where we don't have
    enough history to compute a meaningful score.
    """
    n = len(values)
    z_scores: list[float | None] = [None] * n

    for i in range(n):
        # Get the window of previous values (not including current)
        start = max(0, i - window_size)
        window = values[start:i]

        if len(window) < min_periods:
            continue

        mean = np.mean(window)
        std = np.std(window)

        if std < 1e-10:
            # Constant series - any change is anomalous
            if abs(values[i] - mean) > 1e-10:
                z_scores[i] = 5.0 if values[i] > mean else -5.0
            else:
                z_scores[i] = 0.0
        else:
            z_scores[i] = (values[i] - mean) / std

    return z_scores


def detect_kpi_anomalies(
    readings: list[KPIReading],
    z_threshold: float = 3.0,
    window_size: int = 20,
    min_periods: int = 5,
) -> list[AnomalyPoint]:
    """
    Detect anomalies in KPI readings using rolling z-score.

    Groups data by (metric_name, node, cell) and analyzes each series separately.
    Returns anomaly points where |z_score| >= threshold.

    Args:
        readings: List of KPI readings (should be sorted by time)
        z_threshold: Z-score threshold for anomaly detection
        window_size: Number of previous points to use for baseline
        min_periods: Minimum points needed before we start detecting

    Returns:
        List of AnomalyPoint objects for detected anomalies
    """
    # Group readings by metric series
    series_map: dict[tuple, list[KPIReading]] = defaultdict(list)

    for r in readings:
        key = (r.metric_name, r.node, r.cell)
        series_map[key].append(r)

    anomalies = []

    for (metric, node, cell), series in series_map.items():
        # Sort by timestamp within each series
        series.sort(key=lambda x: x.timestamp)

        values = [r.value for r in series]
        z_scores = rolling_zscore(values, window_size, min_periods)

        for i, z in enumerate(z_scores):
            if z is not None and abs(z) >= z_threshold:
                r = series[i]
                anomalies.append(AnomalyPoint(
                    timestamp=r.timestamp,
                    metric_name=r.metric_name,
                    value=r.value,
                    z_score=z,
                    node=r.node,
                    cell=r.cell,
                    source_row=r.source_row,
                ))

    # Sort anomalies by timestamp
    anomalies.sort(key=lambda x: x.timestamp)
    return anomalies


def detect_threshold_breach(
    readings: list[KPIReading],
    thresholds: dict[str, tuple[float | None, float | None]],
) -> list[AnomalyPoint]:
    """
    Simple threshold-based anomaly detection.

    Args:
        readings: KPI readings to check
        thresholds: Dict mapping metric_name to (min_threshold, max_threshold)
                   Use None for no threshold on that side

    Returns:
        List of AnomalyPoint for threshold breaches
    """
    anomalies = []

    for r in readings:
        if r.metric_name not in thresholds:
            continue

        min_t, max_t = thresholds[r.metric_name]

        breach = False
        z_score = 0.0

        if min_t is not None and r.value < min_t:
            breach = True
            z_score = -3.0  # Placeholder
        elif max_t is not None and r.value > max_t:
            breach = True
            z_score = 3.0

        if breach:
            anomalies.append(AnomalyPoint(
                timestamp=r.timestamp,
                metric_name=r.metric_name,
                value=r.value,
                z_score=z_score,
                node=r.node,
                cell=r.cell,
                source_row=r.source_row,
            ))

    return anomalies
