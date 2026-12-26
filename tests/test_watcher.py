from wardagent.eval.baselines import qsofa_score
from wardagent.simulator import WardSimulator, history_at, load_cases
from wardagent.watcher import Watcher, screen

V1 = "data/synthetic_wards/sepsis_sim_v1.jsonl"
cases = load_cases(V1)


def test_heartbeat_covers_quiet_patients():
    quiet = [c for c in cases if c.category == "stable"][:5]
    events = list(Watcher(WardSimulator(quiet), heartbeat=4).events())
    assert {e.t for e in events if not e.flagged} <= {0, 4, 8}
    assert any(not e.flagged for e in events)


def test_flags_deterioration_before_qsofa_does():
    for c in [c for c in cases if c.category == "deteriorating"]:
        first_flag = next((t for t in range(12) if screen(history_at(c, t))), None)
        first_qsofa = next((t for t in range(12) if qsofa_score(history_at(c, t)) >= 2), None)
        assert first_flag is not None
        if first_qsofa is not None:
            assert first_flag <= first_qsofa


def _history(hr_values, rr=16, sbp=122):
    from wardagent.contracts import PatientHistory, Vitals, VitalsReading
    return PatientHistory("p", [VitalsReading(t, Vitals(hr=h, rr=rr, sbp=sbp, temp=36.8, spo2=97)) for t, h in enumerate(hr_values)], [])


def test_a_single_glitch_does_not_flag():
    assert screen(_history([78, 80, 79, 77, 150])) == []


def test_a_confirmed_change_flags():
    assert "hr_high" in screen(_history([78, 80, 79, 150, 150]))
    assert "hr_up" in screen(_history([78, 80, 79, 95, 96]))


def test_chronically_abnormal_patients_are_not_flagged_all_day():
    chronic = [c for c in cases if c.category == "chronic_baseline"]
    flagged = sum(bool(screen(history_at(c, t))) for c in chronic for t in range(12))
    assert flagged / (len(chronic) * 12) <= 0.08


def test_two_vitals_off_together_flag_immediately():
    from wardagent.contracts import PatientHistory, Vitals, VitalsReading
    readings = [VitalsReading(t, Vitals(hr=78, rr=16, sbp=122, temp=36.8, spo2=97)) for t in range(4)]
    readings.append(VitalsReading(4, Vitals(hr=95, rr=23, sbp=122, temp=36.8, spo2=97)))
    assert {"hr_up", "rr_up"} <= set(screen(PatientHistory("p", readings, [])))


def test_total_data_loss_is_flagged():
    c = next(c for c in cases if c.category == "noisy_missing")
    h = history_at(c, 3)
    for r in h.vitals[-2:]:
        r.vitals.hr = r.vitals.rr = r.vitals.sbp = r.vitals.temp = r.vitals.spo2 = None
    assert "data_gap" in screen(h)


def test_lab_flag_only_in_the_hour_the_result_arrives():
    c = next(c for c in cases if c.category == "deteriorating")
    arrival = [t for t, s in enumerate(c.steps) if s["labs"]]
    for t in range(12):
        if t not in arrival:
            assert not {"lactate_high", "wbc_abnormal"} & set(screen(history_at(c, t)))


def test_recall_and_noise_on_both_suites():
    from wardagent.watcher.report import watcher_report
    for path in (V1, "data/synthetic_wards/sepsis_sim_v2.jsonl"):
        rep = watcher_report(load_cases(path))
        assert rep["clear"]["recall"] >= 0.95
        assert rep["clear"]["noise_rate"] <= 0.12
