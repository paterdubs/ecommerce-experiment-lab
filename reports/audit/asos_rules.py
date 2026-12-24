"""The two ASOS counting rules as written in `docs/METHODS.md`, section 9, taken literally.

Rule 1: a point is a look only when the information fraction has grown by at least 1e-4
since the previous look and is not above 0.9999; the last usable point is always a look.
Rule 2: 1.96 is counted on every usable point, the O'Brien-Fleming bound on the looks only.
The text also says that the `new_data_*` columns count 1.96 on exactly the looks.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from asos import KEYS, RAW, looks_of, usable_mask
from common import ROOT, save

RESULTS = ROOT / "reports" / "results"
Z = 1.96


def main() -> None:
    raw = pd.read_csv(RAW, dtype={"experiment_id": str})
    published = pd.read_csv(RESULTS / "c_asos_looks.csv", dtype={"experiment_id": str})
    other_rows = dropped = 0
    counts = {
        name: {"ever": 0, "lost": 0, "pairs": []} for name in ("every_point", "looks_only", "adds")
    }
    for key, group in raw[raw.metric_id == 1].groupby(KEYS, sort=True):
        rows = group.sort_values("time_since_start")
        rows = rows[usable_mask(rows)]
        if rows.empty:
            continue
        people = (rows.count_c + rows.count_t).to_numpy(float)
        fraction = people / people[-1]
        keep = looks_of(fraction)
        dropped += int((~keep).sum())
        mine = published[(published.experiment_id == key[1]) & (published.variant_id == key[2])]
        times = np.sort(mine.time_since_start.to_numpy())
        kept_times = rows.time_since_start.to_numpy()[keep]
        other_rows += int(len(times) != len(kept_times) or not np.allclose(times, kept_times))
        se = np.sqrt(rows.variance_c / rows.count_c + rows.variance_t / rows.count_t)
        significant = (np.abs((rows.mean_t - rows.mean_c) / se) > Z).to_numpy()
        # "adds": points that add people over every earlier point, with no minimum step
        adds = fraction > np.maximum.accumulate(np.r_[0.0, fraction[:-1]])
        masks = {"every_point": np.ones_like(keep), "looks_only": keep, "adds": adds}
        for name, mask in masks.items():
            ever = bool(significant[mask].any())
            lost = ever and not significant[-1]
            counts[name]["ever"] += int(ever)
            counts[name]["lost"] += int(lost)
            if ever:
                counts[name]["pairs"].append(f"{key[1]}.{key[2]}")
    summary = pd.read_csv(RESULTS / "c_asos_summary.csv")
    row = summary[(summary.metric_id == 1) & (summary.subset == "all")].iloc[0]
    out = {
        "comparisons_whose_looks_differ_from_published": other_rows,
        "binary_points_outside_the_looks": dropped,
        "published": {k: int(row[k]) for k in ("naive_ever", "naive_lost", "new_data_ever")}
        | {"new_data_lost": int(row["new_data_lost"])},
        **{name: {k: v for k, v in c.items() if k != "pairs"} for name, c in counts.items()},
        "pairs_in_adds_but_not_looks": sorted(
            set(counts["adds"]["pairs"]) - set(counts["looks_only"]["pairs"])
        ),
    }
    save("asos_rules", out)
    print(out)


if __name__ == "__main__":
    main()
