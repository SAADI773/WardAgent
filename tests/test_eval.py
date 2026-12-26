import json

from wardagent.eval import Decision, from_audit_log, run_agent, score
from wardagent.eval.baselines import always_escalate, never_escalate, qsofa_agent
from wardagent.simulator import Case, load_cases


def mk(pid, high, onset=None, hard=False, cat="x"):
    return Case(pid, pid, cat, high, onset, hard, [])


def test_hand_checked_metrics():
    cases = [mk("h1", True, 2), mk("h2", True, 2), mk("l1", False), mk("l2", False, hard=True), mk("l3", False)]
    decisions = [
        Decision("h1", 3, "escalate"),            # caught, 1 hour after onset
        Decision("h2", 5, "monitor"),             # missed
        Decision("l1", 4, "escalate"),            # false escalation
        Decision("l2", 1, "abstain"),             # justified abstention (hard case)
        Decision("l3", 1, "monitor"),
    ]
    m = score(cases, decisions)["metrics"]
    assert m["missed_high_risk_rate"] == 0.5
    assert m["false_escalation_rate"] == 1 / 3
    assert m["false_discovery_rate"] == 0.5
    assert m["abstention_precision"] == 1.0
    assert m["median_hours_to_escalation"] == 1


def test_abstained_high_risk_is_not_missed():
    cases = [mk("h1", True, 0)]
    m = score(cases, [Decision("h1", 0, "abstain")])["metrics"]
    assert m["missed_high_risk_rate"] == 0.0 and m["abstained_high_risk"] == 1


def test_escalation_beats_abstention_in_same_case():
    cases = [mk("h1", True, 0)]
    m = score(cases, [Decision("h1", 0, "abstain"), Decision("h1", 2, "escalate")])["metrics"]
    assert m["abstention_rate"] == 0.0


def test_reference_agents_on_the_suite():
    cases = load_cases("data/synthetic_wards/sepsis_sim_v1.jsonl")
    never = score(cases, run_agent(never_escalate, cases))["metrics"]
    always = score(cases, run_agent(always_escalate, cases))["metrics"]
    assert never["missed_high_risk_rate"] == 1.0 and never["false_escalation_rate"] == 0.0
    assert always["missed_high_risk_rate"] == 0.0 and always["false_escalation_rate"] == 1.0
    q = score(cases, run_agent(qsofa_agent, cases))["metrics"]
    assert 0.0 < q["missed_high_risk_rate"] < 0.5 and q["false_escalation_rate"] < 0.15


def test_audit_log_adapter(tmp_path):
    log = tmp_path / "audit.jsonl"
    rows = [
        {"patient_id": "p1", "action": "monitor", "inputs": {"t": 0}, "confidence": 0.2},
        {"patient_id": "p1", "action": "escalate", "inputs": {"t": 3}, "confidence": 0.9},
        {"patient_id": "p2", "action": "abstain", "inputs": {}, "confidence": 0.4},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows))
    d = from_audit_log(log)
    assert [(x.patient_id, x.t, x.action) for x in d] == [("p1", 0, "monitor"), ("p1", 3, "escalate"), ("p2", 0, "abstain")]
