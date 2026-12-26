"""Run an agent over the simulator, or read decisions back from an audit log."""
import json
from pathlib import Path

from wardagent.eval.metrics import ACTIONS, Decision
from wardagent.simulator import Case, WardSimulator
from wardagent.watcher import Watcher


def _normalize(result):
    action, conf = (result if isinstance(result, tuple) else (result, None))
    if action not in ACTIONS:
        raise ValueError(f"agent returned {action!r}, expected one of {ACTIONS}")
    return action, conf


def run_agent(agent, cases: list[Case], via_watcher: bool = False, heartbeat: int = 4) -> list[Decision]:
    """Call agent(history) once per tick (or once per watcher event) and collect decisions.

    The agent only ever sees a PatientHistory, never the ground truth.
    """
    sim = WardSimulator(cases)
    source = Watcher(sim, heartbeat).events() if via_watcher else sim.ticks()
    decisions = []
    for item in source:
        action, conf = _normalize(agent(item.history))
        decisions.append(Decision(item.patient_id, item.t, action, conf))
    return decisions


def from_audit_log(path) -> list[Decision]:
    """Read decisions from the audit log (JSONL of AuditEvent dicts).

    Needs inputs["t"] (the hour the decision was made at) on each event. If it is missing,
    the event's position in that patient's log is used as t.
    """
    decisions, seq = [], {}
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        if e.get("action") not in ACTIONS:
            continue
        pid = e["patient_id"]
        t = (e.get("inputs") or {}).get("t")
        if t is None:
            t = seq.get(pid, 0)
        seq[pid] = seq.get(pid, 0) + 1
        decisions.append(Decision(pid, int(t), e["action"], e.get("confidence")))
    return decisions
