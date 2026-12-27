"""Scoring. Compares agent decisions with the hidden ground truth.

Case-level outcome (one per patient):
    escalated   the agent escalated at least once (time of the first escalation is kept)
    abstained   never escalated, but abstained at least once (handed to a human)
    monitored   never escalated and never abstained

Definitions:
    missed high-risk rate     high-risk cases that ended "monitored" / all high-risk cases.
                              An abstained high-risk case is not missed, it is counted separately.
    false escalation rate     low-risk cases that were escalated / all low-risk cases
    false discovery rate      escalations on low-risk cases / all escalations (extra info)
    abstention precision      abstained cases that were genuinely hard (hard_case) / all abstained cases
    time to escalation        hours from onset_t to the first escalation, for high-risk escalated cases
    time reduction            1 - (agent median / baseline median), baseline is the qSOFA rule

The "clinician would trust this" Likert target needs real clinicians, so it is not computed here.
"""
from dataclasses import dataclass
from statistics import median
from typing import Optional

from wardagent.simulator import Case

ACTIONS = ("monitor", "escalate", "abstain")


@dataclass
class Decision:
    patient_id: str
    t: int
    action: str
    confidence: Optional[float] = None


def case_outcome(decisions: list[Decision]):
    """Return (outcome, t_first_escalation) for one patient's decisions."""
    ordered = sorted(decisions, key=lambda d: d.t)
    for d in ordered:
        if d.action == "escalate":
            return "escalated", d.t
    if any(d.action == "abstain" for d in ordered):
        return "abstained", None
    return "monitored", None


def _outcomes(cases, decisions):
    by_patient = {}
    for d in decisions:
        by_patient.setdefault(d.patient_id, []).append(d)
    return {c.patient_id: case_outcome(by_patient.get(c.patient_id, [])) for c in cases}, by_patient


def _ratio(num, den):
    return num / den if den else None


def _median_tte(cases, outcomes):
    times = []
    for c in cases:
        out, t_esc = outcomes[c.patient_id]
        if c.ground_truth_high_risk and out == "escalated" and c.onset_t is not None:
            times.append(max(0, t_esc - c.onset_t))
    return median(times) if times else None


def score(cases: list[Case], decisions: list[Decision], baseline_decisions: Optional[list[Decision]] = None) -> dict:
    outcomes, by_patient = _outcomes(cases, decisions)
    high = [c for c in cases if c.ground_truth_high_risk]
    low = [c for c in cases if not c.ground_truth_high_risk]
    out = lambda c: outcomes[c.patient_id][0]

    escalated = [c for c in cases if out(c) == "escalated"]
    abstained = [c for c in cases if out(c) == "abstained"]

    tte = _median_tte(cases, outcomes)
    reduction = None
    if baseline_decisions is not None:
        base_out, _ = _outcomes(cases, baseline_decisions)
        base_tte = _median_tte(cases, base_out)
        if base_tte and tte is not None:
            reduction = 1 - tte / base_tte

    metrics = {
        "n_cases": len(cases),
        "n_high_risk": len(high),
        "n_low_risk": len(low),
        "cases_without_decisions": sum(1 for c in cases if c.patient_id not in by_patient),
        "missed_high_risk_rate": _ratio(sum(out(c) == "monitored" for c in high), len(high)),
        "abstained_high_risk": sum(out(c) == "abstained" for c in high),
        "false_escalation_rate": _ratio(sum(out(c) == "escalated" for c in low), len(low)),
        "false_discovery_rate": _ratio(sum(not c.ground_truth_high_risk for c in escalated), len(escalated)),
        "abstention_rate": _ratio(len(abstained), len(cases)),
        "abstention_precision": _ratio(sum(c.hard_case for c in abstained), len(abstained)),
        "median_hours_to_escalation": tte,
        "time_to_escalation_reduction": reduction,
    }

    by_category = {}
    for c in cases:
        row = by_category.setdefault(c.category, {"escalated": 0, "abstained": 0, "monitored": 0})
        row[out(c)] += 1

    targets = [
        ("Missed high-risk cases", "missed_high_risk_rate", "<", 0.05),
        ("False escalation rate", "false_escalation_rate", "<", 0.15),
        ("Abstention precision", "abstention_precision", ">=", 0.90),
        ("Time-to-escalation vs baseline", "time_to_escalation_reduction", ">=", 0.30),
    ]
    checks = []
    for label, key, op, target in targets:
        v = metrics[key]
        passed = None if v is None else (v < target if op == "<" else v >= target)
        checks.append({"label": label, "key": key, "value": v, "op": op, "target": target, "passed": passed})

    return {"metrics": metrics, "by_category": by_category, "checks": checks}
