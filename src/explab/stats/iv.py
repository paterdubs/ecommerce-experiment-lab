"""Effect of being assigned (ITT), effect of seeing the ad (CACE) and the naive comparison.

Notation: T / C are the groups assigned to treatment / control. Y is the outcome, E is 1 for a
person who saw the ad. For a group g: n_g people, mean ybar_g, sample covariance S_g
(divisor n_g - 1).

All inputs are `Moments` of whole cells (assignment x exposure). E is constant inside a cell,
so nothing about E has to be stored as a column.

1. ITT (intention to treat)
---------------------------
    ITT = ybar_T - ybar_C
    SE  = sqrt(S_T,yy / n_T + S_C,yy / n_C)          unpooled
    interval = ITT +- z_{1 - alpha/2} SE

With the divisor n - 1 this is exactly the HC2 robust standard error of the regression
y ~ 1 + T (HC0 would use the divisor n). `proportions.compare_proportions` uses the divisor n,
so its SE is smaller by a factor of about 1 - 1 / (2 n).

2. CACE (complier average causal effect)
----------------------------------------
    first stage  d_E = ebar_T - ebar_C         difference of the shares who saw the ad
    CACE = ITT / d_E                           (Wald / two stage least squares estimator)

Delta method for a ratio of two estimates, keeping the covariance of Y and E:

    Var(CACE) ~= [V_yy - 2 CACE V_ye + CACE^2 V_ee] / d_E^2,
    V = S_T / n_T + S_C / n_C        2 x 2 covariance of (ITT, d_E)

The bracket is the variance of the ITT of the residual Y - CACE * E, so this equals the
robust sandwich of two stage least squares with assignment as the instrument (HC2 divisors).
It works when nobody in control saw the ad (S_C,ee = 0).

When the delta interval cannot be trusted. It replaces the ratio by a straight line around the
estimate, which needs d_E to be far from 0 compared with its own noise. The measure is
F = d_E^2 / Var(d_E). Below `WEAK_FIRST_STAGE_F` = 10 (rule of thumb of Staiger & Stock,
1997, Econometrica 65) no SE and no interval are returned. F >= 10 is not a guarantee: with
strong self-selection, rare outcomes or few exposed people the coverage can still be off.
Without control exposure F is close to the number of exposed people divided by
(1 - share exposed).

Assumptions (none can be checked by these functions):
random assignment; assignment changes the outcome only through seeing the ad (exclusion
restriction); nobody sees the ad because they were assigned to control (monotonicity); people
are independent. Without them ITT / d_E is only a ratio of two differences.

3. Naive comparison
-------------------
    naive = mean(y | saw the ad) - mean(y | did not see it, control group included)

with the same unpooled SE. Seeing the ad happens after assignment and depends on the person, so
this is a description of two different kinds of people, NOT an effect of the ad. It exists to
show how far it is from CACE (never compare it with ITT: the two refer to different people).

When a quantity is undefined the result holds None, never nan or infinity, and `warnings`
says why: "no_variation" (SE would be 0), "weak_first_stage", "no_first_stage" (d_E <= 0),
"no_exposed_people", "no_unexposed_people", "too_few_people" (a group of 1),
"small_cell_count" (a 0/1 outcome with fewer than 10 ones or zeros in a group),
"small_sample" (a group below 30).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.stats import norm

from explab.stats.moments import Moments
from explab.stats.proportions import MIN_CELL_COUNT, check_open_unit

WEAK_FIRST_STAGE_F = 10.0
MIN_ARM_SIZE = 30
# A residual variance below this share of its parts is rounding noise, not information.
_NOISE_TOLERANCE = 1e-12


@dataclass(frozen=True)
class IttResult:
    """Treatment minus control, whatever the person saw."""

    outcome: str
    n_treatment: int
    n_control: int
    mean_treatment: float
    mean_control: float
    estimate: float
    standard_error: float | None
    ci: tuple[float, float] | None
    alpha: float
    reliable: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class CaceResult:
    """ITT divided by the difference in the share who saw the ad."""

    outcome: str
    itt: IttResult
    exposure_rate_treatment: float
    exposure_rate_control: float
    first_stage: float  # difference of the two exposure rates
    first_stage_se: float | None
    first_stage_f: float | None  # None when the first stage has no sampling variation
    estimate: float | None
    standard_error: float | None
    ci: tuple[float, float] | None
    alpha: float
    reliable: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class NaiveComparison:
    """People who saw the ad minus everybody who did not. Descriptive, not causal."""

    outcome: str
    n_exposed: int
    n_unexposed: int
    mean_exposed: float | None
    mean_unexposed: float | None
    estimate: float | None
    standard_error: float | None
    ci: tuple[float, float] | None
    alpha: float
    reliable: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _Difference:
    estimate: float
    standard_error: float | None
    ci: tuple[float, float] | None
    warnings: tuple[str, ...]


def outcome_index(groups: tuple[Moments, ...], outcome: str) -> int:
    """Position of `outcome`; all groups must describe the same columns."""
    columns = groups[0].columns
    if any(group.columns != columns for group in groups):
        raise ValueError("all groups must have the same columns in the same order")
    if outcome not in columns:
        raise ValueError(f"unknown outcome column: {outcome!r}")
    return columns.index(outcome)


def interval(estimate: float, standard_error: float, alpha: float) -> tuple[float, float]:
    half_width = float(norm.isf(alpha / 2)) * standard_error
    return (estimate - half_width, estimate + half_width)


def _is_rare_binary(group: Moments, j: int) -> bool:
    # For a 0/1 column the sum equals the sum of squares, so the sum counts the ones.
    ones = group.total[j]
    if ones != group.cross[j, j]:
        return False
    return min(ones, group.n - ones) < MIN_CELL_COUNT


def _difference(first: Moments, second: Moments, j: int, alpha: float) -> _Difference:
    """mean(first) - mean(second) of column j with the unpooled standard error."""
    estimate = float(first.mean()[j] - second.mean()[j])
    groups = (first, second)
    warnings = []
    if any(group.n < MIN_ARM_SIZE for group in groups):
        warnings.append("small_sample")
    if any(_is_rare_binary(group, j) for group in groups):
        warnings.append("small_cell_count")

    standard_error = ci = None
    if any(group.n < 2 for group in groups):
        warnings.append("too_few_people")
    else:
        variance = sum(float(group.cov()[j, j]) / group.n for group in groups)
        if variance > 0:
            standard_error = math.sqrt(variance)
            ci = interval(estimate, standard_error, alpha)
        else:
            warnings.append("no_variation")
    return _Difference(estimate, standard_error, ci, tuple(warnings))


def intention_to_treat(
    treatment: Moments, control: Moments, outcome: str, *, alpha: float = 0.05
) -> IttResult:
    """Difference of means between the assigned groups (module docstring, section 1)."""
    alpha = check_open_unit("alpha", alpha)
    j = outcome_index((treatment, control), outcome)
    if treatment.n == 0 or control.n == 0:
        raise ValueError("both groups need at least one person")
    result = _difference(treatment, control, j, alpha)
    return IttResult(
        outcome=outcome,
        n_treatment=treatment.n,
        n_control=control.n,
        mean_treatment=float(treatment.mean()[j]),
        mean_control=float(control.mean()[j]),
        estimate=result.estimate,
        standard_error=result.standard_error,
        ci=result.ci,
        alpha=alpha,
        reliable=not result.warnings,
        warnings=result.warnings,
    )


def _union(*cells: Moments | None) -> Moments | None:
    """All people of the given cells; None if there is nobody."""
    present = [cell for cell in cells if cell is not None and cell.n > 0]
    if not present:
        return None
    total = present[0]
    for cell in present[1:]:
        total = total + cell
    return total


def _arm_outcome_exposure(
    arm: Moments, exposed: Moments | None, j: int
) -> tuple[float, float, float, float]:
    """(exposure share, S_yy, S_ye, S_ee) of one assigned group."""
    n, n_exposed = arm.n, exposed.n if exposed is not None else 0
    share = n_exposed / n
    s_yy = float(arm.cov()[j, j])
    s_ee = n_exposed * (n - n_exposed) / (n * (n - 1))
    s_ye = 0.0
    if n_exposed and s_yy > 0:
        # sum (y - ybar)(e - ebar) = (sum of y over exposed) - n_exposed * ybar
        s_ye = float(exposed.total[j] - n_exposed * arm.mean()[j]) / (n - 1)
    return share, s_yy, s_ye, s_ee


def complier_effect(
    *,
    treatment_exposed: Moments | None,
    treatment_unexposed: Moments | None,
    control_unexposed: Moments | None,
    control_exposed: Moments | None = None,
    outcome: str,
    alpha: float = 0.05,
) -> CaceResult:
    """CACE with a delta method interval (module docstring, section 2).

    A cell with nobody in it may be passed as None.
    """
    treatment = _union(treatment_exposed, treatment_unexposed)
    control = _union(control_exposed, control_unexposed)
    if treatment is None or control is None:
        raise ValueError("both assigned groups need at least one person")
    itt = intention_to_treat(treatment, control, outcome, alpha=alpha)
    j = outcome_index((treatment, control), outcome)

    warnings = list(itt.warnings)
    share_t = (treatment_exposed.n if treatment_exposed is not None else 0) / treatment.n
    share_c = (control_exposed.n if control_exposed is not None else 0) / control.n
    first_stage = share_t - share_c
    cace = first_stage_se = f_statistic = standard_error = ci = None

    if first_stage <= 0:
        warnings.append("no_first_stage")
    else:
        cace = itt.estimate / first_stage

    if cace is not None and treatment.n >= 2 and control.n >= 2:
        arms = (
            (treatment.n, _arm_outcome_exposure(treatment, treatment_exposed, j)),
            (control.n, _arm_outcome_exposure(control, control_exposed, j)),
        )
        # Covariance matrix of (ITT, first stage).
        v_yy = sum(s_yy / n for n, (_, s_yy, _, _) in arms)
        v_ye = sum(s_ye / n for n, (_, _, s_ye, _) in arms)
        v_ee = sum(s_ee / n for n, (_, _, _, s_ee) in arms)
        first_stage_se = math.sqrt(v_ee)
        if v_ee > 0:
            f_statistic = first_stage**2 / v_ee

        residual_variance = v_yy - 2 * cace * v_ye + cace**2 * v_ee
        if f_statistic is not None and f_statistic < WEAK_FIRST_STAGE_F:
            warnings.append("weak_first_stage")
        elif residual_variance <= _NOISE_TOLERANCE * (v_yy + cace**2 * v_ee):
            if "no_variation" not in warnings:
                warnings.append("no_variation")
        else:
            standard_error = math.sqrt(residual_variance) / first_stage
            ci = interval(cace, standard_error, alpha)

    return CaceResult(
        outcome=outcome,
        itt=itt,
        exposure_rate_treatment=share_t,
        exposure_rate_control=share_c,
        first_stage=first_stage,
        first_stage_se=first_stage_se,
        first_stage_f=f_statistic,
        estimate=cace,
        standard_error=standard_error,
        ci=ci,
        alpha=itt.alpha,
        reliable=not warnings,
        warnings=tuple(warnings),
    )


def naive_comparison(
    *,
    treatment_exposed: Moments | None,
    treatment_unexposed: Moments | None,
    control_unexposed: Moments | None,
    control_exposed: Moments | None = None,
    outcome: str,
    alpha: float = 0.05,
) -> NaiveComparison:
    """Saw the ad minus did not see it (module docstring, section 3). Not a causal effect."""
    alpha = check_open_unit("alpha", alpha)
    exposed = _union(treatment_exposed, control_exposed)
    unexposed = _union(treatment_unexposed, control_unexposed)
    present = tuple(group for group in (exposed, unexposed) if group is not None)
    if not present:
        raise ValueError("there is nobody to compare")
    j = outcome_index(present, outcome)

    warnings: tuple[str, ...] = ()
    estimate = standard_error = ci = None
    if exposed is None:
        warnings = ("no_exposed_people",)
    elif unexposed is None:
        warnings = ("no_unexposed_people",)
    else:
        result = _difference(exposed, unexposed, j, alpha)
        estimate, standard_error, ci = result.estimate, result.standard_error, result.ci
        warnings = result.warnings

    return NaiveComparison(
        outcome=outcome,
        n_exposed=exposed.n if exposed is not None else 0,
        n_unexposed=unexposed.n if unexposed is not None else 0,
        mean_exposed=float(exposed.mean()[j]) if exposed is not None else None,
        mean_unexposed=float(unexposed.mean()[j]) if unexposed is not None else None,
        estimate=estimate,
        standard_error=standard_error,
        ci=ci,
        alpha=alpha,
        reliable=not warnings,
        warnings=warnings,
    )
