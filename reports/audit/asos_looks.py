"""Cell by cell check of the published per-look ASOS table, bounds included.

The published path keeps a point only when the information fraction has grown by at least
1e-4 since the last kept point (`docs/METHODS.md`, section 9).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from asos import KEYS, RAW, usable_mask
from common import ROOT, save
from sequential import spent_obf, walk

PUBLISHED = ROOT / "reports" / "results" / "c_asos_looks.csv"
MIN_STEP = 1e-4


def schedule(fraction: np.ndarray) -> np.ndarray:
    keep, last = np.zeros(len(fraction), bool), 0.0
    for i, value in enumerate(fraction):
        if value - last >= MIN_STEP - 1e-10:
            keep[i], last = True, value
    if not keep[-1]:
        # the final data must be a look: it replaces the kept point it is too close to
        keep[np.flatnonzero(keep)[-1]], keep[-1] = False, True
    return keep


def main() -> None:
    raw = pd.read_csv(RAW, dtype={"experiment_id": str})
    table = pd.read_csv(PUBLISHED, dtype={"experiment_id": str})
    worst = {"time_since_start": 0.0, "information_fraction": 0.0, "z": 0.0, "obf_bound": 0.0}
    rows_wrong = at_least_14 = fewer_than_5 = dropped = 0
    for key, mine in table.groupby(KEYS, sort=False):
        source = raw[
            (raw.metric_id == key[0]) & (raw.experiment_id == key[1]) & (raw.variant_id == key[2])
        ].sort_values("time_since_start")
        source = source[usable_mask(source)]
        mine = mine.sort_values("look")
        count = (source.count_c + source.count_t).to_numpy()
        fraction = count / count[-1]
        keep = schedule(fraction)
        dropped += int((~keep).sum())
        at_least_14 += int(keep.sum() >= 14)
        fewer_than_5 += int(keep.sum() < 5)
        source, fraction = source[keep], fraction[keep]
        if len(source) != len(mine):
            rows_wrong += 1
            continue
        se = np.sqrt(source.variance_c / source.count_c + source.variance_t / source.count_t)
        z = ((source.mean_t - source.mean_c) / se).to_numpy()
        bounds = walk(np.minimum(fraction, 1.0), spending=spent_obf)[2]
        gaps = {
            "time_since_start": np.abs(
                source.time_since_start.to_numpy() - mine.time_since_start.to_numpy()
            ).max(),
            "information_fraction": np.abs(fraction - mine.information_fraction.to_numpy()).max(),
            "z": np.abs(z - mine.z.to_numpy()).max(),
            # above the cap of 10 a bound only means "cannot stop here"
            "obf_bound": np.abs(
                np.minimum(mine.obf_bound.to_numpy(), 10) - np.minimum(bounds, 10)
            ).max(),
        }
        worst = {k: max(worst[k], float(v)) for k, v in gaps.items()}
    out = {
        "rows": int(len(table)),
        "comparisons": int(table.groupby(KEYS).ngroups),
        "points_dropped_by_min_step": dropped,
        "comparisons_with_other_row_count": rows_wrong,
        "at_least_14_looks": at_least_14,
        "fewer_than_5_looks": fewer_than_5,
        "largest_gap": worst,
    }
    save("asos_looks", out)
    print(out)


if __name__ == "__main__":
    main()
