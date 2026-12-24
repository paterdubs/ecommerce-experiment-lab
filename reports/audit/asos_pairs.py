"""The pair and summary columns of the ASOS tables that the main comparison does not cover."""

from __future__ import annotations

import numpy as np
import pandas as pd
from asos import KEYS, RAW, usable_mask
from asos_looks import schedule
from common import ROOT, save
from sequential import spent_obf, walk

PAIRS = ROOT / "reports" / "results" / "c_asos_pairs.csv"
SUMMARY = ROOT / "reports" / "results" / "c_asos_summary.csv"
Z = 1.96


def pair_columns(rows: pd.DataFrame) -> dict:
    """Every column from one comparison's raw rows, on the points kept by the schedule."""
    rows = rows.sort_values("time_since_start")
    good = np.asarray(usable_mask(rows))
    out = {
        "rows": len(rows),
        "bad_rows": int((~good).sum()),
        "valid_rows": int(good.sum()),
        "last_row_left_out": bool(not good[-1]),
    }
    source = rows[good]
    if source.empty:
        return out
    count = (source.count_c + source.count_t).to_numpy()
    fraction = count / count[-1]
    # the fixed threshold is counted on every usable row, the boundary on the schedule
    every = (
        (source.mean_t - source.mean_c)
        / np.sqrt(source.variance_c / source.count_c + source.variance_t / source.count_t)
    ).to_numpy()
    every_fraction = fraction
    keep = schedule(fraction)
    source, fraction, count = source[keep], fraction[keep], count[keep]
    se = np.sqrt(source.variance_c / source.count_c + source.variance_t / source.count_t)
    z = ((source.mean_t - source.mean_c) / se).to_numpy()
    bounds = np.asarray(walk(np.minimum(fraction, 1.0), spending=spent_obf)[2])
    naive, obf = np.abs(every) >= Z, np.abs(z) >= bounds
    out.update(
        schedule_looks=len(z),
        last_time=float(source.time_since_start.iloc[-1]),
        final_people=float(count[-1]),
        final_z=float(z[-1]),
        max_abs_z=float(np.abs(every).max()),
        both_directions=bool((every >= Z).any() and (every <= -Z).any()),
        naive_ever=bool(naive.any()),
        naive_significant_looks=int(naive.sum()),
        naive_final=bool(naive[-1]),
        naive_lost=bool(naive.any() and not naive[-1]),
        naive_first_fraction=float(every_fraction[naive.argmax()]) if naive.any() else np.nan,
        obf_ever=bool(obf.any()),
        obf_significant_looks=int(obf.sum()),
        obf_final=bool(obf[-1]),
        obf_lost=bool(obf.any() and not obf[-1]),
        obf_first_fraction=float(fraction[obf.argmax()]) if obf.any() else np.nan,
    )
    return out


def same(published, mine) -> bool:
    if pd.isna(published):
        return mine is None or pd.isna(mine)
    if isinstance(published, (bool, np.bool_)):
        return bool(published) == bool(mine)
    return abs(float(published) - float(mine)) <= 1e-6 * max(1.0, abs(float(mine)))


def main() -> None:
    raw = pd.read_csv(RAW, dtype={"experiment_id": str})
    published = pd.read_csv(PAIRS, dtype={"experiment_id": str})
    groups = dict(tuple(raw.groupby(KEYS)))
    mine, wrong, cells = [], {}, 0
    for record in published.to_dict("records"):
        own = pair_columns(groups[tuple(record[k] for k in KEYS)])
        mine.append({**{k: record[k] for k in KEYS}, **own})
        for column in published.columns:
            if column in own:
                cells += 1
                if not same(record[column], own[column]):
                    wrong[column] = wrong.get(column, 0) + 1
    frame = pd.DataFrame(mine)
    # a comparison without a usable row has no look, so it belongs to "fewer than 5"
    frame["schedule_looks"] = frame.schedule_looks.fillna(0)
    summary_cells, summary_wrong = 0, []
    for record in pd.read_csv(SUMMARY).to_dict("records"):
        part = frame[frame.metric_id == record["metric_id"]]
        if record["subset"] == "fewer_than_5_looks":
            part = part[part.schedule_looks < 5]
        elif record["subset"] == "at_least_14_looks":
            part = part[part.schedule_looks >= 14]
        used = part[part.valid_rows > 0]
        own = {
            "comparisons": len(used),
            "comparisons_without_usable_rows": int((part.valid_rows == 0).sum()),
            "rows": int(part.rows.sum()),
            "bad_rows": int(part.bad_rows.sum()),
            "comparisons_last_row_left_out": int(used.last_row_left_out.sum()),
            "looks_min": used.schedule_looks.min(),
            "looks_median": used.schedule_looks.median(),
            "looks_max": used.schedule_looks.max(),
            "obf_final": int(used.obf_final.astype(bool).sum()),
            "obf_lost": int(used.obf_lost.astype(bool).sum()),
            "both_directions": int(used.both_directions.astype(bool).sum()),
        }
        for column, value in own.items():
            summary_cells += 1
            if not same(record[column], value):
                summary_wrong.append(
                    [record["metric_id"], record["subset"], column, record[column], float(value)]
                )
    out = {
        "pair_cells": cells,
        "pair_cells_wrong": wrong,
        "summary_cells": summary_cells,
        "summary_wrong": summary_wrong,
    }
    save("asos_pairs", out)
    print(out)


if __name__ == "__main__":
    main()
