"""
TelcoTriage CLI entry point.

Usage:
    python -m src triage --kpi data/kpi.csv --alarms data/alarms.jsonl --logs data/logs.txt
    python -m src eval
    python -m src demo
"""
import argparse
import sys
from datetime import timedelta
from pathlib import Path


def cmd_triage(args):
    """Run triage on provided data files."""
    from src.ingest import load_kpi_csv, load_alarms_jsonl, load_logs
    from src.detect import detect_kpi_anomalies, build_incidents
    from src.retrieve import EvidenceStore, IncidentRetriever
    from src.triage import TriageEngine
    from src.report import save_report

    print(f"Loading data from {args.kpi}, {args.alarms}, {args.logs}...")

    # Load data
    kpis = load_kpi_csv(args.kpi)
    alarms = load_alarms_jsonl(args.alarms)
    logs = load_logs(args.logs)

    print(f"Loaded {len(kpis)} KPIs, {len(alarms)} alarms, {len(logs)} log entries")

    # Set up evidence store
    store = EvidenceStore()
    store.add_kpis(kpis)
    store.add_alarms(alarms)
    store.add_logs(logs)

    # Detect anomalies
    print("Detecting anomalies...")
    anomalies = detect_kpi_anomalies(kpis, z_threshold=args.z_threshold)
    print(f"Found {len(anomalies)} anomalies")

    # Build incidents
    print("Building incidents...")
    incidents = build_incidents(
        anomalies,
        alarms,
        time_window=timedelta(minutes=args.window),
    )
    print(f"Detected {len(incidents)} incidents")

    if not incidents:
        print("No incidents detected. Check your data or lower the detection threshold.")
        return

    # Process each incident
    retriever = IncidentRetriever(
        store,
        kpi_file=Path(args.kpi).name,
        alarm_file=Path(args.alarms).name,
        log_file=Path(args.logs).name,
    )
    engine = TriageEngine()

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    for incident in incidents:
        print(f"\nProcessing {incident.incident_id}...")

        # Retrieve evidence
        evidence = retriever.retrieve(incident)
        incident.evidence_pool = evidence

        # Run triage
        incident = engine.analyze(incident)

        # Save report
        md_path, json_path = save_report(incident, output_dir)
        print(f"  Saved: {md_path}")

        # Print summary
        if incident.hypotheses:
            top = incident.hypotheses[0]
            print(f"  Top hypothesis: {top.label} ({top.confidence:.0%} confidence)")

    print(f"\nDone. Reports saved to {output_dir}/")


def cmd_eval(args):
    """Run evaluation harness."""
    from eval import run_evaluation, SCENARIO_TYPES

    print("Running TelcoTriage evaluation...")
    print(f"Scenario types: {SCENARIO_TYPES}")
    print()

    results = run_evaluation(
        scenario_types=SCENARIO_TYPES,
        seeds_per_type=1,
        output_dir=args.output,
    )

    print()
    print("=" * 50)
    print("EVALUATION RESULTS")
    print("=" * 50)
    print(f"Accuracy:           {results['accuracy']:.1%}")
    print(f"Evidence Coverage:  {results['avg_evidence_coverage']:.1%}")
    print(f"Hallucination Rate: {results['avg_hallucination_rate']:.1%}")
    print(f"Calibration Rate:   {results['calibration_rate']:.1%}")
    print()
    print(f"Detailed results saved to {args.output}/")


def cmd_demo(args):
    """Run demo with synthetic data."""
    from eval.scenarios import generate_scenario
    from eval.harness import run_scenario
    from src.report import generate_markdown_report

    print("TelcoTriage Demo")
    print("=" * 50)
    print()

    # Generate a congestion scenario
    scenario = generate_scenario("congestion", seed=42)
    print(f"Generated scenario: {scenario.name}")
    print(f"Description: {scenario.description}")
    print()

    # Run triage
    print("Running triage pipeline...")
    incident, result = run_scenario(scenario)

    # Show results
    print()
    print("TRIAGE RESULTS")
    print("-" * 50)
    print(f"Ground truth:  {result.ground_truth_label}")
    print(f"Predicted:     {result.predicted_label} ({result.predicted_confidence:.0%})")
    print(f"Correct:       {'Yes' if result.label_correct else 'No'}")
    print(f"Evidence used: {len(incident.evidence_pool)} items")
    print()

    if incident.hypotheses:
        print("Hypotheses:")
        for h in incident.hypotheses:
            print(f"  - {h.label}: {h.confidence:.0%} ({len(h.evidence_ids)} evidence items)")
    print()

    if incident.next_checks:
        print("Recommended checks:")
        for nc in incident.next_checks[:3]:
            print(f"  - {nc.step}")
    print()

    # Optionally save full report
    if args.output:
        report = generate_markdown_report(incident)
        output_path = Path(args.output)
        output_path.write_text(report)
        print(f"Full report saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        prog="telcotriage",
        description="TelcoTriage AI - Network incident triage assistant"
    )
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Triage command
    triage_parser = subparsers.add_parser("triage", help="Run triage on data files")
    triage_parser.add_argument("--kpi", required=True, help="Path to KPI CSV file")
    triage_parser.add_argument("--alarms", required=True, help="Path to alarms JSONL file")
    triage_parser.add_argument("--logs", required=True, help="Path to logs text file")
    triage_parser.add_argument("--output", "-o", default="reports", help="Output directory")
    triage_parser.add_argument("--z-threshold", type=float, default=3.0, help="Z-score threshold for anomaly detection")
    triage_parser.add_argument("--window", type=int, default=15, help="Time window in minutes for incident grouping")

    # Eval command
    eval_parser = subparsers.add_parser("eval", help="Run evaluation harness")
    eval_parser.add_argument("--output", "-o", default="eval", help="Output directory")

    # Demo command
    demo_parser = subparsers.add_parser("demo", help="Run demo with synthetic data")
    demo_parser.add_argument("--output", "-o", help="Save full report to file")

    args = parser.parse_args()

    if args.command == "triage":
        cmd_triage(args)
    elif args.command == "eval":
        cmd_eval(args)
    elif args.command == "demo":
        cmd_demo(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
