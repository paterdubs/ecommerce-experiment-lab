"""C2: would stopping early have changed the reading of the ASOS experiments?

Data
----
One row per comparison (experiment, treatment variant), metric and time point. `count`,
`mean` and `variance` are cumulative from the start of the experiment to that time point.
Rows with an empty or zero variance in either group are left out (the same rule as the
control number of `explab check`).

Statistic at a time point
-------------------------
    z = (mean_t - mean_c) / sqrt(variance_c / n_c + variance_t / n_t)

A metric is treated as binary when its variance equals mean * (1 - mean) on every usable
row; only then are the increments close to those of independent people entering once. The
other metrics add up per person over time, so their sequential results are a rough
approximation. Metrics are never pooled.

Schedule of looks
-----------------
    n_k = n_c + n_t at time point k,     t_k = n_k / n_last

n_last is the count at the last usable row, which plays the part of the planned maximum
sample size. IN REALITY IT IS ONLY KNOWN AFTER THE EXPERIMENT HAS ENDED, so this is a
reconstruction of what a plan could have done, not something available at the time. A time
point enters the boundary calculation only if t_k grew by at least MIN_INFORMATION_STEP
since the previous one that did (counts can repeat or even fall), and the last one is t = 1.

Counts per comparison
---------------------
    ever   some time point has |z| >= boundary
    final  the last time point does
    lost   ever and not final

The 1.96 rule uses every usable row (what somebody refreshing a dashboard would see); the
O'Brien-Fleming boundary uses the scheduled looks. As a check, the 1.96 rule is also applied
to the scheduled looks only (`new_data_*`): a time point whose counts did not grow can still
have a different z. The true effect is unknown, so "lost"
does NOT mean "false alarm". Several variants of one experiment share a control group, so
the comparisons are not independent of each other.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm

from explab.stats.sequential import MIN_INFORMATION_STEP, sequential_boundaries

ALPHA = 0.05
Z_SINGLE_LOOK = float(norm.isf(ALPHA / 2))
PAIR = ["experiment_id", "variant_id"]
# Subsets by the number of scheduled looks; comparisons with very few looks cannot show
# much of a difference between the rules.
FEW_LOOKS = 5
MANY_LOOKS = 14


def bad_variance(frame: pd.DataFrame) -> pd.Series:
    variances = frame[["variance_c", "variance_t"]]
    return variances.isna().any(axis=1) | (variances == 0).any(axis=1)


def binary_metrics(frame: pd.DataFrame) -> list[int]:
    """Metric ids whose variance is that of a proportion on every usable row."""
    usable = frame[~bad_variance(frame)]
    found = []
    for metric, rows in usable.groupby("metric_id"):
        if all(
            np.allclose(rows[f"variance_{g}"], rows[f"mean_{g}"] * (1 - rows[f"mean_{g}"]))
            for g in ("c", "t")
        ):
            found.append(int(metric))
    return found


def mean_difference_z(mean_c, mean_t, variance_c, variance_t, n_c, n_t):
    """Difference of means over its unpooled standard error (variances must not be 0)."""
    return (mean_t - mean_c) / np.sqrt(variance_c / n_c + variance_t / n_t)


def schedule(totals: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Positions of the time points used as looks and their information fractions."""
    fractions = np.round(np.asarray(totals, dtype=float) / totals[-1], 10)
    indices, previous = [], 0.0
    for index, fraction in enumerate(fractions[:-1]):
        if previous + MIN_INFORMATION_STEP <= fraction <= 1.0 - MIN_INFORMATION_STEP:
            indices.append(index)
            previous = fraction
    indices.append(len(fractions) - 1)
    return np.array(indices), fractions[indices]


def peek_summary(z: np.ndarray, bounds: np.ndarray) -> dict:
    """How often and when |z| reaches the boundary; `first_index` counts from 0."""
    crossed = np.abs(z) >= bounds
    ever, final = bool(crossed.any()), bool(crossed[-1])
    return {
        "ever": ever,
        "significant_looks": int(crossed.sum()),
        "final": final,
        "lost": ever and not final,
        "first_index": int(np.argmax(crossed)) if ever else None,
    }


def analyse_pair(rows: pd.DataFrame) -> tuple[dict, list[dict]]:
    """(one summary row, one row per scheduled look) for one comparison and metric."""
    rows = rows.sort_values("time_since_start")
    usable = rows[~bad_variance(rows)]
    summary = {
        "rows": len(rows),
        "bad_rows": len(rows) - len(usable),
        "valid_rows": len(usable),
        "last_row_left_out": bool(bad_variance(rows).iloc[-1]),
        "schedule_looks": 0,
    }
    if usable.empty:
        return summary, []

    z = mean_difference_z(
        *(
            usable[name].to_numpy(dtype=float)
            for name in ("mean_c", "mean_t", "variance_c", "variance_t", "count_c", "count_t")
        )
    )
    totals = (usable["count_c"] + usable["count_t"]).to_numpy(dtype=float)
    indices, fractions = schedule(totals)
    bounds = np.array(sequential_boundaries(fractions, ALPHA, "obrien-fleming").z_bounds)

    naive = peek_summary(z, np.full(z.size, Z_SINGLE_LOOK))
    sequential = peek_summary(z[indices], bounds)
    new_data = peek_summary(z[indices], np.full(indices.size, Z_SINGLE_LOOK))
    days = usable["time_since_start"].to_numpy(dtype=float)
    first_naive, first_sequential = naive.pop("first_index"), sequential.pop("first_index")
    summary |= {
        "schedule_looks": len(indices),
        "last_time": days[-1],
        "final_people": int(totals[-1]),
        "final_z": float(z[-1]),
        "max_abs_z": float(np.abs(z).max()),
        "both_directions": bool((z >= Z_SINGLE_LOOK).any() and (z <= -Z_SINGLE_LOOK).any()),
        **{f"naive_{key}": value for key, value in naive.items()},
        "naive_first_fraction": (
            "" if first_naive is None else float(totals[first_naive] / totals[-1])
        ),
        "new_data_ever": new_data["ever"],
        "new_data_lost": new_data["lost"],
        **{f"obf_{key}": value for key, value in sequential.items()},
        "obf_first_fraction": (
            "" if first_sequential is None else float(fractions[first_sequential])
        ),
    }
    looks = [
        {
            "look": number + 1,
            "time_since_start": days[index],
            "information_fraction": float(fraction),
            "z": float(z[index]),
            "obf_bound": float(bound),
        }
        for number, (index, fraction, bound) in enumerate(
            zip(indices, fractions, bounds, strict=True)
        )
    ]
    return summary, looks


def analyse(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Summaries per comparison and metric, and the looks of all of them."""
    binary = binary_metrics(frame)
    summaries, looks = [], []
    for (metric, experiment, variant), rows in frame.groupby(["metric_id", *PAIR], sort=True):
        key = {
            "metric_id": int(metric),
            "binary": int(metric) in binary,
            "experiment_id": experiment,
            "variant_id": int(variant),
        }
        summary, pair_looks = analyse_pair(rows)
        summaries.append(key | summary)
        looks += [key | row for row in pair_looks]
    return pd.DataFrame(summaries), pd.DataFrame(looks)


def summarise(pairs: pd.DataFrame) -> list[dict]:
    """One row per metric and subset of comparisons; metrics are kept apart.

    A comparison without any usable row has no look, so it belongs to "all" and to the
    subset with few looks. It counts in the data quality columns (`rows`, `bad_rows`,
    `comparisons_without_usable_rows`) and nowhere else.
    """
    result = []
    for (metric, binary), group in pairs.groupby(["metric_id", "binary"], sort=True):
        looks = group["schedule_looks"]
        subsets = {
            "all": looks >= 0,
            f"fewer_than_{FEW_LOOKS}_looks": looks < FEW_LOOKS,
            f"at_least_{MANY_LOOKS}_looks": looks >= MANY_LOOKS,
        }
        for name, mask in subsets.items():
            population = group[mask]
            part = population[population["schedule_looks"] >= 1]
            flag = {
                column: part[column].astype(bool)
                for column in (
                    "naive_ever",
                    "naive_final",
                    "naive_lost",
                    "obf_ever",
                    "obf_final",
                    "obf_lost",
                    "new_data_ever",
                    "new_data_lost",
                    "both_directions",
                )
            }
            result.append(
                {
                    "metric_id": metric,
                    "binary": binary,
                    "subset": name,
                    "comparisons": len(part),
                    "comparisons_without_usable_rows": len(population) - len(part),
                    "rows": int(population["rows"].sum()),
                    "bad_rows": int(population["bad_rows"].sum()),
                    "comparisons_last_row_left_out": int(part["last_row_left_out"].sum()),
                    "looks_min": int(part["schedule_looks"].min()),
                    "looks_median": float(part["schedule_looks"].median()),
                    "looks_max": int(part["schedule_looks"].max()),
                    **{column: int(values.sum()) for column, values in flag.items()},
                    "naive_lost_first_before_half": int(
                        (
                            pd.to_numeric(part.loc[flag["naive_lost"], "naive_first_fraction"])
                            < 0.5
                        ).sum()
                    ),
                    "obf_ever_but_final_not_1_96": int(
                        (flag["obf_ever"] & ~flag["naive_final"]).sum()
                    ),
                    "final_1_96_but_obf_never": int(
                        (flag["naive_final"] & ~flag["obf_ever"]).sum()
                    ),
                }
            )
    return result
