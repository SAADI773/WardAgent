import pytest

from wardagent.simulator import WardSimulator, load_cases

DATA = "data/synthetic_wards/sepsis_sim_v1.jsonl"


@pytest.fixture(scope="module")
def cases():
    return load_cases(DATA)[:20]


def test_tick_count(cases):
    ticks = list(WardSimulator(cases).ticks())
    assert len(ticks) == len(cases) * 12


def test_history_grows_and_has_no_future(cases):
    for tick in WardSimulator(cases[:5]).ticks():
        assert len(tick.history.vitals) == tick.t + 1
        assert max(r.t for r in tick.history.vitals) == tick.t
        assert all(r.t <= tick.t for r in tick.history.labs)


def test_tick_has_no_ground_truth(cases):
    tick = next(WardSimulator(cases).ticks())
    assert not hasattr(tick, "ground_truth_high_risk")
    assert not hasattr(tick.history, "ground_truth_high_risk")


def test_ehr_never_returns_future_data(cases):
    sim = WardSimulator(cases[:3])
    pid = cases[0].patient_id
    assert sim.ehr.get_vitals(pid) == []  # clock not started
    for tick in sim.ticks():
        if tick.patient_id == pid and tick.t == 5:
            readings = sim.ehr.get_vitals(pid, window_min=120)
            assert [r.t for r in readings] == [3, 4, 5]
            labs = sim.ehr.get_labs(pid, window_min=240)
            assert all(r.t <= 5 for r in labs)
            break
