"""Difference between two conversion rates, with intervals and a z test.

Notation: control c and treatment t, x conversions out of n people, p = x / n.

Difference (Wald, unpooled)
---------------------------
    d  = p_t - p_c
    SE = sqrt(p_c (1 - p_c) / n_c + p_t (1 - p_t) / n_t)
    z  = d / SE,            p-value = 2 P(Z > |z|)
    interval = d +- c SE,   c = z_{1 - alpha/2} unless `critical_value` is given

The same unpooled SE is used for the test and for the interval, so (with the default c)
the interval contains 0 exactly when p-value >= alpha. A pooled z test, the default of
statsmodels `proportions_ztest`, uses a different SE and can disagree near the boundary.
The unpooled SE is also the one behind the sample size formula in `power`.

A sequential design passes its boundary c_k as `critical_value`; the interval is then
d +- c_k SE. The p-value stays the nominal, single-look one and must not be compared with
alpha after several looks.

Relative lift (delta method on the log scale)
---------------------------------------------
    lift = p_t / p_c - 1
    Var(log(p_t / p_c)) ~= (1 - p_t) / (n_t p_t) + (1 - p_c) / (n_c p_c)
    interval = exp(log(p_t / p_c) +- c SE_log) - 1

The log scale is used because a ratio cannot go below 0 and its logarithm is much closer to
normal than the ratio itself (Katz et al., 1978, Biometrics 34). The bounds can never fall
below -100%. Because it is another scale, very close to the boundary this interval can
contain 0 while the interval of the difference does not; decisions use the difference.

Assumptions
-----------
Each person is assigned at random, counted once and independent of the others (the unit of
analysis is the unit of assignment). Both groups are large enough for the normal
approximation: at least `MIN_CELL_COUNT` conversions and non-conversions in each.

When a quantity is undefined the result holds None, never nan or infinity:
SE = 0 (each group is all 0% or all 100%) gives no z, p-value or interval, because the
Wald formula would claim certainty from no variation; no control conversions gives no lift;
no conversions in either group gives no lift interval (log of 0).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Integral

from scipy.stats import norm

# Textbook rule for comparing two proportions: at least 10 successes and 10 failures in
# each group (Moore & McCabe, Introduction to the Practice of Statistics). Below this the
# interval and p-value are still returned, but flagged.
MIN_CELL_COUNT = 10


def check_count(name: str, value: object, minimum: int = 0) -> int:
    """`value` as an int, or ValueError. Floats and booleans are not counts."""
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(value)


def check_open_unit(name: str, value: float) -> float:
    """`value` if it lies strictly between 0 and 1, or ValueError (nan fails too)."""
    if not 0 < value < 1:
        raise ValueError(f"{name} must be strictly between 0 and 1, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class ProportionComparison:
    """Every difference and lift is treatment relative to control. Rates are on 0 to 1."""

    control_conversions: int
    control_users: int
    treatment_conversions: int
    treatment_users: int
    control_rate: float
    treatment_rate: float
    difference: float  # treatment_rate - control_rate
    standard_error: float  # unpooled
    z: float | None
    p_value: float | None  # two-sided, single look
    difference_ci: tuple[float, float] | None
    relative_lift: float | None  # 0.10 means +10% of the control rate
    log_ratio_se: float | None
    relative_lift_ci: tuple[float, float] | None
    alpha: float
    critical_value: float  # multiplier used by both intervals
    reliable: bool  # False when any warning applies
    warnings: tuple[str, ...]  # "no_variation", "small_cell_count", "relative_lift_undefined"


def compare_proportions(
    *,
    control_conversions: int,
    control_users: int,
    treatment_conversions: int,
    treatment_users: int,
    alpha: float = 0.05,
    critical_value: float | None = None,
) -> ProportionComparison:
    """Compare two conversion rates (formulas in the module docstring)."""
    n_c = check_count("control_users", control_users, minimum=1)
    n_t = check_count("treatment_users", treatment_users, minimum=1)
    x_c = check_count("control_conversions", control_conversions)
    x_t = check_count("treatment_conversions", treatment_conversions)
    if x_c > n_c:
        raise ValueError(f"control_conversions must not exceed control_users, got {x_c} > {n_c}")
    if x_t > n_t:
        raise ValueError(
            f"treatment_conversions must not exceed treatment_users, got {x_t} > {n_t}"
        )
    alpha = check_open_unit("alpha", alpha)
    if critical_value is None:
        critical_value = float(norm.isf(alpha / 2))
    elif not (math.isfinite(critical_value) and critical_value > 0):
        raise ValueError(f"critical_value must be a positive number, got {critical_value!r}")

    p_c, p_t = x_c / n_c, x_t / n_t
    difference = p_t - p_c
    se = math.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)

    z = p_value = difference_ci = None
    if se > 0:
        z = difference / se
        p_value = float(2 * norm.sf(abs(z)))
        difference_ci = (difference - critical_value * se, difference + critical_value * se)

    lift = log_se = lift_ci = None
    if x_c > 0:
        lift = p_t / p_c - 1
        # se > 0 rules out 100% against 100%, where the log-scale SE would be 0.
        if x_t > 0 and se > 0:
            log_se = math.sqrt((1 - p_t) / x_t + (1 - p_c) / x_c)
            log_ratio = math.log(p_t / p_c)
            lift_ci = (
                math.expm1(log_ratio - critical_value * log_se),
                math.expm1(log_ratio + critical_value * log_se),
            )

    warnings = []
    if se == 0:
        warnings.append("no_variation")
    if min(x_c, n_c - x_c, x_t, n_t - x_t) < MIN_CELL_COUNT:
        warnings.append("small_cell_count")
    if lift is None:
        warnings.append("relative_lift_undefined")

    return ProportionComparison(
        control_conversions=x_c,
        control_users=n_c,
        treatment_conversions=x_t,
        treatment_users=n_t,
        control_rate=p_c,
        treatment_rate=p_t,
        difference=difference,
        standard_error=se,
        z=z,
        p_value=p_value,
        difference_ci=difference_ci,
        relative_lift=lift,
        log_ratio_se=log_se,
        relative_lift_ci=lift_ci,
        alpha=alpha,
        critical_value=float(critical_value),
        reliable=not warnings,
        warnings=tuple(warnings),
    )
