"""Shared interfaces for WardAgent.

This file is the agreement between all four members. Build against these types
and signatures. Do not change a field name or signature without posting in the
group first, because other people's code depends on it.

Python 3.11+
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Literal, Optional, Protocol

# ---------------------------------------------------------------------------
# 1. Patient data (produced by the simulator and watcher, read by tools)
# ---------------------------------------------------------------------------
# Any reading can be None when it is missing. Never assume a value is present.

@dataclass
class Vitals:
    hr: Optional[int] = None        # heart rate, beats/min
    rr: Optional[int] = None        # respiratory rate, breaths/min
    sbp: Optional[int] = None       # systolic blood pressure, mmHg
    temp: Optional[float] = None    # temperature, deg C
    spo2: Optional[int] = None      # oxygen saturation, %


@dataclass
class Labs:
    lactate: Optional[float] = None  # mmol/L
    wbc: Optional[float] = None      # x10^9/L


@dataclass
class VitalsReading:
    t: int                           # hour index since the start of the case
    vitals: Vitals
    altered_mentation: bool = False


@dataclass
class LabsReading:
    t: int
    labs: Labs


@dataclass
class PatientHistory:
    patient_id: str                  # pseudonymous id, e.g. "pseudo-1234"
    vitals: list[VitalsReading]
    labs: list[LabsReading]          # may be empty


# ---------------------------------------------------------------------------
# 2. Risk output (produced by compute_sepsis_risk, used by planner and safety)
# ---------------------------------------------------------------------------

Band = Literal["low", "medium", "high"]

@dataclass
class RiskResult:
    risk: float                      # 0 to 1
    band: Band
    confidence: float                # 0 to 1, used for abstention
    model_version: str               # e.g. "sepsis-v2", recorded in the audit log


# ---------------------------------------------------------------------------
# 3. Tool signatures (everything the planner is allowed to call)
# ---------------------------------------------------------------------------

@dataclass
class PageResult:
    paged: bool
    outcome: str                     # e.g. "paged_oncall", "page_failed"


class Tools(Protocol):
    def get_vitals(self, patient_id: str, window_min: int = 60) -> list[VitalsReading]: ...
    def get_labs(self, patient_id: str, window_min: int = 240) -> list[LabsReading]: ...
    def compute_sepsis_risk(self, history: PatientHistory) -> RiskResult: ...
    def draft_summary(self, history: PatientHistory, risk: RiskResult) -> str: ...
    def page_clinician(self, patient_id: str, summary: str) -> PageResult: ...


# ---------------------------------------------------------------------------
# 4. Audit event (matches the README schema, written by the safety layer)
# ---------------------------------------------------------------------------

Action = Literal["monitor", "escalate", "abstain"]

@dataclass
class HumanOverride:
    decision: Literal["accept", "reject", "modify"]
    by: str
    note: str = ""


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class AuditEvent:
    patient_id: str
    agent_version: str               # e.g. "wardagent-0.1.0"
    model_versions: dict[str, str]   # e.g. {"risk": "sepsis-v2", "planner": "gpt-4o-2026"}
    step: str                        # e.g. "compute_sepsis_risk"
    inputs: dict                     # e.g. {"vitals_window_min": 60}
    output: dict                     # e.g. {"risk": 0.81, "band": "high"}
    confidence: Optional[float]
    action: Action
    outcome: str                     # e.g. "paged_oncall"
    human_override: Optional[HumanOverride] = None
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict:
        return asdict(self)
