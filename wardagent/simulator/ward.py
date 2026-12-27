"""Replay synthetic cases hour by hour, like a live ward feed."""
from dataclasses import dataclass
from typing import Iterator

from wardagent.contracts import LabsReading, PatientHistory, VitalsReading
from wardagent.simulator.loader import Case, history_at, labs_reading, vitals_reading


@dataclass
class Tick:
    t: int
    patient_id: str
    history: PatientHistory


class SimulatedEHR:
    """Fake EHR backend for Member 2's tools. It only returns data up to the simulator clock.

    Window sizes are in minutes. Readings are hourly, and the window includes its boundary,
    so window_min=60 returns the previous hour and the current hour.
    """

    def __init__(self, sim: "WardSimulator"):
        self._sim = sim

    def _steps(self, patient_id: str, window_min: int):
        case = self._sim.cases_by_id[patient_id]
        now = self._sim.now_t
        lo = max(0, now - window_min // 60)
        return [s for s in case.steps if lo <= s["t"] <= now]

    def get_vitals(self, patient_id: str, window_min: int = 60) -> list[VitalsReading]:
        return [vitals_reading(s) for s in self._steps(patient_id, window_min)]

    def get_labs(self, patient_id: str, window_min: int = 240) -> list[LabsReading]:
        return [r for r in (labs_reading(s) for s in self._steps(patient_id, window_min)) if r]


class WardSimulator:
    def __init__(self, cases: list[Case]):
        self.cases = cases
        self.cases_by_id = {c.patient_id: c for c in cases}
        self.now_t = -1
        self.ehr = SimulatedEHR(self)

    def ticks(self) -> Iterator[Tick]:
        """Yield one Tick per patient per hour, hour by hour."""
        horizon = max(len(c.steps) for c in self.cases)
        for t in range(horizon):
            self.now_t = t
            for c in self.cases:
                if t < len(c.steps):
                    yield Tick(t=t, patient_id=c.patient_id, history=history_at(c, t))

    def ground_truth(self) -> dict[str, Case]:
        """For the eval only. Never pass this to the agent."""
        return self.cases_by_id
