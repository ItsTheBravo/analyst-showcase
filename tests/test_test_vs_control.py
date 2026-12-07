"""The test-versus-control analysis: the formula, the intervals, the planted answer, and that the write-up matches the data."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "test_vs_control"))

import analysis as a  # noqa: E402
import report  # noqa: E402
import synthetic  # noqa: E402


@pytest.fixture(scope="module")
def table():
    return a.store_table(*synthetic.generate())


def tiny(changes_pilot, changes_comparison, baselines_pilot=None, baselines_comparison=None):
    rows = []
    for group, changes, baselines in (("pilot", changes_pilot, baselines_pilot), ("comparison", changes_comparison, baselines_comparison)):
        for i, change in enumerate(changes):
            baseline = baselines[i] if baselines else 50.0
            rep = f"{group[0].upper()}{i % 2}"
            rows.append({"store_id": f"{group}{i}", "format": "small", "rep_now": rep, "rep_at_baseline": rep,
                         "group_now": group, "group_at_baseline": group, "baseline": baseline,
                         "now": baseline + change, "change": change})
    return pd.DataFrame(rows)


def test_the_lead_is_the_pilot_change_minus_the_comparison_change():
    assert a.lead(tiny([10, 20], [0, 10])) == pytest.approx(10.0)


def test_holding_the_baseline_level_removes_a_pure_regression_to_the_mean():
    # Everyone closes half the distance to 50, pilot stores simply start lower: the raw lead is not a pilot effect.
    pilot_base, comparison_base = [30, 34, 38, 42], [50, 54, 58, 62]
    t = tiny([0.5 * (50 - b) for b in pilot_base], [0.5 * (50 - b) for b in comparison_base], pilot_base, comparison_base)
    assert a.lead(t) > 5
    assert a.baseline_adjusted_lead(t) == pytest.approx(0.0, abs=1e-9)


def test_resampling_reps_gives_a_wider_interval_than_treating_stores_as_independent(table):
    main, naive = a.rep_bootstrap(table), a.naive_interval(table)
    assert main.lead == pytest.approx(naive.lead)
    assert (main.high - main.low) > (naive.high - naive.low)


def test_the_planted_effect_is_inside_the_headline_and_each_format_interval(table):
    planted = table.groupby("group_now")["planted_gain"].mean()
    assert report.covers(a.rep_bootstrap(table), planted["pilot"] - planted["comparison"])
    for fmt in ("small", "large"):
        part = table[table.format == fmt]
        key = part.groupby("group_now")["planted_gain"].mean()
        assert report.covers(a.rep_bootstrap(part), key["pilot"] - key["comparison"]), fmt
    assert a.rep_bootstrap(table[table.format == "large"]).low < 0 < a.rep_bootstrap(table[table.format == "small"]).low


def test_results_md_is_exactly_what_the_data_give():
    assert (ROOT / "test_vs_control" / "RESULTS.md").read_text(encoding="utf-8") == report.render()
