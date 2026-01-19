"""
Evaluation metrics for triage quality.

Measures:
- Evidence coverage: % of claims backed by evidence
- Hallucination rate: % of claims with no evidence support
- Root cause accuracy: did we identify the right label?
- Calibration: confidence vs actual correctness
"""
from dataclasses import dataclass, field

from src.models import Incident, Evidence


@dataclass
class EvaluationResult:
    """Results of evaluating one incident triage."""
    scenario_name: str
    ground_truth_label: str
    predicted_label: str
    predicted_confidence: float

    # Evidence coverage
    total_claims: int
    claims_with_evidence: int
    evidence_coverage: float  # claims_with_evidence / total_claims

    # Hallucination detection
    hallucinated_claims: int
    hallucination_rate: float  # hallucinated / total

    # Accuracy
    label_correct: bool
    confidence_calibrated: bool  # Was confidence appropriate for correctness?

    # Details for debugging
    missing_evidence_ids: list[str] = field(default_factory=list)
    hallucinated_entities: list[str] = field(default_factory=list)


def evaluate_incident(
    incident: Incident,
    ground_truth_label: str,
    known_entities: list[str] | None = None,
) -> EvaluationResult:
    """
    Evaluate the quality of a triage result.

    Args:
        incident: The triage result to evaluate
        ground_truth_label: The actual cause of the incident
        known_entities: List of valid entity names (for hallucination check)

    Returns:
        EvaluationResult with all metrics
    """
    # Get predicted label from top hypothesis
    if incident.hypotheses:
        predicted_label = incident.hypotheses[0].label
        predicted_confidence = incident.hypotheses[0].confidence
    else:
        predicted_label = "unknown"
        predicted_confidence = 0.0

    # Check label accuracy
    label_correct = predicted_label.lower() == ground_truth_label.lower()

    # Count claims and evidence coverage
    total_claims = 0
    claims_with_evidence = 0
    missing_evidence_ids = []

    valid_evidence_ids = {e.evidence_id for e in incident.evidence_pool}

    for h in incident.hypotheses:
        total_claims += 1
        if h.evidence_ids:
            # Check if cited evidence actually exists
            valid_citations = [eid for eid in h.evidence_ids if eid in valid_evidence_ids]
            if valid_citations:
                claims_with_evidence += 1
            else:
                missing_evidence_ids.extend(h.evidence_ids)

    # For next_checks, we don't require evidence (they're recommendations)
    # but we count them if they have evidence

    evidence_coverage = claims_with_evidence / total_claims if total_claims > 0 else 0.0

    # Hallucination detection
    hallucinated_claims = 0
    hallucinated_entities = []

    # Check if hypotheses mention entities not in evidence
    if known_entities:
        known_set = set(e.lower() for e in known_entities)

        for h in incident.hypotheses:
            # Simple check: look for entity-like words in reasoning
            words = h.reasoning.lower().split()
            for word in words:
                # If it looks like an entity (has dashes or underscores) and isn't known
                if ("-" in word or "_" in word) and len(word) > 5:
                    if word not in known_set and word not in ["high-", "low-"]:
                        hallucinated_entities.append(word)

    # Count claims without valid evidence as potential hallucinations
    hallucinated_claims = total_claims - claims_with_evidence
    hallucination_rate = hallucinated_claims / total_claims if total_claims > 0 else 0.0

    # Calibration check: is confidence appropriate?
    # High confidence should mean correct, low confidence for incorrect
    if label_correct:
        confidence_calibrated = predicted_confidence >= 0.5
    else:
        confidence_calibrated = predicted_confidence < 0.7  # Shouldn't be too confident if wrong

    return EvaluationResult(
        scenario_name=incident.incident_id,
        ground_truth_label=ground_truth_label,
        predicted_label=predicted_label,
        predicted_confidence=predicted_confidence,
        total_claims=total_claims,
        claims_with_evidence=claims_with_evidence,
        evidence_coverage=evidence_coverage,
        hallucinated_claims=hallucinated_claims,
        hallucination_rate=hallucination_rate,
        label_correct=label_correct,
        confidence_calibrated=confidence_calibrated,
        missing_evidence_ids=missing_evidence_ids,
        hallucinated_entities=hallucinated_entities,
    )


def aggregate_results(results: list[EvaluationResult]) -> dict:
    """
    Compute aggregate metrics across multiple evaluations.
    """
    if not results:
        return {"error": "No results to aggregate"}

    n = len(results)

    accuracy = sum(1 for r in results if r.label_correct) / n
    avg_coverage = sum(r.evidence_coverage for r in results) / n
    avg_hallucination = sum(r.hallucination_rate for r in results) / n
    calibration_rate = sum(1 for r in results if r.confidence_calibrated) / n

    avg_confidence_correct = 0.0
    avg_confidence_incorrect = 0.0
    correct_count = sum(1 for r in results if r.label_correct)
    incorrect_count = n - correct_count

    if correct_count > 0:
        avg_confidence_correct = sum(r.predicted_confidence for r in results if r.label_correct) / correct_count
    if incorrect_count > 0:
        avg_confidence_incorrect = sum(r.predicted_confidence for r in results if not r.label_correct) / incorrect_count

    return {
        "total_scenarios": n,
        "accuracy": round(accuracy, 3),
        "avg_evidence_coverage": round(avg_coverage, 3),
        "avg_hallucination_rate": round(avg_hallucination, 3),
        "calibration_rate": round(calibration_rate, 3),
        "avg_confidence_when_correct": round(avg_confidence_correct, 3),
        "avg_confidence_when_incorrect": round(avg_confidence_incorrect, 3),
        "by_scenario_type": _results_by_type(results),
    }


def _results_by_type(results: list[EvaluationResult]) -> dict:
    """Break down results by ground truth label."""
    by_type = {}

    for r in results:
        label = r.ground_truth_label
        if label not in by_type:
            by_type[label] = {"count": 0, "correct": 0, "avg_coverage": 0.0}

        by_type[label]["count"] += 1
        if r.label_correct:
            by_type[label]["correct"] += 1
        by_type[label]["avg_coverage"] += r.evidence_coverage

    # Compute averages
    for label, data in by_type.items():
        data["accuracy"] = round(data["correct"] / data["count"], 3) if data["count"] > 0 else 0
        data["avg_coverage"] = round(data["avg_coverage"] / data["count"], 3) if data["count"] > 0 else 0

    return by_type
