"""Writes RESULTS.md from the data, so every sentence and number in it is computed, never typed.

    python test_vs_control/report.py            # rewrite RESULTS.md
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analysis as a  # noqa: E402
import synthetic  # noqa: E402


def covers(estimate: a.Estimate, value: float) -> bool:
    return estimate.low <= value <= estimate.high


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def markdown_table(frame: pd.DataFrame) -> str:
    rows = [list(frame.columns), ["---"] * len(frame.columns)] + frame.astype(str).values.tolist()
    return "\n".join("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)


def findings(table: pd.DataFrame) -> tuple[list[str], list[str], list[str]]:
    """(headline, what went mixed, answer key): each a list of sentences built from the numbers."""
    main, naive = a.rep_bootstrap(table), a.naive_interval(table)
    p = a.permutation_p(table)
    headline = [
        f"Pilot lead: **{main.lead:.1f} points** of core-range distribution (95% interval {main.low:+.1f} to "
        f"{main.high:+.1f}, reps resampled), from {main.pilot_stores} pilot and {main.comparison_stores} comparison stores.",
        f"Shuffling which reps were in the pilot gave a lead at least this large {p:.1%} of the time.",
    ]

    mixed = []
    width, naive_width = main.high - main.low, naive.high - naive.low
    if naive_width < width:
        mixed.append(f"**The interval is wider than it looks.** Treating stores as independent gives {naive.low:+.1f} to "
                     f"{naive.high:+.1f}, {1 - naive_width / width:.0%} narrower than resampling reps. Reps differ, so "
                     f"the store-level interval overstates the certainty; the low end is {main.low:.1f} points.")

    segments = {value: a.rep_bootstrap(table[table.format == value]) for value in sorted(table.format.unique())}
    moved = [v for v, e in segments.items() if e.low > 0]
    flat = [v for v, e in segments.items() if covers(e, 0.0)]
    if moved and flat:
        m, f = segments[moved[0]], segments[flat[0]]
        mixed.append(f"**Only {moved[0]} stores moved:** {m.lead:+.1f} points ({m.low:+.1f} to {m.high:+.1f}). "
                     f"{flat[0].capitalize()} stores: {f.lead:+.1f} ({f.low:+.1f} to {f.high:+.1f}), an interval that "
                     f"includes zero. The headline average describes neither.")

    reps = a.rep_changes(table)
    pilot_mean = table.loc[table.group_now == "pilot", "change"].mean()
    comparison_mean = table.loc[table.group_now == "comparison", "change"].mean()
    behind = reps[(reps.group == "pilot") & (reps["mean change (points)"] < comparison_mean)].rep.tolist()
    ahead = int(((reps.group == "comparison") & (reps["mean change (points)"] > pilot_mean)).sum())
    out = a.leave_one_rep_out(table)["pilot lead (points)"]
    mixed.append(f"**Not every rep:** {len(behind)} pilot rep{'s' if len(behind) != 1 else ''} "
                 f"({', '.join(behind) or 'none'}) did worse than the comparison average ({comparison_mean:+.1f}), and "
                 f"{ahead} of {int((reps.group == 'comparison').sum())} comparison reps beat the pilot average "
                 f"({pilot_mean:+.1f}). Leaving out any one pilot rep keeps the lead between {out.min():.1f} and "
                 f"{out.max():.1f}, so it doesn't rest on one person.")

    balance = a.balance(table)["baseline distribution (%)"]
    gap = balance["pilot"] - balance["comparison"]
    adjusted = a.baseline_adjusted_bootstrap(table)
    mixed.append(f"**Starting points differed:** pilot stores started {abs(gap):.1f} points "
                 f"{'higher' if gap > 0 else 'lower'} ({balance['pilot']:.1f}% against {balance['comparison']:.1f}%). "
                 f"Stores with more gaps close more of them in either group, so holding the starting level the lead is "
                 f"{adjusted.lead:.1f} ({adjusted.low:+.1f} to {adjusted.high:+.1f}).")

    changed = int((table.rep_now != table.rep_at_baseline).sum())
    mixed.append(f"**Stores changed hands:** {changed} stores moved between reps mid-pilot (route cover). Counting them "
                 f"by their owner at the baseline instead of now gives {a.lead(table, 'baseline'):.1f} points instead "
                 f"of {main.lead:.1f}.")

    planted = table.groupby("group_now")["planted_gain"].mean()
    key = planted["pilot"] - planted["comparison"]
    per_format = {v: (lambda s: s["pilot"] - s["comparison"])(table[table.format == v].groupby("group_now")["planted_gain"].mean())
                  for v in segments}
    ranked = reps[reps.group == "pilot"].reset_index(drop=True)
    rank = {r: i + 1 for i, r in enumerate(ranked.rep)}
    strong = [f"P{i:02d}" for i, e in enumerate(synthetic.ENGAGEMENT, start=1) if e > 1.5]
    idle = [f"P{i:02d}" for i, e in enumerate(synthetic.ENGAGEMENT, start=1) if e == 0]
    answer = [
        f"The data were built with a pilot lead of {key:.1f} points; the headline interval "
        f"{'covers' if covers(main, key) else 'misses'} it. By format: "
        + "; ".join(f"{v} stores built with {per_format[v]:.1f}, and their interval "
                    f"{'covers' if covers(segments[v], per_format[v]) else 'misses'} it" for v in segments) + ".",
        f"The reps built to engage most ({' and '.join(strong)}) came "
        f"{' and '.join(ordinal(rank[r]) for r in strong)} of {len(ranked)} in the rep ranking, and the one built not to "
        f"engage ({', '.join(idle)}) came {', '.join(ordinal(rank[r]) for r in idle)}. A few dozen stores per rep are "
        f"too few to rank reps on one pilot.",
    ]
    return headline, mixed, answer


def render() -> str:
    stores, lines = synthetic.generate()
    table = a.store_table(stores, lines)
    headline, mixed, answer = findings(table)
    estimates = pd.DataFrame([
        a.rep_bootstrap(table).row("Reps resampled, store counted for its owner now"),
        a.naive_interval(table).row("Stores treated as independent (too narrow)"),
        a.rep_bootstrap(table, "baseline").row("Reps resampled, store counted for its owner at baseline"),
        a.baseline_adjusted_bootstrap(table).row("Baseline held level, reps resampled"),
    ])
    parts = ["# Results (synthetic data)", "",
             "Generated by `python test_vs_control/report.py`. Every figure below is computed from the seeded synthetic "
             "data; none is from a real pilot.", "", "## Headline", ""]
    parts += [f"- {s}" for s in headline]
    parts += ["", markdown_table(estimates), "", "## What went mixed", ""]
    parts += [f"- {s}" for s in mixed]
    parts += ["", "## Answer key (possible only because the data are synthetic)", ""]
    parts += [f"- {s}" for s in answer]
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    (HERE / "RESULTS.md").write_text(render(), encoding="utf-8")
    print("wrote", HERE / "RESULTS.md")
