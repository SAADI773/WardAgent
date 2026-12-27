# Member 1: data, simulator, watcher and evaluation

This covers everything that produces test data and measures the agent. Nothing in here makes clinical decisions.

## Quick start

Run these from the repo root. Everything uses the Python standard library, and pytest is only needed for the tests.

```
python data/generate_cases.py                      # easy suite, writes sepsis_sim_v1.jsonl
python data/generate_cases_v2.py                   # hard suite, writes sepsis_sim_v2.jsonl
python -m wardagent.simulator --cases data/synthetic_wards/sepsis_sim_v1.jsonl --limit 10
python -m wardagent.eval --suite sepsis_sim_v1 --agent qsofa
python -m wardagent.eval --suite sepsis_sim_v2 --agent qsofa
python -m pytest
```

## What is in the data

The suite has 250 cases of 12 hourly readings each, 50 per category: stable, deteriorating, ambiguous, noisy_missing and chronic_baseline. Each case carries a hidden label (`ground_truth_high_risk`), the hour deterioration starts (`onset_t`), and a `hard_case` flag that marks cases where abstaining is a fair choice. The agent never sees these fields. It only gets a `PatientHistory` from `contracts.py`.

Use the same seed to get the same data.

## The two suites

v1 is the easy suite and is what everyone should build against first. v2 is harder and is the one to test on before calling anything done. It has 300 cases of 24 hourly readings in ten categories. Four of them hide the problem on purpose: `deteriorating_slow` (only the trend shows it), `lab_first` (vitals stay near normal and only lactate and WBC move), `masked` (cold and with a blunted heart rate instead of fever and tachycardia), and `noisy_heavy` (40% of vitals missing, glitches and stuck sensors). Three more are false-alarm bait for an agent that is too jumpy: `transient_spike`, `recovering` and `chronic_baseline`. Patient ids in v2 start with `pseudo-v2-`, so the two suites never clash if they are loaded together.

Run the eval on v2 with `python -m wardagent.eval --suite sepsis_sim_v2`. Change `--seed` or `--n` to make a bigger or different suite.

## How the other members plug in

**Member 2 (tools).** `WardSimulator.ehr` is a fake EHR with `get_vitals(patient_id, window_min)` and `get_labs(patient_id, window_min)`. It only returns data up to the current simulated hour, so there is no peeking at the future. Windows are in minutes and include their boundary, so `window_min=60` returns the last two hourly readings.

**Member 3 (planner).** The `Watcher` yields `WatchEvent(t, patient_id, history, reasons)`. Flagged patients come through immediately with the reasons attached, and quiet patients come through every 4 hours as a heartbeat. `WatchEvent` is defined in the watcher module for now. If you want it in `contracts.py`, we should agree on that in the group.

**Member 4 (safety and audit).** The eval can score your audit log directly with `--audit-log path/to/audit.jsonl`. For this to work, each event needs `inputs["t"]` set to the simulated hour of the decision. The `action` field must be `monitor`, `escalate` or `abstain`.

To test an agent without the full pipeline, write a function that takes a `PatientHistory` and returns an action (or `(action, confidence)`), then call `run_agent(agent, cases)` and `score(cases, decisions)` from `wardagent.eval`.

## How the watcher screens patients

The watcher does cheap screening only. It never decides risk, that is the planner's job. It flags a patient when a vital is in a dangerous range for anyone (for example SBP of 100 or lower), or when a vital has moved a long way from that patient's own baseline (the median of their first 3 readings). The baseline rule is what stops a patient with chronically odd vitals from being flagged all day. A vital only counts when it is confirmed by the previous reading, or when a second vital is off at the same time, so a single sensor glitch does not page anyone. Lab results flag only in the hour they arrive. Quiet patients still go through every 4 hours.

Check how it is doing with `python -m wardagent.watcher`. It reports recall (flagged within 4 hours of onset) and noise (share of healthy patient-hours that get flagged) for every category. All thresholds are in `THRESHOLDS` at the top of `wardagent/watcher/watcher.py`.

| | First version | Now |
|---|---|---|
| Noise on stable patients (v1) | 28% | 2% |
| Chronic patients flagged | 100% of hours | 3% of hours |
| Noise on clear cases (v1 / v2) | 55% / 54% | 5% / 8% |
| Recall on clear cases (v1 / v2) | 100% / 99% | 100% / 100% |

Known limit: `ambiguous` patients start borderline and stay there, so the baseline rule rarely fires on them. They still reach the planner every 4 hours through the heartbeat, which is the right place for the abstain decision.

## How the metrics are defined

Each patient gets one outcome. It is **escalated** if the agent escalated at any hour, **abstained** if it never escalated but abstained at least once, and **monitored** otherwise.

- Missed high-risk rate is the share of truly high-risk patients who ended up monitored. An abstained high-risk patient counts as handed to a human, so it is reported separately and not counted as missed.
- False escalation rate is the share of low-risk patients who were escalated.
- Abstention precision is the share of abstained patients that were `hard_case`.
- Time to escalation is measured in hours from `onset_t` to the first escalation. The reduction is compared with a qSOFA rule baseline that runs on the same data.

These targets come from the README. The clinician trust score (4 out of 5) needs real clinicians, so the eval does not compute it.

Read the metrics together. An agent that escalates everything has no misses and escalates fast, and it fails on false escalations. An agent that abstains on everything has no misses and no false escalations, and it fails on abstention precision.

## Reference results

On v1 the qSOFA rule alone misses 18.3% of high-risk cases and escalates 2.5% of low-risk cases. On v2 it misses 30.4% and escalates 16.4%, and it never fires at all on 28 of the 30 `lab_first` cases. That gap is the room the real agent has to improve.

## Choices to confirm with the group

These are my definitions, and Saad may want them different: the false escalation rate as a share of low-risk patients, and the `hard_case` rule for abstention precision. Both are in `wardagent/eval/metrics.py` and are quick to change.
