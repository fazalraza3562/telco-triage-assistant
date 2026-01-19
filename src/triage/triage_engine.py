"""
Triage engine: generates hypotheses and next-checks from evidence.

This is the core analysis logic. It matches evidence against known patterns
(templates) and produces grounded hypotheses with confidence scores.
"""
from src.models import Incident, Evidence, Hypothesis, NextCheck, EvidenceSource
from .templates import HYPOTHESIS_TEMPLATES, NEXT_CHECK_TEMPLATES


class TriageEngine:
    """
    Analyzes incident evidence and produces triage results.

    Uses template matching to generate hypotheses. Each hypothesis must
    be backed by evidence - no claims without citations.
    """

    def __init__(self, templates: dict | None = None, checks: dict | None = None):
        self.templates = templates or HYPOTHESIS_TEMPLATES
        self.checks = checks or NEXT_CHECK_TEMPLATES

    def analyze(self, incident: Incident) -> Incident:
        """
        Run triage analysis on an incident.

        Takes an incident with evidence_pool populated and generates
        hypotheses and next_checks. Returns the updated incident.
        """
        if not incident.evidence_pool:
            # No evidence - can't make any claims
            incident.hypotheses = [
                Hypothesis(
                    label="unknown",
                    confidence=0.0,
                    reasoning="No evidence available for analysis.",
                    evidence_ids=[],
                    needs_more_data="Collect KPIs, alarms, and logs from the affected time window.",
                )
            ]
            incident.next_checks = self._get_checks_for_label("unknown", incident)
            incident.summary = "Incident detected but no supporting evidence found. Data collection needed."
            return incident

        # Score each hypothesis template against the evidence
        scored_hypotheses = []

        for label, template in self.templates.items():
            score_result = self._score_hypothesis(label, template, incident.evidence_pool)
            if score_result["confidence"] > 0:
                scored_hypotheses.append(score_result)

        # Sort by confidence
        scored_hypotheses.sort(key=lambda x: x["confidence"], reverse=True)

        # Build hypothesis objects
        hypotheses = []
        for result in scored_hypotheses[:3]:  # Top 3 hypotheses
            h = Hypothesis(
                label=result["label"],
                confidence=result["confidence"],
                reasoning=result["reasoning"],
                evidence_ids=result["evidence_ids"],
                needs_more_data=result.get("needs_more_data"),
            )
            hypotheses.append(h)

        # If no hypotheses matched, add unknown
        if not hypotheses:
            hypotheses.append(Hypothesis(
                label="unknown",
                confidence=0.1,
                reasoning="Evidence does not match known incident patterns.",
                evidence_ids=[e.evidence_id for e in incident.evidence_pool[:5]],
                needs_more_data="Consider manual review or additional data sources.",
            ))

        incident.hypotheses = hypotheses

        # Generate next checks based on top hypothesis
        top_label = hypotheses[0].label if hypotheses else "unknown"
        incident.next_checks = self._get_checks_for_label(top_label, incident)

        # Generate summary
        incident.summary = self._generate_summary(incident)

        return incident

    def _score_hypothesis(
        self,
        label: str,
        template: dict,
        evidence: list[Evidence],
    ) -> dict:
        """
        Score how well evidence matches a hypothesis template.
        """
        triggers = template["triggers"]
        matched_evidence_ids = []

        metric_matches = []
        alarm_matches = []
        log_matches = []

        for e in evidence:
            snippet_lower = e.snippet.lower()

            if e.source == EvidenceSource.KPI:
                for pattern in triggers.get("metrics", []):
                    if pattern.lower() in snippet_lower:
                        matched_evidence_ids.append(e.evidence_id)
                        metric_matches.append(e.snippet)
                        break

            elif e.source == EvidenceSource.ALARM:
                for pattern in triggers.get("alarms", []):
                    if pattern.lower() in snippet_lower:
                        matched_evidence_ids.append(e.evidence_id)
                        alarm_matches.append(e.snippet)
                        break

            elif e.source == EvidenceSource.LOG:
                for pattern in triggers.get("logs", []):
                    if pattern.lower() in snippet_lower:
                        matched_evidence_ids.append(e.evidence_id)
                        log_matches.append(e.snippet)
                        break

        # Calculate confidence
        num_matches = len(matched_evidence_ids)
        if num_matches == 0:
            return {"label": label, "confidence": 0, "evidence_ids": [], "reasoning": ""}

        confidence = template["base_confidence"]
        confidence += num_matches * template["confidence_boost_per_evidence"]
        confidence = min(confidence, template["max_confidence"])

        # Build reasoning from template
        reasoning = template["reasoning_template"]

        metric_str = ", ".join(metric_matches[:3]) if metric_matches else "no specific metrics"
        alarm_str = ", ".join(alarm_matches[:3]) if alarm_matches else ""
        log_str = ", ".join(log_matches[:2]) if log_matches else ""

        reasoning = reasoning.replace("{metric_evidence}", metric_str)
        reasoning = reasoning.replace("{alarm_evidence}", f"Alarms: {alarm_str}. " if alarm_str else "")
        reasoning = reasoning.replace("{log_evidence}", log_str if log_str else "related log entries")

        return {
            "label": label,
            "confidence": round(confidence, 2),
            "evidence_ids": list(set(matched_evidence_ids)),  # dedupe
            "reasoning": reasoning.strip(),
        }

    def _get_checks_for_label(self, label: str, incident: Incident) -> list[NextCheck]:
        """Generate next-check items for a hypothesis label."""
        check_templates = self.checks.get(label, self.checks.get("unknown", []))

        checks = []
        entity = incident.entities[0] if incident.entities else "affected-node"

        for tmpl in check_templates:
            cmd = tmpl.get("command", "")
            if cmd:
                cmd = cmd.replace("{entity}", entity)

            checks.append(NextCheck(
                step=tmpl["step"],
                command_or_query=cmd if cmd else None,
                rationale=tmpl["rationale"],
                evidence_ids=[],  # These are recommendations, not directly from evidence
            ))

        return checks

    def _generate_summary(self, incident: Incident) -> str:
        """Generate a human-readable summary of the incident."""
        lines = []

        # What happened
        entity_str = ", ".join(incident.entities[:3]) if incident.entities else "unknown entities"
        time_str = incident.start_time.strftime("%Y-%m-%d %H:%M")
        lines.append(f"Incident affecting {entity_str} starting at {time_str}.")

        # Top hypothesis
        if incident.hypotheses:
            top = incident.hypotheses[0]
            confidence_word = "likely" if top.confidence >= 0.7 else "possibly" if top.confidence >= 0.5 else "uncertain"
            lines.append(f"Most {confidence_word} cause: {top.label} (confidence: {top.confidence:.0%}).")

        # Key symptoms
        if incident.symptoms:
            symptom_str = "; ".join(incident.symptoms[:3])
            lines.append(f"Key symptoms: {symptom_str}.")

        # Evidence count
        evidence_count = len(incident.evidence_pool)
        lines.append(f"Analysis based on {evidence_count} evidence items.")

        return " ".join(lines)
