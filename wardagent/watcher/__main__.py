"""python -m wardagent.watcher --suite sepsis_sim_v1 sepsis_sim_v2 --window 4"""
import argparse
from pathlib import Path

from wardagent.simulator import load_cases
from wardagent.watcher.report import print_report, watcher_report


def main():
    ap = argparse.ArgumentParser(description="Measure watcher recall and noise on a suite.")
    ap.add_argument("--suite", nargs="+", default=["sepsis_sim_v1", "sepsis_sim_v2"])
    ap.add_argument("--data-dir", default="data/synthetic_wards")
    ap.add_argument("--window", type=int, default=4, help="hours after onset that still count as detected")
    args = ap.parse_args()
    for s in args.suite:
        print_report(s, watcher_report(load_cases(Path(args.data_dir) / f"{s}.jsonl"), window=args.window))


if __name__ == "__main__":
    main()
