"""
Evaluation harness: runs full pipeline on test scenarios and reports metrics.
"""
import json
from datetime import timedelta
from pathlib import Path

from src.models import Incident
from src.retrieve.evidence_store import EvidenceStore
from src.retrieve.retriever import IncidentRetriever
from src.detect.incident_builder import build_incidents
from src.detect.anomaly import detect_kpi_anomalies
from src.triage import TriageEngine

from .scenarios import generate_scenario, SCENARIO_TYPES, Scenario
from .metrics import evaluate_incident, aggregate_results, EvaluationResult


def run_scenario(scenario: Scenario) -> tuple[Incident, EvaluationResult]:
    """
    Run the full triage pipeline on a single scenario.

    Returns the generated incident and evaluation result.
    """
    # Set up evidence store with scenario data
    store = EvidenceStore()
    store.add_kpis(scenario.kpis)
    store.add_alarms(scenario.alarms)
    store.add_logs(scenario.logs)

    # Detect anomalies
    anomalies = detect_kpi_anomalies(scenario.kpis, z_threshold=2.5)

    # Build incidents
    incidents = build_incidents(
        anomalies,
        scenario.alarms,
        time_window=timedelta(minutes=10),
        min_events=2,
    )

    # If no incident detected, create one from scenario bounds
    if not incidents:
        incident = Incident(
            incident_id=scenario.name,
            start_time=scenario.incident_start,
            end_time=scenario.incident_end,
            entities=scenario.affected_entities,
            symptoms=[f"Scenario: {scenario.description}"],
        )
    else:
        incident = incidents[0]

    # Retrieve evidence
    retriever = IncidentRetriever(store)
    evidence = retriever.retrieve(incident, time_buffer=timedelta(minutes=5))
    incident.evidence_pool = evidence

    # Run triage
    engine = TriageEngine()
    incident = engine.analyze(incident)

    # Evaluate
    result = evaluate_incident(
        incident,
        ground_truth_label=scenario.ground_truth_label,
        known_entities=scenario.affected_entities,
    )

    return incident, result


def run_evaluation(
    scenario_types: list[str] | None = None,
    seeds_per_type: int = 1,
    output_dir: Path | str | None = None,
) -> dict:
    """
    Run full evaluation across multiple scenarios.

    Args:
        scenario_types: Which scenario types to test (default: all)
        seeds_per_type: How many variations per type (for statistical robustness)
        output_dir: Where to save detailed results

    Returns:
        Aggregated metrics dict
    """
    if scenario_types is None:
        scenario_types = SCENARIO_TYPES

    results = []
    incidents = []

    for scenario_type in scenario_types:
        for seed in range(seeds_per_type):
            scenario = generate_scenario(scenario_type, seed=seed)
            incident, result = run_scenario(scenario)

            results.append(result)
            incidents.append(incident)

            print(f"  {scenario.name}: predicted={result.predicted_label}, "
                  f"actual={result.ground_truth_label}, correct={result.label_correct}")

    # Aggregate
    aggregated = aggregate_results(results)

    # Save if output dir specified
    if output_dir:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save detailed results
        results_data = [
            {
                "scenario": r.scenario_name,
                "ground_truth": r.ground_truth_label,
                "predicted": r.predicted_label,
                "confidence": r.predicted_confidence,
                "correct": r.label_correct,
                "evidence_coverage": r.evidence_coverage,
                "hallucination_rate": r.hallucination_rate,
            }
            for r in results
        ]

        with open(output_dir / "results.json", "w") as f:
            json.dump({
                "summary": aggregated,
                "details": results_data,
            }, f, indent=2)

        # Save markdown report
        report_md = generate_eval_report(aggregated, results)
        with open(output_dir / "report.md", "w", encoding="utf-8") as f:
            f.write(report_md)

    return aggregated


def generate_eval_report(aggregated: dict, results: list[EvaluationResult]) -> str:
    """Generate a markdown evaluation report."""
    lines = []

    lines.append("# TelcoTriage Evaluation Report")
    lines.append("")
    lines.append("## Summary Metrics")
    lines.append("")
    lines.append(f"- **Total Scenarios:** {aggregated['total_scenarios']}")
    lines.append(f"- **Root Cause Accuracy:** {aggregated['accuracy']:.1%}")
    lines.append(f"- **Evidence Coverage:** {aggregated['avg_evidence_coverage']:.1%}")
    lines.append(f"- **Hallucination Rate:** {aggregated['avg_hallucination_rate']:.1%}")
    lines.append(f"- **Calibration Rate:** {aggregated['calibration_rate']:.1%}")
    lines.append("")

    lines.append("## Confidence Analysis")
    lines.append("")
    lines.append(f"- Avg confidence when correct: {aggregated['avg_confidence_when_correct']:.1%}")
    lines.append(f"- Avg confidence when incorrect: {aggregated['avg_confidence_when_incorrect']:.1%}")
    lines.append("")

    lines.append("## Results by Scenario Type")
    lines.append("")
    lines.append("| Scenario Type | Count | Accuracy | Avg Coverage |")
    lines.append("|--------------|-------|----------|--------------|")

    for label, data in aggregated.get("by_scenario_type", {}).items():
        lines.append(f"| {label} | {data['count']} | {data['accuracy']:.1%} | {data['avg_coverage']:.1%} |")

    lines.append("")
    lines.append("## Detailed Results")
    lines.append("")
    lines.append("| Scenario | Ground Truth | Predicted | Confidence | Correct |")
    lines.append("|----------|--------------|-----------|------------|---------|")

    for r in results:
        correct_mark = "Yes" if r.label_correct else "No"
        lines.append(f"| {r.scenario_name} | {r.ground_truth_label} | {r.predicted_label} | {r.predicted_confidence:.0%} | {correct_mark} |")

    lines.append("")
    lines.append("---")
    lines.append("*Generated by TelcoTriage evaluation harness*")

    return "\n".join(lines)
