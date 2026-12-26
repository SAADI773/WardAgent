"""python -m wardagent.simulator --cases data/synthetic_wards/"""
import argparse
from collections import Counter

from wardagent.simulator import WardSimulator, load_cases


def main():
    ap = argparse.ArgumentParser(description="Replay synthetic ward cases.")
    ap.add_argument("--cases", default="data/synthetic_wards/")
    ap.add_argument("--limit", type=int, default=None, help="only replay the first N patients")
    ap.add_argument("--verbose", action="store_true", help="print every tick")
    args = ap.parse_args()

    cases = load_cases(args.cases)
    if args.limit:
        cases = cases[: args.limit]
    sim = WardSimulator(cases)

    n = 0
    for tick in sim.ticks():
        n += 1
        if args.verbose:
            v = tick.history.vitals[-1].vitals
            print(f"t={tick.t:2d} {tick.patient_id} hr={v.hr} rr={v.rr} sbp={v.sbp} temp={v.temp} spo2={v.spo2}")

    cats = Counter(c.category for c in cases)
    print(f"replayed {n} ticks for {len(cases)} patients over {max(len(c.steps) for c in cases)} hours")
    print("categories:", dict(cats))


if __name__ == "__main__":
    main()
