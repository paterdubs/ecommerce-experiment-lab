"""Part B: how large is the effect, and how do the wrong ways of computing it differ?

Writes `reports/results/b_*.csv`. Run with

    uv run --no-sync python analysis/b_effects.py

All rates and differences are on the 0 to 1 scale. Segment `ALL` is the plain union of
the eight segments. Only segment A supports a causal reading, and it does not meet the
lambda criterion, so the main figures always go with the two sensitivity tables.
"""

import os

# Set before NumPy is imported: keeps the matrix products on three threads.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "3")
os.environ.setdefault("OMP_NUM_THREADS", "3")

import csv  # noqa: E402
from functools import reduce  # noqa: E402
from operator import add  # noqa: E402

import numpy as np  # noqa: E402

from explab import build, config  # noqa: E402
from explab.stats.adjust import AdjustedEffect, cuped, lin_regression  # noqa: E402
from explab.stats.iv import complier_effect, intention_to_treat, naive_comparison  # noqa: E402
from explab.stats.moments import Moments  # noqa: E402
from explab.stats.proportions import compare_proportions  # noqa: E402
from explab.stats.ratio import ratio_from_table  # noqa: E402

SEGMENTS = tuple("ABCDEFGH")
ALL = "ALL"
MAIN = "A"
# Weight of a person with visit = 0 in the label-sampling scenario.
WEIGHTS = (1.0, 4 / 3, 1.5, 2.0)

Cells = dict[tuple[str, int, int], Moments]


def reading(segment: str) -> str:
    """What the difference between the arms of a segment may be called."""
    if segment == MAIN:
        return "hiệu quả, không đạt tiêu chí λ"
    if segment in "EFG":
        return "không phân biệt được"
    return "chênh lệch giữa hai nhóm, không phải hiệu quả"


def write_csv(name: str, rows: list[dict]) -> None:
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RESULTS_DIR / name, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(name: str) -> list[dict]:
    with open(config.RESULTS_DIR / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def cell_groups(cells: Cells, segment: str) -> dict[str, Moments | None]:
    """The exposure cells of one segment (or ALL), keyed as `complier_effect` expects."""
    result: dict[str, Moments | None] = {}
    for name, arm, exposure in (
        ("treatment_exposed", 1, 1),
        ("treatment_unexposed", 1, 0),
        ("control_unexposed", 0, 0),
        ("control_exposed", 0, 1),
    ):
        parts = [
            moments
            for key, moments in cells.items()
            if segment in (ALL, key[0]) and key[1:] == (arm, exposure)
        ]
        result[name] = reduce(add, parts) if parts else None
    return result


def arms(cells: Cells, segment: str) -> tuple[Moments, Moments]:
    groups = cell_groups(cells, segment)
    treatment = groups["treatment_exposed"] + groups["treatment_unexposed"]
    return treatment, groups["control_unexposed"]


def count(group: Moments, outcome: str) -> int:
    return round(float(group.total[group.columns.index(outcome)]))


def bounds(prefix: str, interval: tuple[float, float] | None) -> dict:
    low, high = interval if interval else ("", "")
    return {f"{prefix}_ci95_low": low, f"{prefix}_ci95_high": high}


def rate_rows(cells: Cells, segment: str) -> list[dict]:
    groups = cell_groups(cells, segment)
    treatment, control = arms(cells, segment)
    named = {
        "control": control,
        "treatment": treatment,
        "exposed": groups["treatment_exposed"],
        "unexposed_treatment": groups["treatment_unexposed"],
        "not_exposed_incl_control": groups["treatment_unexposed"] + control,
    }
    rows = []
    for outcome in build.OUTCOMES:
        for name, group in named.items():
            events = count(group, outcome)
            # One "session" per person, so the ratio is the plain proportion of people.
            estimate = ratio_from_table(
                sessions=[1, 1], converting_sessions=[1, 0], users=[events, group.n - events]
            )
            rows.append(
                {
                    "segment": segment,
                    "outcome": outcome,
                    "group": name,
                    "n": group.n,
                    "events": events,
                    "rate": estimate.ratio,
                    **bounds("rate", estimate.ci),
                }
            )
    return rows


def effect_row(cells: Cells, segment: str, outcome: str) -> dict:
    groups = cell_groups(cells, segment)
    treatment, control = arms(cells, segment)
    itt = intention_to_treat(treatment, control, outcome)
    cace = complier_effect(**groups, outcome=outcome)
    naive = naive_comparison(**groups, outcome=outcome)
    lift = compare_proportions(
        control_conversions=count(control, outcome),
        control_users=control.n,
        treatment_conversions=count(treatment, outcome),
        treatment_users=treatment.n,
    )
    exposed = groups["treatment_exposed"]
    exposed_rate = count(exposed, outcome) / exposed.n
    # The rate the exposed would have had without the ad is a causal quantity: segment A only.
    would_see = exposed_rate - cace.estimate if segment == MAIN else None
    control_rate = itt.mean_control
    return {
        "segment": segment,
        "outcome": outcome,
        "reading": reading(segment),
        "n_treatment": treatment.n,
        "n_control": control.n,
        "n_exposed": exposed.n,
        "exposed_share_of_treatment": cace.exposure_rate_treatment,
        "control_rate": control_rate,
        "treatment_rate": itt.mean_treatment,
        "diff_t_minus_c": itt.estimate,
        **bounds("diff", itt.ci),
        "relative_lift": lift.relative_lift,
        **bounds("relative_lift", lift.relative_lift_ci),
        "diff_over_exposed_share": cace.estimate,
        **bounds("diff_over_exposed_share", cace.ci),
        "naive": naive.estimate,
        **bounds("naive", naive.ci),
        "naive_over_cace": naive.estimate / cace.estimate if cace.estimate else "",
        "exposed_rate": exposed_rate,
        "would_see_rate_without_ad": would_see,
        "would_see_over_control": would_see / control_rate if would_see else "",
        "warnings": ";".join(dict.fromkeys(cace.warnings + naive.warnings + lift.warnings)),
    }


def main_rates(cells: Cells, outcome: str) -> dict[str, float]:
    groups = cell_groups(cells, MAIN)
    treatment, control = arms(cells, MAIN)
    exposed, unexposed = groups["treatment_exposed"], groups["treatment_unexposed"]
    return {
        "p": exposed.n / treatment.n,
        "y_u": count(unexposed, outcome) / unexposed.n,
        "y_e": count(exposed, outcome) / exposed.n,
        "y_t": count(treatment, outcome) / treatment.n,
        "y_c": count(control, outcome) / control.n,
    }


def missing_control_rows(cells: Cells) -> list[dict]:
    """Scenario a (an assumption): control holds only a share lambda of its would-see people.

    Control is then a mix of would-not-see people (weight 1 - p, rate y_u) and would-see
    people (weight lambda p, unknown rate y0e, assumed the same for the missing and the
    present ones):

        y_c = [(1 - p) y_u + lambda p y0e] / (1 - p + lambda p)

    Solve for y0e; then CACE = y_e - y0e and ITT = p CACE. At lambda = 1 this is the
    usual estimator. Point estimates only: the noise of lambda and of the rates is not
    combined into an interval.
    """
    lam = read_csv("a_lambda.csv")
    lam = next(row for row in lam if row["segment"] == MAIN)
    scenarios = (
        ("lambda = 1", 1.0),
        ("lambda ước lượng", float(lam["lambda"])),
        ("cận trên khoảng 99%", float(lam["ci99_high"])),
        ("cận dưới khoảng 99%", float(lam["ci99_low"])),
    )
    rows = []
    for outcome in build.OUTCOMES:
        r = main_rates(cells, outcome)
        p, y_u, y_e, y_c = r["p"], r["y_u"], r["y_e"], r["y_c"]
        naive = naive_comparison(**cell_groups(cells, MAIN), outcome=outcome).estimate
        # The lambda at which y0e would equal y_e, that is, no effect at all.
        zero_effect = (1 - p) * (y_c - y_u) / (p * (y_e - y_c))
        for name, value in scenarios:
            y0e = (y_c * (1 - p + value * p) - (1 - p) * y_u) / (value * p)
            cace = y_e - y0e
            itt = p * cace
            rows.append(
                {
                    "segment": MAIN,
                    "outcome": outcome,
                    "scenario": name,
                    "lambda": value,
                    "itt": itt,
                    "relative_lift": itt / (r["y_t"] - itt),
                    "cace": cace,
                    "would_see_rate_without_ad": y0e,
                    "naive": naive,
                    "naive_over_cace": naive / cace,
                    "lambda_at_zero_effect": zero_effect,
                }
            )
    return rows


def label_sampling_rows(cells: Cells) -> list[dict]:
    """Scenario b (an assumption): each person without a visit should count `w` times.

    The same w in both arms. A conversion implies a visit, so only visitors convert and a
    weighted rate is events / (visitors + w * non-visitors). Point estimates only.
    """
    reweighted = {
        float(row["weight_visit0"]): float(row["lambda"])
        for row in read_csv("a_reweighted_lambda.csv")
    }
    groups = cell_groups(cells, MAIN)
    named = (groups["treatment_exposed"], groups["treatment_unexposed"], arms(cells, MAIN)[1])
    rows = []
    for outcome in build.OUTCOMES:
        for weight in WEIGHTS:
            mass_e, mass_u, mass_c = (
                count(g, "visit") + weight * (g.n - count(g, "visit")) for g in named
            )
            events_e, events_u, events_c = (count(g, outcome) for g in named)
            p = mass_e / (mass_e + mass_u)
            y_e, y_c = events_e / mass_e, events_c / mass_c
            y_t = (events_e + events_u) / (mass_e + mass_u)
            itt = y_t - y_c
            cace = itt / p
            naive = y_e - (events_u + events_c) / (mass_u + mass_c)
            rows.append(
                {
                    "segment": MAIN,
                    "outcome": outcome,
                    "weight_visit0": weight,
                    "lambda": next(v for w, v in reweighted.items() if np.isclose(w, weight)),
                    "exposed_share_of_treatment": p,
                    "control_rate": y_c,
                    "treatment_rate": y_t,
                    "itt": itt,
                    "relative_lift": itt / y_c,
                    "cace": cace,
                    "would_see_rate_without_ad": y_e - cace,
                    "naive": naive,
                    "naive_over_cace": naive / cace,
                }
            )
    return rows


def correlations_in_control(control: Moments, outcome: str) -> dict[str, float]:
    """Correlation of every feature with the outcome, using control people only."""
    cov = control.cov()
    j = control.columns.index(outcome)
    return {
        name: float(cov[i, j] / np.sqrt(cov[i, i] * cov[j, j])) if cov[i, i] > 0 else 0.0
        for i, name in enumerate(build.FEATURES)
    }


def choose_covariate(correlations: dict[str, float]) -> str:
    """The rule fixed in advance: largest absolute correlation inside the control group.

    It uses neither the treatment group nor any effect, but it is applied to the same
    data that are then analysed.
    """
    return max(correlations, key=lambda name: abs(correlations[name]))


def adjustment_row(segment: str, result: AdjustedEffect) -> dict:
    return {
        "segment": segment,
        "outcome": result.outcome,
        "reading": reading(segment),
        "method": result.method,
        "n_treatment": result.n_treatment,
        "n_control": result.n_control,
        "estimate": result.estimate,
        "change_vs_unadjusted": result.estimate / result.unadjusted.estimate - 1,
        "standard_error": result.standard_error,
        "standard_error_fixed_mean": result.standard_error_fixed_mean or "",
        **bounds("estimate", result.ci),
        "variance_reduction": result.variance_reduction,
        # Variance is proportional to 1 / n, so the same precision needs (1 - r) n people.
        "people_saved_share": result.variance_reduction,
        "features_used": " ".join(result.features_used),
        "features_dropped": " ".join(result.features_dropped),
        "warnings": ";".join(result.warnings),
    }


def unadjusted_row(segment: str, result: AdjustedEffect) -> dict:
    base = result.unadjusted
    return {
        **adjustment_row(segment, result),
        "method": "unadjusted",
        "estimate": base.estimate,
        "change_vs_unadjusted": 0.0,
        "standard_error": base.standard_error,
        "standard_error_fixed_mean": "",
        **bounds("estimate", base.ci),
        "variance_reduction": 0.0,
        "people_saved_share": 0.0,
        "features_used": "",
        "features_dropped": "",
        "warnings": ";".join(base.warnings),
    }


def adjustment_rows(cells: Cells) -> tuple[list[dict], list[dict]]:
    """(three methods on A and on the pooled data, every candidate CUPED covariate)."""
    results, candidates = [], []
    for segment in (MAIN, ALL):
        treatment, control = arms(cells, segment)
        for outcome in build.OUTCOMES:
            correlations = correlations_in_control(control, outcome)
            chosen = choose_covariate(correlations)
            one = cuped(treatment, control, outcome, chosen)
            full = lin_regression(treatment, control, outcome, build.FEATURES)
            results += [
                unadjusted_row(segment, one),
                adjustment_row(segment, one),
                adjustment_row(segment, full),
            ]
            if segment != MAIN:
                continue
            ranked = sorted(correlations, key=lambda name: -abs(correlations[name]))
            for name in build.FEATURES:
                single = cuped(treatment, control, outcome, name)
                candidates.append(
                    {
                        "segment": segment,
                        "outcome": outcome,
                        "feature": name,
                        "correlation_in_control": correlations[name],
                        "rank": ranked.index(name) + 1,
                        "chosen": name == chosen,
                        "n_control": control.n,
                        "estimate": single.estimate,
                        "standard_error": single.standard_error,
                        "variance_reduction": single.variance_reduction,
                    }
                )
    return results, candidates


def pooling_rows(effects: list[dict]) -> list[dict]:
    """Is the pooled difference more than the size-weighted mix of the segment differences?"""
    rows = []
    for outcome in build.OUTCOMES:
        parts = {row["segment"]: row for row in effects if row["outcome"] == outcome}
        pooled = parts.pop(ALL)
        total = sum(row["n_treatment"] + row["n_control"] for row in parts.values())
        first = len(rows)
        for segment, row in parts.items():
            share = (row["n_treatment"] + row["n_control"]) / total
            rows.append(
                {
                    "outcome": outcome,
                    "segment": segment,
                    "reading": row["reading"],
                    "n": row["n_treatment"] + row["n_control"],
                    "share_of_people": share,
                    "diff_t_minus_c": row["diff_t_minus_c"],
                    "weighted_contribution": share * row["diff_t_minus_c"],
                    "pooled_diff": pooled["diff_t_minus_c"],
                }
            )
        unbalanced = [row for row in rows[first:] if row["segment"] in "BCDH"]
        share = sum(row["share_of_people"] for row in unbalanced)
        contribution = sum(row["weighted_contribution"] for row in unbalanced)
        rows.append(
            {
                "outcome": outcome,
                "segment": "B+C+D+H",
                "reading": reading("B"),
                "n": sum(row["n"] for row in unbalanced),
                "share_of_people": share,
                "diff_t_minus_c": contribution / share,
                "weighted_contribution": contribution,
                "pooled_diff": pooled["diff_t_minus_c"],
            }
        )
    return rows


def main() -> None:
    cells = build.read_moments(config.INTERIM_DIR / build.MOMENTS_TABLE)
    names = (*SEGMENTS, ALL)
    effects = [effect_row(cells, s, y) for y in build.OUTCOMES for s in names]
    write_csv("b_rates.csv", [row for s in names for row in rate_rows(cells, s)])
    write_csv("b_effects.csv", effects)
    write_csv("b_sensitivity_control.csv", missing_control_rows(cells))
    write_csv("b_sensitivity_sampling.csv", label_sampling_rows(cells))
    adjusted, candidates = adjustment_rows(cells)
    write_csv("b_adjustment.csv", adjusted)
    write_csv("b_cuped_candidates.csv", candidates)
    write_csv("b_pooling.csv", pooling_rows(effects))
    print("Wrote reports/results/b_*.csv")


if __name__ == "__main__":
    main()
