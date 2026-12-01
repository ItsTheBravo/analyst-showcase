"""Test versus control for a field pilot: the pilot's change minus the comparison group's ("pilot lead"), in points of
core-range distribution, with intervals that respect how the data were collected.

Stores sit on reps' routes, and a rep's stores move together (same rep, same habits, same weeks), so the unit that was
assigned to the pilot is the rep, not the store. Intervals therefore resample whole reps. A store-level interval is
shown too, for contrast: it treats every store as an independent trial, so it comes out too narrow when reps differ.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

OWNERSHIP = {"now": ("rep_now", "group_now"), "baseline": ("rep_at_baseline", "group_at_baseline")}


@dataclass
class Estimate:
    lead: float
    low: float
    high: float
    pilot_stores: int
    comparison_stores: int

    def row(self, label: str) -> dict:
        return {"": label, "pilot lead (points)": round(self.lead, 1),
                "95% interval": f"{self.low:+.1f} to {self.high:+.1f}",
                "stores (pilot / comparison)": f"{self.pilot_stores} / {self.comparison_stores}"}


def store_table(stores: pd.DataFrame, lines: pd.DataFrame) -> pd.DataFrame:
    """One row per store: distribution at the frozen baseline and now (per cent of the core range stocked)."""
    per_store = lines.groupby("store_id")[["stocked_baseline", "stocked_now"]].mean() * 100
    per_store.columns = ["baseline", "now"]
    table = stores.set_index("store_id").join(per_store).reset_index()
    table["change"] = table["now"] - table["baseline"]
    return table


def lead(table: pd.DataFrame, by: str = "now") -> float:
    """Pooled over stores: every store has the same core range, so this equals the change over all store-product lines."""
    group = OWNERSHIP[by][1]
    means = table.groupby(group)["change"].mean()
    return float(means["pilot"] - means["comparison"])


def _rep_sums(table: pd.DataFrame, by: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rep, group = OWNERSHIP[by]
    sums = table.groupby([rep, group])["change"].agg(["sum", "count"]).reset_index()
    pilot, comparison = sums[sums[group] == "pilot"], sums[sums[group] == "comparison"]
    return (pilot["sum"].to_numpy(), pilot["count"].to_numpy(),
            comparison["sum"].to_numpy(), comparison["count"].to_numpy())


def rep_bootstrap(table: pd.DataFrame, by: str = "now", draws: int = 4000, seed: int = 1) -> Estimate:
    """Resample reps with replacement within each group; each rep brings all of its stores."""
    rng = np.random.default_rng(seed)
    p_sum, p_n, c_sum, c_n = _rep_sums(table, by)
    pi = rng.integers(0, len(p_sum), size=(draws, len(p_sum)))
    ci = rng.integers(0, len(c_sum), size=(draws, len(c_sum)))
    leads = p_sum[pi].sum(1) / p_n[pi].sum(1) - c_sum[ci].sum(1) / c_n[ci].sum(1)
    low, high = np.percentile(leads, [2.5, 97.5])
    return Estimate(lead(table, by), float(low), float(high), int(p_n.sum()), int(c_n.sum()))


def naive_interval(table: pd.DataFrame, by: str = "now") -> Estimate:
    """Treats every store as independent (it isn't): normal approximation to the difference in means."""
    group = OWNERSHIP[by][1]
    pilot = table.loc[table[group] == "pilot", "change"]
    comparison = table.loc[table[group] == "comparison", "change"]
    se = float(np.sqrt(pilot.var() / len(pilot) + comparison.var() / len(comparison)))
    estimate = lead(table, by)
    return Estimate(estimate, estimate - 1.96 * se, estimate + 1.96 * se, len(pilot), len(comparison))


def permutation_p(table: pd.DataFrame, by: str = "now", draws: int = 4000, seed: int = 2) -> float:
    """Shuffle which reps are 'pilot' (keeping the group sizes): how often is a lead this large just luck?"""
    rng = np.random.default_rng(seed)
    p_sum, p_n, c_sum, c_n = _rep_sums(table, by)
    sums, counts = np.concatenate([p_sum, c_sum]), np.concatenate([p_n, c_n])
    k, observed, extreme = len(p_sum), lead(table, by), 0
    for _ in range(draws):
        order = rng.permutation(len(sums))
        a, b = order[:k], order[k:]
        shuffled = sums[a].sum() / counts[a].sum() - sums[b].sum() / counts[b].sum()
        extreme += abs(shuffled) >= abs(observed)
    return (extreme + 1) / (draws + 1)


def by_segment(table: pd.DataFrame, column: str = "format", by: str = "now") -> pd.DataFrame:
    return pd.DataFrame([rep_bootstrap(table[table[column] == value], by).row(f"{column}: {value}")
                         for value in sorted(table[column].unique())])


def leave_one_rep_out(table: pd.DataFrame, by: str = "now") -> pd.DataFrame:
    """The lead with each pilot rep's stores removed in turn: does the result rest on one or two people?"""
    rep, group = OWNERSHIP[by]
    pilots = sorted(table.loc[table[group] == "pilot", rep].unique())
    rows = [{"pilot rep left out": r, "pilot lead (points)": round(lead(table[table[rep] != r], by), 1)} for r in pilots]
    return pd.DataFrame(rows).sort_values("pilot lead (points)").reset_index(drop=True)


def rep_changes(table: pd.DataFrame, by: str = "now") -> pd.DataFrame:
    rep, group = OWNERSHIP[by]
    out = table.groupby([group, rep])["change"].agg(["mean", "count"]).reset_index()
    out.columns = ["group", "rep", "mean change (points)", "stores"]
    return out.sort_values(["group", "mean change (points)"], ascending=[False, False]).reset_index(drop=True)


def baseline_adjusted_lead(table: pd.DataFrame, by: str = "now") -> float:
    """Stores with more gaps have more to close, whichever group they're in (regression towards the mean). Fit
    change = a + lead * pilot + b * (baseline - mean baseline) and report the lead with the baseline held level."""
    group = OWNERSHIP[by][1]
    x = np.column_stack([np.ones(len(table)), (table[group] == "pilot").astype(float),
                         table["baseline"] - table["baseline"].mean()])
    coefficients, *_ = np.linalg.lstsq(x, table["change"].to_numpy(), rcond=None)
    return float(coefficients[1])


def baseline_adjusted_bootstrap(table: pd.DataFrame, by: str = "now", draws: int = 2000, seed: int = 3) -> Estimate:
    """The baseline-adjusted lead, with reps resampled exactly as in rep_bootstrap. A rep drawn twice counts twice,
    so each draw is a weighted fit with every store weighted by how often its rep was drawn."""
    rng = np.random.default_rng(seed)
    rep, group = OWNERSHIP[by]
    pilot = sorted(table.loc[table[group] == "pilot", rep].unique())
    comparison = sorted(table.loc[table[group] == "comparison", rep].unique())
    position = {name: i for i, name in enumerate(pilot + comparison)}
    store_rep = table[rep].map(position).to_numpy()
    is_pilot = (table[group] == "pilot").to_numpy(float)
    baseline, change = table["baseline"].to_numpy(), table["change"].to_numpy()
    leads = np.empty(draws)
    for draw in range(draws):
        rep_weight = np.zeros(len(position))
        np.add.at(rep_weight, rng.integers(0, len(pilot), len(pilot)), 1)
        np.add.at(rep_weight, len(pilot) + rng.integers(0, len(comparison), len(comparison)), 1)
        weight = rep_weight[store_rep]
        x = np.column_stack([np.ones(len(table)), is_pilot, baseline - np.average(baseline, weights=weight)])
        xtw = x.T * weight
        leads[draw] = np.linalg.solve(xtw @ x, xtw @ change)[1]
    low, high = np.percentile(leads, [2.5, 97.5])
    counts = table[group].value_counts()
    return Estimate(baseline_adjusted_lead(table, by), float(low), float(high),
                    int(counts.get("pilot", 0)), int(counts.get("comparison", 0)))


def balance(table: pd.DataFrame, by: str = "now") -> pd.DataFrame:
    group = OWNERSHIP[by][1]
    out = table.groupby(group).agg(stores=("store_id", "count"), baseline=("baseline", "mean"),
                                   small_share=("format", lambda f: (f == "small").mean() * 100))
    return out.round(1).rename(columns={"baseline": "baseline distribution (%)", "small_share": "small stores (%)"})
