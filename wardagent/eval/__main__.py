"""python -m wardagent.eval --suite sepsis_sim_v1 [--agent qsofa] [--audit-log audit.jsonl]"""
import argparse
import json
from pathlib import Path

from wardagent.eval import from_audit_log, run_agent, score
from wardagent.eval.baselines import AGENTS, qsofa_agent
from wardagent.simulator import load_cases


def fmt(v, pct=True):
    if v is None:
        return "n/a"
    return f"{v * 100:.1f}%" if pct else f"{v:.1f}"


def print_report(suite, source, result):
    m = result["metrics"]
    print(f"WardAgent evaluation | suite {suite} | {source}")
    print(f"cases {m['n_cases']} (high risk {m['n_high_risk']}, low risk {m['n_low_risk']})")
    if m["cases_without_decisions"]:
        print(f"warning: {m['cases_without_decisions']} cases had no decisions at all")
    print()
    print(f"{'Metric':34s}{'Value':>9s}  {'Target':>8s}  Status")
    for c in result["checks"]:
        status = "n/a" if c["passed"] is None else ("PASS" if c["passed"] else "FAIL")
        print(f"{c['label']:34s}{fmt(c['value']):>9s}  {c['op'] + ' ' + fmt(c['target'], True):>8s}  {status}")
    print()
    print(f"abstention rate {fmt(m['abstention_rate'])}, abstained high-risk cases {m['abstained_high_risk']}, "
          f"false discovery rate {fmt(m['false_discovery_rate'])}")
    print(f"median hours from onset to escalation {fmt(m['median_hours_to_escalation'], False)}")
    print("\noutcomes by category")
    for cat, row in sorted(result["by_category"].items()):
        print(f"  {cat:17s} escalated {row['escalated']:3d}  abstained {row['abstained']:3d}  monitored {row['monitored']:3d}")


def main():
    ap = argparse.ArgumentParser(description="Score an agent on a synthetic ward suite.")
    ap.add_argument("--suite", default="sepsis_sim_v1")
    ap.add_argument("--data-dir", default="data/synthetic_wards")
    ap.add_argument("--agent", choices=sorted(AGENTS), default="qsofa", help="reference agent to run")
    ap.add_argument("--audit-log", help="score decisions from an audit log instead of running a reference agent")
    ap.add_argument("--via-watcher", action="store_true", help="only call the agent on watcher events")
    ap.add_argument("--json", action="store_true", help="print the raw result as JSON")
    args = ap.parse_args()

    cases = load_cases(Path(args.data_dir) / f"{args.suite}.jsonl")
    if args.audit_log:
        decisions, source = from_audit_log(args.audit_log), f"audit log {args.audit_log}"
    else:
        decisions = run_agent(AGENTS[args.agent], cases, via_watcher=args.via_watcher)
        source = f"agent {args.agent}" + (" via watcher" if args.via_watcher else "")

    baseline = run_agent(qsofa_agent, cases)
    result = score(cases, decisions, baseline_decisions=baseline)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_report(args.suite, source, result)


if __name__ == "__main__":
    main()
