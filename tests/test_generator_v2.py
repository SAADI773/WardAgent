import random
from statistics import mean

from data.generate_cases_v2 import CATEGORIES, STEPS, make_case
from wardagent.eval import run_agent, score
from wardagent.eval.baselines import qsofa_agent, qsofa_score
from wardagent.simulator import history_at, load_cases

V1 = "data/synthetic_wards/sepsis_sim_v1.jsonl"
V2 = "data/synthetic_wards/sepsis_sim_v2.jsonl"


def build(n=100, seed=3):
    rng = random.Random(seed)
    return [make_case(i, CATEGORIES[i % len(CATEGORIES)], rng) for i in range(n)]


def test_schema_and_ids():
    cases = build()
    assert {c["category"] for c in cases} == set(CATEGORIES)
    for c in cases:
        assert len(c["steps"]) == STEPS
        assert c["patient_id"].startswith("pseudo-v2-")
        if c["ground_truth_high_risk"]:
            assert c["onset_t"] is not None


def test_ids_do_not_collide_with_v1():
    ids1 = {c.patient_id for c in load_cases(V1)}
    ids2 = {c.patient_id for c in load_cases(V2)}
    assert not ids1 & ids2


def test_same_seed_same_cases():
    assert build(40, 9) == build(40, 9)


def test_lab_first_cases_hide_in_the_vitals():
    cases = [c for c in build(200) if c["category"] == "lab_first"]
    silent = 0
    for c in cases:
        peak = max(
            max(
                (s["vitals"]["rr"] >= 22) + (s["vitals"]["sbp"] <= 100) + s["altered_mentation"]
                for s in c["steps"]
            ),
            0,
        )
        silent += peak < 2
        last_lab = [s["labs"] for s in c["steps"] if s["labs"]][-1]
        assert last_lab["lactate"] >= 2.0
    assert silent / len(cases) >= 0.8


def test_masked_cases_run_cold_not_hot():
    cases = [c for c in build(200) if c["category"] == "masked"]
    assert mean(c["steps"][-1]["vitals"]["temp"] for c in cases) < 36.5


def test_recovering_cases_improve():
    cases = [c for c in build(200) if c["category"] == "recovering"]
    assert mean(c["steps"][0]["vitals"]["hr"] for c in cases) > mean(c["steps"][14]["vitals"]["hr"] for c in cases) + 8


def test_v2_is_harder_than_v1_for_the_qsofa_rule():
    c1, c2 = load_cases(V1), load_cases(V2)
    m1 = score(c1, run_agent(qsofa_agent, c1))["metrics"]
    m2 = score(c2, run_agent(qsofa_agent, c2))["metrics"]
    assert m2["missed_high_risk_rate"] > m1["missed_high_risk_rate"] + 0.05
    assert m2["false_escalation_rate"] > m1["false_escalation_rate"]
