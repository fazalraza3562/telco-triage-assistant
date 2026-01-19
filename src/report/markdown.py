"""
Markdown report generator for incident triage results.

Produces a human-readable report with all sections required by the spec:
- Executive summary
- Timeline
- Impact estimate
- Hypotheses with evidence
- Next checks
- Evidence appendix
"""
import json
from datetime import datetime
from pathlib import Path

from src.models import Incident, Evidence


def generate_markdown_report(incident: Incident) -> str:
    """
    Generate a markdown triage report from an incident.

    Returns the full report as a string.
    """
    lines = []

    # Header
    lines.append(f"# Incident Triage Report: {incident.incident_id}")
    lines.append("")
    lines.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    # Executive Summary
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(incident.summary if incident.summary else "No summary available.")
    lines.append("")

    # Incident Timeline
    lines.append("## Incident Timeline")
    lines.append("")
    lines.append(f"- **Start:** {incident.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- **End:** {incident.end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    duration = incident.end_time - incident.start_time
    lines.append(f"- **Duration:** {duration}")
    lines.append("")

    if incident.symptoms:
        lines.append("### Events")
        lines.append("")
        for i, symptom in enumerate(incident.symptoms, 1):
            lines.append(f"{i}. {symptom}")
        lines.append("")

    # Impact Estimate
    lines.append("## Impact Estimate")
    lines.append("")
    if incident.entities:
        lines.append(f"**Affected entities:** {', '.join(incident.entities)}")
    else:
        lines.append("**Affected entities:** Unknown")
    lines.append("")

    # Determine severity from top hypothesis confidence
    if incident.hypotheses and incident.hypotheses[0].confidence >= 0.7:
        severity = "High" if incident.hypotheses[0].label in ["partial_outage", "hardware_failure"] else "Medium"
    else:
        severity = "Under investigation"
    lines.append(f"**Estimated severity:** {severity}")
    lines.append("")

    # Hypotheses Section (the "Why Likely" section)
    lines.append("## Analysis: Why This Likely Happened")
    lines.append("")

    if incident.hypotheses:
        for i, h in enumerate(incident.hypotheses, 1):
            conf_pct = f"{h.confidence:.0%}"
            lines.append(f"### Hypothesis {i}: {h.label.replace('_', ' ').title()} ({conf_pct} confidence)")
            lines.append("")
            lines.append(h.reasoning)
            lines.append("")

            if h.evidence_ids:
                lines.append("**Supporting evidence:**")
                for eid in h.evidence_ids[:5]:  # Limit to 5 for readability
                    evidence = incident.get_evidence_by_id(eid)
                    if evidence:
                        lines.append(f"- `{eid}`: {evidence.snippet[:80]}...")
                    else:
                        lines.append(f"- `{eid}`")
                lines.append("")

            if h.needs_more_data:
                lines.append(f"**Note:** {h.needs_more_data}")
                lines.append("")
    else:
        lines.append("No hypotheses generated. Insufficient evidence for analysis.")
        lines.append("")

    # Next Checks Section
    lines.append("## What To Check Next")
    lines.append("")

    if incident.next_checks:
        for i, check in enumerate(incident.next_checks, 1):
            lines.append(f"### {i}. {check.step}")
            lines.append("")
            if check.command_or_query:
                lines.append("```")
                lines.append(check.command_or_query)
                lines.append("```")
                lines.append("")
            lines.append(f"*Rationale: {check.rationale}*")
            lines.append("")
    else:
        lines.append("No specific checks recommended.")
        lines.append("")

    # Evidence Appendix
    lines.append("## Evidence Appendix")
    lines.append("")
    lines.append("All evidence items referenced in this report:")
    lines.append("")

    if incident.evidence_pool:
        # Group by source
        by_source = {}
        for e in incident.evidence_pool:
            source = e.source.value
            if source not in by_source:
                by_source[source] = []
            by_source[source].append(e)

        for source, items in sorted(by_source.items()):
            lines.append(f"### {source.upper()} Evidence ({len(items)} items)")
            lines.append("")
            lines.append("| ID | Pointer | Timestamp | Snippet |")
            lines.append("|---|---|---|---|")

            for e in items[:20]:  # Limit per source
                ts = e.timestamp.strftime("%H:%M:%S") if e.timestamp else "-"
                snippet = e.snippet[:50].replace("|", "\\|").replace("\n", " ")
                lines.append(f"| {e.evidence_id} | {e.pointer} | {ts} | {snippet}... |")
            lines.append("")

            if len(items) > 20:
                lines.append(f"*({len(items) - 20} more items not shown)*")
                lines.append("")
    else:
        lines.append("No evidence collected.")
        lines.append("")

    # Footer
    lines.append("---")
    lines.append("")
    lines.append("*Report generated by TelcoTriage AI*")

    return "\n".join(lines)


def save_report(incident: Incident, output_dir: Path | str) -> tuple[Path, Path]:
    """
    Save incident report as both markdown and JSON.

    Returns (markdown_path, json_path).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    base_name = f"incident_{incident.incident_id}"

    # Markdown report
    md_path = output_dir / f"{base_name}.md"
    md_content = generate_markdown_report(incident)
    md_path.write_text(md_content, encoding="utf-8")

    # JSON export
    json_path = output_dir / f"{base_name}.json"
    json_content = incident.model_dump_json(indent=2)
    json_path.write_text(json_content, encoding="utf-8")

    return md_path, json_path
