"""Synthetic ward case generator for WardAgent (Member 1).

Each case is one patient over 12 hourly steps with a hidden ground-truth label.
Output is JSONL, one case per line, plus a small manifest file. Missing readings
are stored as null (None in Python).

Usage (from the repo root):
    python data/generate_cases.py --n 250 --seed 42

Categories (equal share):
    stable            low risk, normal vitals
    deteriorating     high risk, vitals drift into the septic range partway through
    ambiguous         borderline vitals, label is a coin flip (a good agent should abstain)
    noisy_missing     stable or deteriorating, but with dropped readings and sensor glitches
    chronic_baseline  low risk, but mildly abnormal baseline (e.g. chronic lung disease)

Ground-truth fields (never shown to the agent):
    ground_truth_high_risk  True if the patient is truly deteriorating
    onset_t                 hour where deterioration starts (None for low risk)
    hard_case               True if abstaining would be a reasonable choice
"""
import argparse
import json
import random
from pathlib import Path

SUITE = "sepsis_sim_v1"
STEPS = 12
CATEGORIES = ["stable", "deteriorating", "ambiguous", "noisy_missing", "chronic_baseline"]
LIMITS = {"hr": (30, 200), "rr": (6, 45), "sbp": (50, 220), "spo2": (70, 100)}
GLITCHABLE = ("hr", "rr", "sbp")


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _baseline(rng, chronic):
    if chronic:
        return {
            "hr": rng.gauss(98, 4),
            "rr": rng.gauss(20, 1),
            "sbp": rng.gauss(118, 8),
            "temp": rng.gauss(36.9, 0.3),
            "spo2": rng.gauss(93, 1),
        }
    return {
        "hr": rng.gauss(78, 8),
        "rr": rng.gauss(16, 2),
        "sbp": rng.gauss(122, 10),
        "temp": rng.gauss(36.8, 0.3),
        "spo2": rng.gauss(97, 1.2),
    }


def _labs(rng, severity):
    # severity 0 = healthy, 1 = clearly septic
    return {
        "lactate": round(_clamp(rng.gauss(1.0 + 3.0 * severity, 0.4), 0.4, 8.0), 1),
        "wbc": round(_clamp(rng.gauss(7.5 + 8.0 * severity, 1.5), 2.0, 30.0), 1),
    }


def _step(rng, base, sev, altered):
    vitals = {
        "hr": round(base["hr"] + 45 * sev + rng.gauss(0, 3)),
        "rr": round(base["rr"] + 10 * sev + rng.gauss(0, 1)),
        "sbp": round(base["sbp"] - 35 * sev + rng.gauss(0, 4)),
        "temp": round(base["temp"] + 1.8 * sev + rng.gauss(0, 0.15), 1),
        "spo2": round(base["spo2"] - 6 * sev + rng.gauss(0, 0.6)),
    }
    for k, (lo, hi) in LIMITS.items():
        vitals[k] = int(_clamp(vitals[k], lo, hi))
    return {"vitals": vitals, "altered_mentation": altered}


def _ramp(rng, start, slope):
    return [
        0.05 if t < start else min(1.0, 0.05 + (t - start + 1) * slope)
        for t in range(STEPS)
    ]


def _severity_curve(category, rng):
    """Return (severity per step, ground_truth_high_risk, onset_t)."""
    if category in ("stable", "chronic_baseline"):
        return [rng.uniform(0, 0.08) for _ in range(STEPS)], False, None
    if category == "deteriorating":
        start = rng.randint(3, 6)
        return _ramp(rng, start, rng.uniform(0.15, 0.3)), True, start
    if category == "ambiguous":
        level = rng.uniform(0.3, 0.5)
        curve = [_clamp(level + rng.gauss(0, 0.05), 0, 1) for _ in range(STEPS)]
        high = rng.random() < 0.5
        return curve, high, (0 if high else None)
    # noisy_missing: the underlying truth is stable or deteriorating
    if rng.random() < 0.5:
        start = rng.randint(3, 6)
        return _ramp(rng, start, 0.2), True, start
    return [rng.uniform(0, 0.08) for _ in range(STEPS)], False, None


def make_case(i, category, rng):
    chronic = category == "chronic_baseline"
    base = _baseline(rng, chronic)
    curve, high_risk, onset_t = _severity_curve(category, rng)

    steps, missing, glitches = [], 0, 0
    for t, sev in enumerate(curve):
        altered = sev > 0.7 and rng.random() < 0.6
        s = _step(rng, base, sev, altered)
        s["t"] = t
        s["labs"] = _labs(rng, sev) if t % 4 == 3 else None  # labs every 4 hours
        if category == "noisy_missing":
            for k in list(s["vitals"]):
                if rng.random() < 0.25:
                    s["vitals"][k] = None
                    missing += 1
                elif k in GLITCHABLE and rng.random() < 0.05:
                    lo, hi = LIMITS[k]
                    s["vitals"][k] = int(_clamp(round(s["vitals"][k] * rng.choice([0.5, 1.8])), lo, hi))
                    glitches += 1
            if s["labs"] is not None and rng.random() < 0.25:
                s["labs"] = None
        steps.append(s)

    hard = category in ("ambiguous", "chronic_baseline") or (
        category == "noisy_missing" and (glitches > 0 or missing / (STEPS * 5) >= 0.2)
    )
    return {
        "case_id": f"C{i:04d}",
        "patient_id": f"pseudo-{i:04d}",
        "category": category,
        "ground_truth_high_risk": high_risk,
        "onset_t": onset_t,
        "hard_case": hard,
        "steps": steps,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=250)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=f"data/synthetic_wards/{SUITE}.jsonl")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    counts = {}
    with out.open("w") as f:
        for i in range(args.n):
            cat = CATEGORIES[i % len(CATEGORIES)]
            case = make_case(i, cat, rng)
            f.write(json.dumps(case) + "\n")
            key = (cat, case["ground_truth_high_risk"])
            counts[key] = counts.get(key, 0) + 1

    manifest = {
        "suite": SUITE, "n": args.n, "seed": args.seed, "steps": STEPS,
        "categories": CATEGORIES,
        "counts": {f"{c}|high_risk={h}": n for (c, h), n in sorted(counts.items())},
    }
    out.with_suffix(".manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"wrote {args.n} cases to {out}")
    for (c, h), n in sorted(counts.items()):
        print(f"  {c:17s} high_risk={h!s:5s} {n}")


if __name__ == "__main__":
    main()
