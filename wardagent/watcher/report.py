"""Measure how well the watcher screens patients.

Two things matter. It must flag deteriorating patients quickly (recall), and it should stay
quiet on patients who are fine (noise). Flags raised on a high-risk patient before onset_t
count as noise, because nothing was wrong yet.

    detected     a high-risk case is flagged within `window` hours after onset_t
    delay        hours from onset_t to the first flag
    noise rate   flagged patient-hours / all patient-hours that are not yet (or never) deteriorating
"""
from collections import defaultdict
from statistics import median
from typing import Callable

from wardagent.simulator import Case, history_at
from wardagent.watcher.watcher import screen


def watcher_report(cases: list[Case], screen_fn: Callable = screen, window: int = 4, heartbeat: int = 4) -> dict:
    cats = defaultdict(lambda: {"n": 0, "high": 0, "detected": 0, "delays": [], "noise_hours": 0,
                                "noise_flags": 0, "patients_with_noise_flag": 0})
    ticks = events = 0
    for c in cases:
        row = cats[c.category]
        row["n"] += 1
        row["high"] += c.ground_truth_high_risk
        first_flag_after_onset = None
        flagged_before = False
        for t in range(len(c.steps)):
            flagged = bool(screen_fn(history_at(c, t)))
            ticks += 1
            events += flagged or t % heartbeat == 0
            noisy_hour = (not c.ground_truth_high_risk) or t < (c.onset_t or 0)
            if noisy_hour:
                row["noise_hours"] += 1
                row["noise_flags"] += flagged
                flagged_before |= flagged
            elif flagged and first_flag_after_onset is None:
                first_flag_after_onset = t
        row["patients_with_noise_flag"] += flagged_before
        if c.ground_truth_high_risk:
            delay = None if first_flag_after_onset is None else first_flag_after_onset - c.onset_t
            row["delays"].append(delay)
            row["detected"] += delay is not None and delay <= window

    def pool(keys):
        r = [cats[k] for k in keys]
        high = sum(x["high"] for x in r)
        nh = sum(x["noise_hours"] for x in r)
        return {
            "recall": sum(x["detected"] for x in r) / high if high else None,
            "noise_rate": sum(x["noise_flags"] for x in r) / nh if nh else None,
        }

    clear = [k for k in cats if k != "ambiguous"]
    out = {"categories": {}, "clear": pool(clear), "event_share": events / ticks, "window": window}
    for k, x in sorted(cats.items()):
        seen = [d for d in x["delays"] if d is not None]
        out["categories"][k] = {
            "n": x["n"], "high_risk": x["high"],
            "recall": x["detected"] / x["high"] if x["high"] else None,
            "median_delay": median(seen) if seen else None,
            "noise_rate": x["noise_flags"] / x["noise_hours"] if x["noise_hours"] else None,
            "patients_with_noise_flag": x["patients_with_noise_flag"] / x["n"],
        }
    return out


def _p(v):
    return "  n/a" if v is None else f"{v * 100:4.0f}%"


def print_report(name: str, rep: dict):
    print(f"\n{name}: watcher screening (detected = flagged within {rep['window']}h of onset)")
    print(f"{'category':20s}{'n':>4s}{'recall':>8s}{'delay':>7s}{'noise':>8s}{'pts flagged early/at all':>26s}")
    for k, r in rep["categories"].items():
        d = "  n/a" if r["median_delay"] is None else f"{r['median_delay']:4.1f}h"
        print(f"{k:20s}{r['n']:4d}{_p(r['recall']):>8s}{d:>7s}{_p(r['noise_rate']):>8s}{_p(r['patients_with_noise_flag']):>26s}")
    c = rep["clear"]
    print(f"clear cases (no ambiguous): recall {_p(c['recall'])}, noise rate {_p(c['noise_rate'])}, "
          f"events per tick {rep['event_share']:.2f}")
