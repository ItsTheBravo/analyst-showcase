"""Synthetic pilot data: invented reps, stores and products, seeded so every run gives the same numbers.

The design copies a real field pilot's, not its data. Pilot reps and a comparison group of the other reps in the same
channel. Every store is expected to stock the same core range. A baseline audit is frozen, then each store is audited
again some weeks later. A store can change hands mid-pilot when one rep covers another's route.

Effects are planted so the analysis can be checked against a known answer:
- every store closes some gaps and loses some lines anyway (a common trend);
- pilot reps close more gaps, but only in small stores;
- two pilot reps engage strongly, and one not at all;
- some stores change hands mid-pilot, so they had half the pilot's exposure.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CORE_RANGE = 14                 # products every store is expected to stock
PILOT_REPS = 10
COMPARISON_REPS = 24
BASE_FIX_RATE = 0.25            # chance a missing product is back in stock by the second audit
DROP_RATE = 0.06                # chance a stocked product is missing by the second audit
PILOT_FIX_BOOST = {"small": 0.15, "large": 0.0}
ENGAGEMENT = [1.0] * 7 + [2.2, 2.0, 0.0]     # pilot reps P01-P10: seven typical, two strong, one not engaged
COVER = [("C05", "P03", 12), ("P08", "C11", 6)]  # (from rep, covering rep, stores moved) half-way through


def generate(seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (stores, lines): one row per store, and one row per store and product with both audits."""
    rng = np.random.default_rng(seed)
    reps = [(f"P{i:02d}", "pilot") for i in range(1, PILOT_REPS + 1)]
    reps += [(f"C{i:02d}", "comparison") for i in range(1, COMPARISON_REPS + 1)]
    group_of = dict(reps)
    level = {rep: rng.normal(0, 0.06) for rep, _ in reps}
    trend = {rep: rng.normal(0, 0.07) for rep, _ in reps}      # reps differ in how many gaps they close anyway
    engagement = {f"P{i:02d}": e for i, e in enumerate(ENGAGEMENT, start=1)}

    stores, lines = [], []
    for rep, _ in reps:
        for _ in range(int(rng.integers(28, 45))):
            store_id = f"S{len(stores) + 1:04d}"
            fmt = "small" if rng.random() < 0.6 else "large"
            stores.append({"store_id": store_id, "format": fmt, "rep_at_baseline": rep, "rep_now": rep})

    store_frame = pd.DataFrame(stores)
    for from_rep, to_rep, count in COVER:
        moved = store_frame[store_frame.rep_at_baseline == from_rep].head(count).index
        store_frame.loc[moved, "rep_now"] = to_rep

    planted = {}
    for row in store_frame.itertuples():
        fmt = row.format
        p_stocked = float(np.clip(0.70 + (0.08 if fmt == "large" else 0) + level[row.rep_at_baseline]
                                  + rng.normal(0, 0.10), 0.2, 0.98))
        # Pilot exposure: the whole period with a pilot rep, or half of it when the store changed hands.
        exposure = 0.0
        for rep, share in ((row.rep_at_baseline, 0.5), (row.rep_now, 0.5)):
            if group_of[rep] == "pilot":
                exposure += share * engagement[rep]
        fix_rate = float(np.clip(BASE_FIX_RATE + trend[row.rep_now] + PILOT_FIX_BOOST[fmt] * exposure, 0.0, 0.95))
        gaps = 0
        for product in range(1, CORE_RANGE + 1):
            before = rng.random() < p_stocked
            after = (rng.random() >= DROP_RATE) if before else (rng.random() < fix_rate)
            gaps += not before
            lines.append({"store_id": row.store_id, "product": f"PR{product:02d}",
                          "stocked_baseline": int(before), "stocked_now": int(after)})
        # The answer key: the points this store was expected to gain from the pilot alone.
        planted[row.store_id] = 100 * PILOT_FIX_BOOST[fmt] * exposure * gaps / CORE_RANGE

    store_frame["group_at_baseline"] = store_frame.rep_at_baseline.map(group_of)
    store_frame["group_now"] = store_frame.rep_now.map(group_of)
    store_frame["planted_gain"] = store_frame.store_id.map(planted)
    return store_frame, pd.DataFrame(lines)
