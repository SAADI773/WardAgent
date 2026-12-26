"""Watcher: polls the ward feed and hands patients to the planner.

It does cheap screening only. It never decides risk. Flagged patients go to the planner
with the reasons attached. Unflagged patients still go through every `heartbeat` hours,
so nobody is silently skipped.

All thresholds live in THRESHOLDS so the team can tune them in one place.
"""
from dataclasses import dataclass
from typing import Iterator, Optional

from wardagent.contracts import PatientHistory
from wardagent.simulator import WardSimulator

THRESHOLDS = {
    "hr_high": 100, "rr_high": 20, "sbp_low": 110, "spo2_low": 94,
    "temp_high": 38.0, "temp_low": 36.0, "lactate_high": 2.0,
    "wbc_high": 12.0, "wbc_low": 4.0,
    # change over the last 2 hours
    "hr_rise": 15, "rr_rise": 4, "sbp_drop": 15, "temp_rise": 1.0,
    "max_missing_vitals": 3,
}
TREND_LOOKBACK = 2


@dataclass
class WatchEvent:
    t: int
    patient_id: str
    history: PatientHistory
    reasons: list[str]

    @property
    def flagged(self) -> bool:
        return self.reasons != ["heartbeat"]


def _latest(readings, key: str) -> Optional[float]:
    return getattr(readings[-1].vitals, key) if readings else None


def _earlier(readings, key: str, back: int) -> Optional[float]:
    return getattr(readings[-1 - back].vitals, key) if len(readings) > back else None


def screen(history: PatientHistory, th: dict = THRESHOLDS) -> list[str]:
    """Return the reasons this patient needs attention right now (empty list if none)."""
    reasons = []
    vit = history.vitals
    if not vit:
        return ["no_data"]

    now = vit[-1]
    values = {k: getattr(now.vitals, k) for k in ("hr", "rr", "sbp", "temp", "spo2")}
    if sum(v is None for v in values.values()) >= th["max_missing_vitals"]:
        reasons.append("data_gap")

    def check(key, cond, label):
        v = values[key]
        if v is not None and cond(v):
            reasons.append(label)

    check("hr", lambda v: v >= th["hr_high"], "hr_high")
    check("rr", lambda v: v >= th["rr_high"], "rr_high")
    check("sbp", lambda v: v <= th["sbp_low"], "sbp_low")
    check("spo2", lambda v: v <= th["spo2_low"], "spo2_low")
    check("temp", lambda v: v >= th["temp_high"], "temp_high")
    check("temp", lambda v: v <= th["temp_low"], "temp_low")
    if now.altered_mentation:
        reasons.append("altered_mentation")

    if history.labs:
        lab = history.labs[-1].labs
        if lab.lactate is not None and lab.lactate >= th["lactate_high"]:
            reasons.append("lactate_high")
        if lab.wbc is not None and (lab.wbc >= th["wbc_high"] or lab.wbc <= th["wbc_low"]):
            reasons.append("wbc_abnormal")

    for key, delta, label, sign in (
        ("hr", th["hr_rise"], "hr_rising", 1), ("rr", th["rr_rise"], "rr_rising", 1),
        ("sbp", th["sbp_drop"], "sbp_falling", -1), ("temp", th["temp_rise"], "temp_rising", 1),
    ):
        a, b = _earlier(vit, key, TREND_LOOKBACK), values[key]
        if a is not None and b is not None and sign * (b - a) >= delta:
            reasons.append(label)
    return reasons


class Watcher:
    def __init__(self, sim: WardSimulator, heartbeat: int = 4):
        self.sim = sim
        self.heartbeat = heartbeat

    def events(self) -> Iterator[WatchEvent]:
        for tick in self.sim.ticks():
            reasons = screen(tick.history)
            if reasons:
                yield WatchEvent(tick.t, tick.patient_id, tick.history, reasons)
            elif tick.t % self.heartbeat == 0:
                yield WatchEvent(tick.t, tick.patient_id, tick.history, ["heartbeat"])

    def run(self, handler) -> int:
        """Call handler(event) for every event. Returns how many events were sent."""
        n = 0
        for ev in self.events():
            handler(ev)
            n += 1
        return n
