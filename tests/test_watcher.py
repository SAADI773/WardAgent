from wardagent.eval.baselines import qsofa_score
from wardagent.simulator import WardSimulator, history_at, load_cases
from wardagent.watcher import Watcher, screen

cases = load_cases("data/synthetic_wards/sepsis_sim_v1.jsonl")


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


def test_missing_data_is_flagged():
    c = next(c for c in cases if c.category == "noisy_missing")
    h = history_at(c, 0)
    h.vitals[-1].vitals.hr = h.vitals[-1].vitals.rr = h.vitals[-1].vitals.sbp = None
    assert "data_gap" in screen(h)
