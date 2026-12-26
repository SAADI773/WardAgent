"""Watcher: polls the ward feed and hands patients to the planner.

It does cheap screening only. It never decides risk. Flagged patients go to the planner
with the reasons attached. Unflagged patients still go through every `heartbeat` hours,
so nobody is silently skipped.

Screening uses two kinds of rule:
  danger rules    a vital is in a dangerous range for anyone (e.g. SBP <= 100)
  baseline rules  a vital has moved a lot from this patient's own baseline, taken as the
                  median of their first 3 readings (so a chronically abnormal patient is not
                  flagged all day, and a patient who is dropping from a normal start is)

A vital only raises a flag when the reading is confirmed: the previous reading of the same
vital must be in a flagged zone too, or a second vital must be off at the same time. This stops
single glitches from paging anyone.
Lab values and altered mentation are not confirmed, because labs only arrive every few hours.
A lab result raises its flag only in the hour it arrives, not for the hours after.

All thresholds live in THRESHOLDS so the team can tune them in one place.
Measure the effect with: python -m wardagent.watcher
"""
from dataclasses import dataclass
from statistics import median
from typing import Iterator, Optional

from wardagent.contracts import PatientHistory
from wardagent.simulator import WardSimulator

THRESHOLDS = {
    # dangerous for anyone
    "hr_danger": 120, "rr_danger": 24, "sbp_danger": 100, "spo2_danger": 90,
    "temp_high_danger": 38.5, "temp_low_danger": 35.5,
    # change from the patient's own baseline
    "hr_rise": 12, "rr_rise": 3, "sbp_drop": 15, "spo2_drop": 3, "temp_shift": 1.0,
    # labs
    "lactate_high": 2.0, "wbc_high": 12.0, "wbc_low": 4.0,
}
VITAL_KEYS = ("hr", "rr", "sbp", "temp", "spo2")
BASELINE_READINGS = 3


@dataclass
class WatchEvent:
    t: int
    patient_id: str
    history: PatientHistory
    reasons: list[str]

    @property
    def flagged(self) -> bool:
        return self.reasons != ["heartbeat"]


def _baseline(vit, key: str) -> Optional[float]:
    vals = [getattr(r.vitals, key) for r in vit[:BASELINE_READINGS]]
    vals = [v for v in vals if v is not None]
    return median(vals) if vals else None


def _zone(key: str, v: float, base: Optional[float], th: dict) -> Optional[str]:
    """Name the zone this value is in, or None if it looks fine."""
    if key == "hr":
        if v >= th["hr_danger"]:
            return "hr_high"
        if base is not None and v - base >= th["hr_rise"]:
            return "hr_up"
    elif key == "rr":
        if v >= th["rr_danger"]:
            return "rr_high"
        if base is not None and v - base >= th["rr_rise"]:
            return "rr_up"
    elif key == "sbp":
        if v <= th["sbp_danger"]:
            return "sbp_low"
        if base is not None and base - v >= th["sbp_drop"]:
            return "sbp_down"
    elif key == "spo2":
        if v <= th["spo2_danger"]:
            return "spo2_low"
        if base is not None and base - v >= th["spo2_drop"]:
            return "spo2_down"
    elif key == "temp":
        if v >= th["temp_high_danger"]:
            return "temp_high"
        if v <= th["temp_low_danger"]:
            return "temp_low"
        if base is not None and v - base >= th["temp_shift"]:
            return "temp_up"
        if base is not None and base - v >= th["temp_shift"]:
            return "temp_down"
    return None


def screen(history: PatientHistory, th: dict = THRESHOLDS) -> list[str]:
    """Return the reasons this patient needs attention right now (empty list if none)."""
    vit = history.vitals
    if not vit:
        return ["no_data"]
    reasons = []

    blind = lambda r: all(getattr(r.vitals, k) is None for k in VITAL_KEYS)
    if len(vit) >= 2 and blind(vit[-1]) and blind(vit[-2]):
        reasons.append("data_gap")

    pending, confirmed = {}, {}
    for key in VITAL_KEYS:
        latest = getattr(vit[-1].vitals, key)
        if latest is None:
            continue
        base = _baseline(vit, key)
        zone = _zone(key, latest, base, th)
        if zone is None:
            continue
        pending[key] = zone
        earlier = [getattr(r.vitals, key) for r in vit[:-1] if getattr(r.vitals, key) is not None]
        if not earlier or _zone(key, earlier[-1], base, th) is not None:
            confirmed[key] = zone
    # two vitals off at the same time confirm each other, a lone glitch does not
    reasons.extend((pending if len(pending) >= 2 else confirmed).values())

    if vit[-1].altered_mentation:
        reasons.append("altered_mentation")

    if history.labs and history.labs[-1].t == vit[-1].t:  # only in the hour a new result arrives
        lab = history.labs[-1].labs
        if lab.lactate is not None and lab.lactate >= th["lactate_high"]:
            reasons.append("lactate_high")
        if lab.wbc is not None and (lab.wbc >= th["wbc_high"] or lab.wbc <= th["wbc_low"]):
            reasons.append("wbc_abnormal")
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
