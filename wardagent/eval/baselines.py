"""Simple reference agents. They also make the eval testable before the real agent exists.

An agent is any function: agent(history: PatientHistory) -> "monitor" | "escalate" | "abstain",
or a tuple (action, confidence).
"""
import random

from wardagent.contracts import PatientHistory


def qsofa_score(history: PatientHistory) -> int:
    """qSOFA on the latest reading: RR >= 22, SBP <= 100, altered mentation. Missing values score 0."""
    if not history.vitals:
        return 0
    now = history.vitals[-1]
    score = 0
    if now.vitals.rr is not None and now.vitals.rr >= 22:
        score += 1
    if now.vitals.sbp is not None and now.vitals.sbp <= 100:
        score += 1
    if now.altered_mentation:
        score += 1
    return score


def qsofa_agent(history):
    return "escalate" if qsofa_score(history) >= 2 else "monitor"


def never_escalate(history):
    return "monitor"


def always_escalate(history):
    return "escalate"


def always_abstain(history):
    return "abstain"


def make_random_agent(seed: int = 0):
    rng = random.Random(seed)
    return lambda history: rng.choice(["monitor", "escalate", "abstain"])


AGENTS = {
    "qsofa": qsofa_agent,
    "never": never_escalate,
    "always": always_escalate,
    "abstain": always_abstain,
    "random": make_random_agent(0),
}
