import json

from data.generate_cases import CATEGORIES, STEPS, main as gen_main
import sys


def generate(tmp_path, n=50, seed=1):
    out = tmp_path / "cases.jsonl"
    old = sys.argv
    sys.argv = ["generate_cases.py", "--n", str(n), "--seed", str(seed), "--out", str(out)]
    try:
        gen_main()
    finally:
        sys.argv = old
    return out, [json.loads(l) for l in out.read_text().splitlines()]


def test_schema_and_counts(tmp_path):
    _, cases = generate(tmp_path, n=50)
    assert len(cases) == 50
    for c in cases:
        assert {"case_id", "patient_id", "category", "ground_truth_high_risk", "onset_t", "hard_case", "steps"} <= c.keys()
        assert len(c["steps"]) == STEPS
        assert [s["t"] for s in c["steps"]] == list(range(STEPS))
    assert {c["category"] for c in cases} == set(CATEGORIES)


def test_labels_match_categories(tmp_path):
    _, cases = generate(tmp_path, n=100)
    for c in cases:
        if c["category"] in ("stable", "chronic_baseline"):
            assert c["ground_truth_high_risk"] is False and c["onset_t"] is None
        if c["category"] == "deteriorating":
            assert c["ground_truth_high_risk"] is True and c["onset_t"] is not None
        if c["ground_truth_high_risk"]:
            assert c["onset_t"] is not None


def test_same_seed_same_file(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a, _ = generate(tmp_path / "a", n=20, seed=7)
    b, _ = generate(tmp_path / "b", n=20, seed=7)
    assert a.read_text() == b.read_text()


def test_only_noisy_cases_have_missing_vitals(tmp_path):
    _, cases = generate(tmp_path, n=100)
    for c in cases:
        has_missing = any(v is None for s in c["steps"] for v in s["vitals"].values())
        if c["category"] != "noisy_missing":
            assert not has_missing
