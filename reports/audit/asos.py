"""ASOS time series: z at every reporting point, naive 1.96 versus O'Brien-Fleming bounds."""

from __future__ import annotations

import numpy as np
import pandas as pd
from common import ROOT, save
from scipy import stats
from sequential import spent_obf, walk

RAW = ROOT / "data" / "raw" / "asos" / "asos_digital_experiments_dataset.csv"
KEYS = ["metric_id", "experiment_id", "variant_id"]
Z = 1.96


def usable_mask(g: pd.DataFrame) -> np.ndarray:
    return ((g.variance_c > 0) & (g.variance_t > 0)).to_numpy()


def looks_of(fraction: np.ndarray) -> np.ndarray:
    """The looks as `docs/METHODS.md`, section 9, words them: the information fraction has
    grown by at least 1e-4 and is not above 0.9999; the last usable point is always one."""
    keep, last = np.zeros(len(fraction), bool), 0.0
    for i, value in enumerate(fraction[:-1]):
        if value - last >= 1e-4 - 1e-10 and value <= 0.9999 + 1e-10:
            keep[i], last = True, value
    keep[-1] = True
    return keep


def one_comparison(g: pd.DataFrame) -> dict:
    g = g.sort_values("time_since_start")
    ok = usable_mask(g)
    rows = g[ok]
    out = {"rows": len(g), "bad_rows": int((~ok).sum()), "valid_rows": int(ok.sum())}
    out["last_row_left_out"] = bool(len(rows) and not ok[-1])
    out["schedule_looks"] = 0
    if not len(rows):
        return out
    se = np.sqrt(rows.variance_c / rows.count_c + rows.variance_t / rows.count_t).to_numpy()
    z = (rows.mean_t - rows.mean_c).to_numpy() / se
    people = (rows.count_c + rows.count_t).to_numpy()
    fraction = people / people[-1]
    fresh = looks_of(fraction)
    times = np.minimum(fraction[fresh], 1.0)
    bounds = walk(times, spending=spent_obf)[2]
    crossed = np.abs(z[fresh]) >= bounds
    significant = np.abs(z) > Z
    out.update(
        final_z=float(z[-1]),
        looks=int(len(rows)),
        schedule_looks=int(len(times)),
        naive_ever=bool(significant.any()),
        naive_final=bool(significant[-1]),
        naive_lost=bool(significant.any() and not significant[-1]),
        first_fraction=float(fraction[significant.argmax()]) if significant.any() else None,
        new_ever=bool(significant[fresh].any()),
        new_lost=bool(significant[fresh].any() and not significant[-1]),
        obf_ever=bool(crossed.any()),
        obf_final=bool(len(crossed) and crossed[-1]),
        both_directions=bool((z > Z).any() and (z < -Z).any()),
        monotone=bool(np.all(np.diff(people) > 0)),
        final_people=float(people[-1]),
        control_share=float(rows.count_c.iloc[-1] / people[-1]),
        srm_p_50_50=float(stats.chisquare([rows.count_c.iloc[-1], rows.count_t.iloc[-1]]).pvalue),
    )
    return out


def summarise(frame: pd.DataFrame) -> dict:
    f = frame[frame.valid_rows > 0]
    flag = lambda name: f[name].astype(bool)  # noqa: E731
    return {
        "comparisons": int(len(frame)),
        "usable": int(len(f)),
        "naive_ever": int(flag("naive_ever").sum()),
        "naive_final": int(flag("naive_final").sum()),
        "naive_lost": int(flag("naive_lost").sum()),
        "obf_ever": int(flag("obf_ever").sum()),
        "new_ever": int(flag("new_ever").sum()),
        "new_lost": int(flag("new_lost").sum()),
        "lost_first_before_half": int((flag("naive_lost") & (f.first_fraction < 0.5)).sum()),
        "obf_but_final_not": int((flag("obf_ever") & ~flag("naive_final")).sum()),
        "final_but_obf_never": int((flag("naive_final") & ~flag("obf_ever")).sum()),
    }


def main() -> None:
    data = pd.read_csv(RAW, dtype={"experiment_id": str})
    bad = ~((data.variance_c > 0) & (data.variance_t > 0))
    records = []
    for key, group in data.groupby(KEYS, sort=True):
        records.append(dict(zip(KEYS, key, strict=False)) | one_comparison(group))
    table = pd.DataFrame(records)
    binary = table[table.metric_id == 1]
    usable = table[table.valid_rows > 0]
    pairs_one = binary[binary.valid_rows > 0]
    far = pairs_one[(pairs_one.control_share - 0.5).abs() > 0.02]
    near = pairs_one.drop(far.index)
    lost_162 = binary[(binary.experiment_id == "162a38") & binary.naive_lost.astype(bool)]
    out = {
        "rows": int(len(data)),
        "experiments": int(data.experiment_id.nunique()),
        "pairs": int(data[["experiment_id", "variant_id"]].drop_duplicates().shape[0]),
        "metrics": int(data.metric_id.nunique()),
        "bad_rows": int(bad.sum()),
        "bad_rows_metric1": int((bad & (data.metric_id == 1)).sum()),
        "metric": {
            str(m): summarise(table[table.metric_id == m]) for m in sorted(table.metric_id.unique())
        },
        "fewer_than_5": int((binary.looks < 5).sum()),
        "at_least_14": summarise(binary[binary.looks >= 14]),
        "under_5": summarise(binary[binary.looks < 5]),
        "lost_162a38": lost_162[["variant_id", "new_ever", "new_lost"]].to_dict("records"),
        "monotone_information_share_all": float(usable.monotone.astype(bool).mean()),
        "monotone_information_share_metric1": float(pairs_one.monotone.astype(bool).mean()),
        "far_from_half": int(len(far)),
        "far_shares": [round(float(v), 4) for v in far.control_share],
        "near_half": int(len(near)),
        "near_half_srm_p_below_0_001": int((near.srm_p_50_50 < 0.001).sum()),
        "pairs_table": table.to_dict("records"),
    }
    save("asos", out)
    for name, value in out.items():
        if name != "pairs_table":
            print(name, value)


if __name__ == "__main__":
    main()
