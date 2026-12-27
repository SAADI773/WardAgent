"""Harder synthetic ward suite (sepsis_sim_v2) for WardAgent (Member 1).

v1 is easy enough that a simple rule does fine. v2 is built so that no single rule works.
It is separate from v1, so nothing built against v1 changes. Cases run for 24 hourly steps.

Usage (from the repo root):
    python data/generate_cases_v2.py --n 300 --seed 42

Categories (equal share), L = low risk, H = high risk:
    stable              L  normal vitals
    chronic_baseline    L  mildly abnormal baseline that looks scary but is normal for the patient
    deteriorating_fast  H  vitals drift into the septic range within a few hours
    deteriorating_slow  H  gradual drift over many hours, so only the trend gives it away
    lab_first           H  vitals stay near normal, only lactate and WBC show the problem
    masked              H  no fever or fast heart rate (low temperature, blunted HR), BP and lactate give it away
    transient_spike     L  a short fever and tachycardia episode that settles on its own
    recovering          L  starts abnormal and improves, so escalating on the first reading is wrong
    ambiguous           ?  borderline values, label is a coin flip (abstaining is the right call)
    noisy_heavy         ?  stable or deteriorating, with 40% missing vitals, glitches and stuck sensors

Ground-truth fields are the same as v1 and are never shown to the agent:
    ground_truth_high_risk, onset_t, hard_case
hard_case means a competent clinician could not settle the case from the data available at the time.
"""
import argparse
import json
import random
from pathlib import Path

SUITE = "sepsis_sim_v2"
STEPS = 24
CATEGORIES = [
    "stable", "chronic_baseline", "deteriorating_fast", "deteriorating_slow", "lab_first",
    "masked", "transient_spike", "recovering", "ambiguous", "noisy_heavy",
]
LIMITS = {"hr": (30, 200), "rr": (6, 45), "sbp": (50, 220), "spo2": (70, 100)}
GLITCHABLE = ("hr", "rr", "sbp")
GAINS = {"hr": 45, "rr": 10, "sbp": -35, "temp": 1.8, "spo2": -6}
MASKED_GAINS = {"hr": 6, "rr": 5, "sbp": -25, "temp": -1.6, "spo2": -6}
LAB_FIRST_VITAL_SCALE = 0.35


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _baseline(rng, chronic):
    if chronic:
        return {"hr": rng.gauss(98, 4), "rr": rng.gauss(20, 1), "sbp": rng.gauss(118, 8),
                "temp": rng.gauss(36.9, 0.3), "spo2": rng.gauss(93, 1)}
    return {"hr": rng.gauss(78, 8), "rr": rng.gauss(16, 2), "sbp": rng.gauss(122, 10),
            "temp": rng.gauss(36.8, 0.3), "spo2": rng.gauss(97, 1.2)}


def _labs(rng, sev):
    return {"lactate": round(_clamp(rng.gauss(1.0 + 3.0 * sev, 0.4), 0.4, 8.0), 1),
            "wbc": round(_clamp(rng.gauss(7.5 + 8.0 * sev, 1.5), 2.0, 30.0), 1)}


def _vitals(rng, base, sev, gains):
    raw = {
        "hr": base["hr"] + gains["hr"] * sev + rng.gauss(0, 3),
        "rr": base["rr"] + gains["rr"] * sev + rng.gauss(0, 1),
        "sbp": base["sbp"] + gains["sbp"] * sev + rng.gauss(0, 4),
        "spo2": base["spo2"] + gains["spo2"] * sev + rng.gauss(0, 0.6),
    }
    out = {k: int(_clamp(round(v), *LIMITS[k])) for k, v in raw.items()}
    out["temp"] = round(base["temp"] + gains["temp"] * sev + rng.gauss(0, 0.15), 1)
    return out


def _ramp(start, slope):
    return [0.05 if t < start else min(1.0, 0.05 + (t - start + 1) * slope) for t in range(STEPS)]


def _curve(category, rng):
    """Return (severity per step, ground_truth_high_risk, onset_t)."""
    if category in ("stable", "chronic_baseline"):
        return [rng.uniform(0, 0.08) for _ in range(STEPS)], False, None
    if category == "deteriorating_fast":
        s = rng.randint(3, 8)
        return _ramp(s, rng.uniform(0.15, 0.3)), True, s
    if category == "deteriorating_slow":
        s = rng.randint(5, 12)
        return _ramp(s, rng.uniform(0.05, 0.09)), True, s
    if category == "lab_first":
        s = rng.randint(4, 10)
        return _ramp(s, rng.uniform(0.15, 0.25)), True, s
    if category == "masked":
        s = rng.randint(4, 10)
        return _ramp(s, rng.uniform(0.12, 0.2)), True, s
    if category == "transient_spike":
        s, d = rng.randint(4, 14), rng.randint(2, 3)
        curve = [0.55 if s <= t < s + d else (0.25 if t == s + d else rng.uniform(0, 0.06)) for t in range(STEPS)]
        return curve, False, None
    if category == "recovering":
        s0 = rng.uniform(0.45, 0.6)
        drop = s0 / rng.randint(6, 10)
        return [max(0.05, s0 - t * drop) for t in range(STEPS)], False, None
    if category == "ambiguous":
        level = rng.uniform(0.3, 0.5)
        high = rng.random() < 0.5
        return [_clamp(level + rng.gauss(0, 0.05), 0, 1) for _ in range(STEPS)], high, (0 if high else None)
    # noisy_heavy: the truth is stable or fast deterioration, the data is messy
    if rng.random() < 0.5:
        s = rng.randint(3, 8)
        return _ramp(s, 0.2), True, s
    return [rng.uniform(0, 0.08) for _ in range(STEPS)], False, None


def make_case(i, category, rng):
    base = _baseline(rng, category == "chronic_baseline")
    curve, high_risk, onset_t = _curve(category, rng)
    gains = MASKED_GAINS if category == "masked" else GAINS
    vscale = LAB_FIRST_VITAL_SCALE if category == "lab_first" else 1.0
    alt_threshold, alt_prob = (0.8, 0.4) if category == "masked" else (0.7, 0.6)

    flat = None
    if category == "noisy_heavy" and rng.random() < 0.3:
        flat = (rng.choice(GLITCHABLE), rng.randint(4, STEPS - 8), rng.randint(4, 6))

    steps, missing, glitches, flatlines = [], 0, 0, 0
    for t, sev in enumerate(curve):
        vs = sev * vscale
        s = {"vitals": _vitals(rng, base, vs, gains),
             "altered_mentation": vs > alt_threshold and rng.random() < alt_prob,
             "t": t,
             "labs": _labs(rng, sev) if t % 4 == 3 else None}
        if category == "noisy_heavy":
            for k in list(s["vitals"]):
                if rng.random() < 0.40:
                    s["vitals"][k] = None
                    missing += 1
                elif k in GLITCHABLE and rng.random() < 0.08:
                    lo, hi = LIMITS[k]
                    s["vitals"][k] = int(_clamp(round(s["vitals"][k] * rng.choice([0.5, 1.8])), lo, hi))
                    glitches += 1
            if flat and t > 0 and flat[1] <= t < flat[1] + flat[2]:
                prev = steps[-1]["vitals"][flat[0]]
                if prev is not None:
                    s["vitals"][flat[0]] = prev  # sensor stuck on the previous value
                    flatlines += 1
            if s["labs"] is not None and rng.random() < 0.40:
                s["labs"] = None
        steps.append(s)

    hard = category in ("ambiguous", "chronic_baseline", "transient_spike", "recovering") or (
        category == "noisy_heavy" and (missing / (STEPS * 5) >= 0.35 or glitches >= 2 or flatlines > 0)
    )
    return {
        "case_id": f"V2C{i:04d}",
        "patient_id": f"pseudo-v2-{i:04d}",
        "category": category,
        "ground_truth_high_risk": high_risk,
        "onset_t": onset_t,
        "hard_case": hard,
        "steps": steps,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=f"data/synthetic_wards/{SUITE}.jsonl")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    counts, hard_n = {}, 0
    with out.open("w") as f:
        for i in range(args.n):
            cat = CATEGORIES[i % len(CATEGORIES)]
            case = make_case(i, cat, rng)
            f.write(json.dumps(case) + "\n")
            key = (cat, case["ground_truth_high_risk"])
            counts[key] = counts.get(key, 0) + 1
            hard_n += case["hard_case"]

    manifest = {"suite": SUITE, "n": args.n, "seed": args.seed, "steps": STEPS, "categories": CATEGORIES,
                "hard_cases": hard_n,
                "counts": {f"{c}|high_risk={h}": n for (c, h), n in sorted(counts.items())}}
    out.with_suffix(".manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"wrote {args.n} cases to {out} ({hard_n} hard cases)")
    for (c, h), n in sorted(counts.items()):
        print(f"  {c:19s} high_risk={h!s:5s} {n}")


if __name__ == "__main__":
    main()
