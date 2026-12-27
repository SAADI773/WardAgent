"""Load synthetic cases from disk and turn them into contract types."""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from wardagent.contracts import Labs, LabsReading, PatientHistory, Vitals, VitalsReading


@dataclass
class Case:
    """One synthetic patient, including the hidden ground truth.

    The agent must never receive this object. It only ever sees PatientHistory.
    """
    case_id: str
    patient_id: str
    category: str
    ground_truth_high_risk: bool
    onset_t: Optional[int]
    hard_case: bool
    steps: list

    @classmethod
    def from_dict(cls, d: dict) -> "Case":
        return cls(
            case_id=d["case_id"],
            patient_id=d["patient_id"],
            category=d["category"],
            ground_truth_high_risk=d["ground_truth_high_risk"],
            onset_t=d.get("onset_t"),
            hard_case=d.get("hard_case", False),
            steps=d["steps"],
        )


def load_cases(path) -> list[Case]:
    """Load one .jsonl file, or every .jsonl file in a directory."""
    p = Path(path)
    files = sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    if not files or not all(f.exists() for f in files):
        raise FileNotFoundError(f"no case files found at {path}. Run data/generate_cases.py first.")
    cases = []
    for f in files:
        with f.open() as fh:
            cases.extend(Case.from_dict(json.loads(line)) for line in fh if line.strip())
    return cases


def vitals_reading(step: dict) -> VitalsReading:
    return VitalsReading(
        t=step["t"],
        vitals=Vitals(**step["vitals"]),
        altered_mentation=step["altered_mentation"],
    )


def labs_reading(step: dict) -> Optional[LabsReading]:
    return LabsReading(t=step["t"], labs=Labs(**step["labs"])) if step["labs"] else None


def history_at(case: Case, t: int) -> PatientHistory:
    """Everything the ward knows about this patient up to and including hour t."""
    seen = [s for s in case.steps if s["t"] <= t]
    return PatientHistory(
        patient_id=case.patient_id,
        vitals=[vitals_reading(s) for s in seen],
        labs=[r for r in (labs_reading(s) for s in seen) if r is not None],
    )
