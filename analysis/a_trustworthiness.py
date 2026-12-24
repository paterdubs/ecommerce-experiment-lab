"""Part A: can the experiments in the Criteo table be trusted?

Writes `reports/results/a_*.csv`. Run with

    uv run --no-sync python analysis/a_trustworthiness.py

Segment `ALL` is the plain union of the eight segments.
"""

import os

# Set before NumPy is imported: keeps the matrix products on three threads.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "3")
os.environ.setdefault("OMP_NUM_THREADS", "3")

import csv  # noqa: E402
from functools import reduce  # noqa: E402
from operator import add  # noqa: E402

import numpy as np  # noqa: E402
import pyarrow as pa  # noqa: E402
from a_scan import SEED, SEGMENTS, SMALL_PART_SHARE, SPLITS, Scan, scan  # noqa: E402

from explab import build, config  # noqa: E402
from explab.stats.balance import (  # noqa: E402
    LambdaSet,
    compare_groups,
    estimate_lambda,
    max_smd_reference,
)
from explab.stats.moments import Moments  # noqa: E402
from explab.stats.ratio import ratio_from_table  # noqa: E402
from explab.stats.srm import srm_test  # noqa: E402

ALL = "ALL"
DESIGN_SHARES = (0.85, 0.15)
KEY_FEATURE = "f3"
KEY_INDEX = build.FEATURES.index(KEY_FEATURE)
# Weight of a person with visit = 0 relative to a person with visit = 1.
WEIGHTS = np.logspace(-4, 4, 801)
# The same weight as a fraction, for the few values where lambda is recomputed.
RATIOS = ((1, 1), (5, 4), (4, 3), (3, 2), (7, 4), (2, 1))


def write_csv(name: str, rows: list[dict]) -> None:
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RESULTS_DIR / name, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def total(parts: list[Moments]) -> Moments:
    """Union of disjoint groups; no parts (such as nobody visited) is an empty group."""
    width = len(build.FEATURES)
    empty = Moments(build.FEATURES, 0, np.zeros(width), np.zeros((width, width)))
    return reduce(add, parts, empty)


def group(data: Scan, segment: str, **wanted: int) -> Moments:
    """Sum the cells of one segment (or ALL) that have the wanted flag values."""
    names = ("treatment", "exposure", "visit")
    parts = [
        moments
        for key, moments in data.cells.items()
        if segment in (ALL, key[0])
        and all(key[1 + names.index(name)] == value for name, value in wanted.items())
    ]
    return total(parts)


def check_against_build(data: Scan) -> None:
    """The scan must give the same counts and sums as the table made by `explab build`."""
    stored = build.read_moments(config.INTERIM_DIR / build.MOMENTS_TABLE)
    for (segment, treatment, exposure), expected in stored.items():
        found = group(data, segment, treatment=treatment, exposure=exposure)
        expected = expected.select(build.FEATURES)
        if found.n != expected.n or not np.allclose(found.total, expected.total, rtol=1e-9):
            raise RuntimeError(f"cell {segment}/{treatment}/{exposure} does not match the build")


def balance_row(data: Scan, segment: str, rng: np.random.Generator) -> dict:
    treated = group(data, segment, treatment=1)
    control = group(data, segment, treatment=0)
    unexposed = group(data, segment, treatment=1, exposure=0)
    exposed_n = group(data, segment, treatment=1, exposure=1).n
    srm = srm_test((treated.n, control.n), DESIGN_SHARES)
    main = compare_groups(treated, control)
    against_unexposed = compare_groups(control, unexposed)
    reference = max_smd_reference(treated + control, treated.n, control.n, rng=rng)
    return {
        "segment": segment,
        "n_treatment": treated.n,
        "n_control": control.n,
        "treatment_share": treated.n / (treated.n + control.n),
        "srm_statistic": srm.statistic,
        "srm_p": srm.p_value,
        "srm_mismatch": srm.mismatch,
        "n_exposed": exposed_n,
        "exposed_share_of_treatment": exposed_n / treated.n,
        "max_smd": main.max_abs_smd,
        "max_smd_feature": main.max_feature,
        "balance_statistic": main.statistic,
        "dof": main.dof,
        "balance_p": main.p_value,
        "random_max_smd_median": reference.median,
        "random_max_smd_q99": reference.q99,
        "control_vs_unexposed_max_smd": against_unexposed.max_abs_smd,
        "control_vs_unexposed_feature": against_unexposed.max_feature,
        "control_vs_unexposed_p": against_unexposed.p_value,
    }


def placebo_rows(data: Scan, real: dict[str, dict]) -> list[dict]:
    """Summaries over the random splits; `first_*` is the first split on its own."""
    wholes = {s: group(data, s, treatment=1) for s in SEGMENTS}
    splits = dict(data.placebo)
    wholes[ALL] = total(list(wholes.values()))
    splits[ALL] = [total([data.placebo[s][k] for s in SEGMENTS]) for k in range(SPLITS)]
    rows = []
    for segment, whole in wholes.items():
        results = []
        for small in splits[segment]:
            large = Moments(
                whole.columns,
                whole.n - small.n,
                whole.total - small.total,
                whole.cross - small.cross,
            )
            results.append(compare_groups(large, small))
        smd = np.array([r.max_abs_smd for r in results])
        p = np.array([r.p_value for r in results])
        first = results[0]
        rows.append(
            {
                "segment": segment,
                "split_from": "treatment",
                "small_part_share_target": SMALL_PART_SHARE,
                "splits": SPLITS,
                "seed": SEED,
                "first_n_large": first.n_a,
                "first_n_small": first.n_b,
                "first_max_smd": first.max_abs_smd,
                "first_max_smd_feature": first.max_feature,
                "first_balance_statistic": first.statistic,
                "first_balance_p": first.p_value,
                "median_max_smd": float(np.median(smd)),
                "largest_max_smd": float(smd.max()),
                "median_balance_p": float(np.median(p)),
                "smallest_balance_p": float(p.min()),
                "share_p_below_0_05": float(np.mean(p < 0.05)),
                "real_max_smd": real[segment]["max_smd"],
                "splits_with_max_smd_at_least_real": int(np.sum(smd >= real[segment]["max_smd"])),
                "splits_with_p_at_most_real": int(np.sum(p <= real[segment]["balance_p"])),
            }
        )
    return rows


def interval_fields(name: str, interval: LambdaSet) -> dict:
    """Ends of the set when it is one interval; the text always shows every piece."""
    single = len(interval.intervals) == 1
    text = " u ".join(f"[{low:.6g}; {high:.6g}]" for low, high in interval.intervals)
    return {
        f"{name}_low": interval.intervals[0][0] if single else "",
        f"{name}_high": interval.intervals[0][1] if single else "",
        f"{name}_set": text,
    }


def lambda_row(data: Scan, segment: str) -> dict:
    result = estimate_lambda(
        group(data, segment, treatment=1, exposure=1),
        group(data, segment, treatment=1, exposure=0),
        group(data, segment, treatment=0),
    )
    pooled = result.pooled
    return {
        "segment": segment,
        "n_exposed": result.n_exposed,
        "n_unexposed": result.n_unexposed,
        "n_control": result.n_control,
        "lambda": pooled.estimate,
        **interval_fields("ci95", pooled.interval95),
        **interval_fields("ci99", pooled.interval99),
        "diagnosis": result.diagnosis.value,
        "common_lambda_statistic": result.common_statistic,
        "common_lambda_dof": result.common_dof,
        "common_lambda_p": result.common_p_value,
    }


def f3_row(data: Scan, segment: str) -> dict:
    """Unexposed minus control at f3: as it should be if control mirrors treatment, and as is."""
    treated = group(data, segment, treatment=1).mean()[KEY_INDEX]
    unexposed = group(data, segment, treatment=1, exposure=0).mean()[KEY_INDEX]
    control_group = group(data, segment, treatment=0)
    unexposed_group = group(data, segment, treatment=1, exposure=0)
    control = control_group.mean()[KEY_INDEX]
    # SMD units: divide by the root of the mean of the two group variances (U and control).
    variances = [g.cov()[KEY_INDEX, KEY_INDEX] for g in (unexposed_group, control_group)]
    sd = np.sqrt(np.mean(variances))
    return {
        "segment": segment,
        "f3_mean_treatment": treated,
        "f3_mean_unexposed": unexposed,
        "f3_mean_control": control,
        "u_minus_c_expected": unexposed - treated,
        "u_minus_c_observed": unexposed - control,
        "u_minus_c_expected_smd": (unexposed - treated) / sd,
        "u_minus_c_observed_smd": compare_groups(unexposed_group, control_group).smd[KEY_INDEX],
    }


def visit_rows(data: Scan, segment: str) -> list[dict]:
    groups = {
        "control": {"treatment": 0},
        "unexposed": {"treatment": 1, "exposure": 0},
        "exposed": {"treatment": 1, "exposure": 1},
        "treatment": {"treatment": 1},
    }
    rows = []
    for name, wanted in groups.items():
        n = group(data, segment, **wanted).n
        visits = group(data, segment, **wanted, visit=1).n
        # One "session" per person, so the ratio is the plain proportion of people.
        estimate = ratio_from_table(
            sessions=[1, 1], converting_sessions=[1, 0], users=[visits, n - visits]
        )
        low, high = estimate.ci if estimate.ci else ("", "")
        rows.append(
            {
                "segment": segment,
                "group": name,
                "n": n,
                "visits": visits,
                "visit_rate": estimate.ratio,
                "ci95_low": low,
                "ci95_high": high,
            }
        )
    return rows


def weighted_gap(visitors: Moments, others: Moments, weight: float) -> tuple[np.ndarray, ...]:
    """Feature means and variances when each person with visit = 0 counts `weight` times."""
    mass = visitors.n + weight * others.n
    mean = (visitors.total + weight * others.total) / mass
    square = (np.diag(visitors.cross) + weight * np.diag(others.cross)) / mass
    return mean, square - mean**2


def weighted_smd(data: Scan, segment: str, weight: float) -> tuple[np.ndarray, float]:
    """(SMD of every feature, raw f3 gap), treatment minus control, after re-weighting.

    If people had been kept with a probability that depends only on `visit`, the same in
    both groups, then undoing it with the right weight would make the groups alike again.
    """
    means, variances = [], []
    for arm in (1, 0):
        visitors = group(data, segment, treatment=arm, visit=1)
        others = group(data, segment, treatment=arm, visit=0)
        mean, variance = weighted_gap(visitors, others, weight)
        means.append(mean)
        variances.append(variance)
    gap = means[0] - means[1]
    # A feature can be constant among the very few visitors of a tiny group: SMD undefined.
    with np.errstate(invalid="ignore", divide="ignore"):
        smd = gap / np.sqrt((variances[0] + variances[1]) / 2)
    return smd, float(gap[KEY_INDEX])


def has_visitors_in_both_arms(data: Scan, segment: str) -> bool:
    return all((segment, arm, 0, 1) in data.cells for arm in (1, 0))


def label_rows(data: Scan, segment: str) -> tuple[dict, list[dict]]:
    """Try every weight; `0` keeps visitors only and `inf` keeps non-visitors only."""
    weights = [float(w) for w in WEIGHTS]
    if has_visitors_in_both_arms(data, segment):
        weights = [0.0, *weights]
    grid = []
    for weight in [*weights, np.inf]:
        if np.isinf(weight):
            arms = [group(data, segment, treatment=arm, visit=0) for arm in (1, 0)]
            result = compare_groups(*arms)
            smd, gap = result.smd, float(arms[0].mean()[KEY_INDEX] - arms[1].mean()[KEY_INDEX])
        else:
            smd, gap = weighted_smd(data, segment, weight)
        grid.append(
            {
                "segment": segment,
                "weight_visit0": weight,
                "f3_gap_t_minus_c": gap,
                "f3_smd": float(smd[KEY_INDEX]),
                "max_abs_smd": float(np.nanmax(np.abs(smd))),
            }
        )
    best_f3 = min(grid, key=lambda row: abs(row["f3_smd"]))
    best_all = min(grid, key=lambda row: row["max_abs_smd"])
    unweighted = weighted_smd(data, segment, 1.0)[0]
    gaps = np.array([row["f3_gap_t_minus_c"] for row in grid])
    summary = {
        "segment": segment,
        "weights_tried": len(grid),
        "f3_smd_unweighted": float(unweighted[KEY_INDEX]),
        "f3_smd_smallest_abs": abs(best_f3["f3_smd"]),
        "f3_best_weight": best_f3["weight_visit0"],
        "f3_gap_changes_sign": bool(gaps.min() < 0 < gaps.max()),
        "max_smd_unweighted": float(np.max(np.abs(unweighted))),
        "max_smd_smallest": best_all["max_abs_smd"],
        "max_smd_best_weight": best_all["weight_visit0"],
    }
    return summary, grid


def reweighted_lambda_rows(data: Scan, segment: str) -> list[dict]:
    """Lambda of one segment if people with visit = 0 had counted `weight` times.

    A whole-number weight a/b is applied by counting non-visitors a times and visitors b
    times. That keeps the point estimate meaningful but inflates the number of people, so
    no interval or verdict is reported from these tables.
    """
    rows = []
    for a, b in RATIOS:
        parts = []
        for wanted in (
            {"treatment": 1, "exposure": 1},
            {"treatment": 1, "exposure": 0},
            {"treatment": 0},
        ):
            visitors = group(data, segment, **wanted, visit=1)
            others = group(data, segment, **wanted, visit=0)
            parts.append(total([others] * a + [visitors] * b))
        exposed, unexposed, control = parts
        rows.append(
            {
                "segment": segment,
                "weight_visit0": a / b,
                "lambda": estimate_lambda(exposed, unexposed, control).pooled.estimate,
                "max_smd": compare_groups(exposed + unexposed, control).max_abs_smd,
            }
        )
    return rows


def literature_rows() -> list[dict]:
    """Figures quoted from published work, copied by hand from the pages."""
    return [
        {
            "source": "Diemert et al., arXiv 2111.10106",
            "url": "https://ar5iv.labs.arxiv.org/html/2111.10106",
            "item": "p-value of the classifier two-sample test (table 3 gives 0.13667)",
            "value": 0.137,
            "what_was_tested": "whether a classifier can predict treatment from the 12 features",
        },
        {
            "source": "Singh, arXiv 2604.06123v1",
            "url": "https://arxiv.org/html/2604.06123",
            "item": "propensity AUC",
            "value": 0.509,
            "what_was_tested": "logistic regression predicting treatment from the 12 features",
        },
    ]


def limit_rows() -> list[dict]:
    """Figures on the strength of the diagnosis, copied from the validation run."""
    with open(config.RESULTS_DIR / "validation_checks.csv", encoding="utf-8") as handle:
        checks = {row["code"]: row for row in csv.DictReader(handle)}
    codes = ("L-own_label_sampled", "L-own_label_sampled-cons")
    return [
        {key: checks[code][key] for key in ("code", "description", "value", "runs", "mc_error")}
        for code in codes
    ]


def main() -> None:
    pa.set_cpu_count(3)
    data = scan(config.INTERIM_DIR / build.CRITEO_TABLE)
    check_against_build(data)
    names = (*SEGMENTS, ALL)
    rng = np.random.default_rng(SEED)
    balance = [balance_row(data, s, rng) for s in names]
    write_csv("a_balance.csv", balance)
    write_csv("a_placebo.csv", placebo_rows(data, {row["segment"]: row for row in balance}))
    write_csv("a_lambda.csv", [lambda_row(data, s) for s in names])
    write_csv("a_f3.csv", [f3_row(data, s) for s in names])
    write_csv("a_visit.csv", [row for s in names for row in visit_rows(data, s)])
    labels = [label_rows(data, s) for s in names]
    write_csv("a_label_sampling.csv", [summary for summary, _ in labels])
    write_csv("a_label_sampling_grid.csv", [row for _, grid in labels for row in grid])
    write_csv("a_reweighted_lambda.csv", reweighted_lambda_rows(data, "A"))
    write_csv("a_literature.csv", literature_rows())
    write_csv("a_limits.csv", limit_rows())
    print("Wrote reports/results/a_*.csv")


if __name__ == "__main__":
    main()
