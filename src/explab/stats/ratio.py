"""Ratio metrics when people, not sessions, are assigned to groups (delta method).

Notation: person i of a group has s_i sessions (s_i >= 1), x_i of which include a purchase;
n people in the group, sbar = mean of s_i.

The ratio and its variance
--------------------------
    R = sum x_i / sum s_i                    purchases per session
    d_i = x_i - R s_i                        one number per person, sum d_i = 0
    Var(R) ~= Var_hat(d) / (n sbar^2),       Var_hat(d) = sum d_i^2 / (n - 1)

Why: R = xbar / sbar is a ratio of two means over people. A first order Taylor expansion
around the true ratio R0 gives R - R0 ~= mean(x_i - R0 s_i) / E[s], a plain mean of
independent terms, whose variance is Var(x - R0 s) / (n E[s]^2). The unknown R0 and E[s]
are replaced by R and sbar (Deng, Knoblich and Lu, 2018, KDD, "Applying the delta method
in metric analytics").

The divisor is n - 1 (sample variance). The result then equals the cluster-robust variance
of a regression of the session outcome on a constant, clustered by person, with the usual
G / (G - 1) small-sample factor.

Two groups
----------
    D  = R_t - R_c,       SE = sqrt(Var(R_c) + Var(R_t)),       z = D / SE
    p-value = 2 P(Z > |z|),        interval = D +- c SE
    lift = R_t / R_c - 1
    Var(log(R_t / R_c)) ~= Var(R_t) / R_t^2 + Var(R_c) / R_c^2
    lift interval = exp(log(R_t / R_c) +- c SE_log) - 1

c = z_{1 - alpha/2} unless `critical_value` is given. A sequential design passes its
boundary c_k there; the p-value stays the nominal single-look one.

The wrong way, kept for comparison
----------------------------------
`compare_sessions_as_independent` treats every session as its own trial:
Var = R (1 - R) / (sum s_i). Sessions of one person are correlated, so this is usually far
too small and raises false alarms. `design_effect` = delta variance / session variance.
With exactly one session per person the two agree up to the factor n / (n - 1).

Assumptions
-----------
* People are assigned at random and are independent of each other. In web analytics a
  "person" is an identifier such as a cookie; one human on two devices counts twice.
* Many people per group, so that R is close to normal. A few people with a very large
  number of sessions (for example bots) slow this down.
* R is an average over SESSIONS, not over people: someone with 20 sessions weighs 20 times
  as much as someone with one. "Average purchase rate per person" is a different number.
* The number of sessions s can itself be changed by the treatment. Then R can move although
  nobody became more likely to buy (more browsing visits lower R), and the difference in R
  is hard to interpret. Check sessions per person as a separate metric.
* A person without sessions adds nothing to either sum and is rejected: remove them first.

When a quantity is undefined the result holds None, never nan or infinity: one person gives
no variance; SE = 0 (every person has the same rate) gives no z, p-value or interval; no
control purchases gives no lift; no purchases in either group gives no lift interval.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike
from scipy.stats import norm

from explab.stats.proportions import (
    MIN_CELL_COUNT,
    ProportionComparison,
    check_open_unit,
    compare_proportions,
)


@dataclass(frozen=True)
class RatioEstimate:
    """One group. `ratio` is on 0 to 1."""

    ratio: float  # total_converting_sessions / total_sessions
    standard_error: float | None  # delta method
    ci: tuple[float, float] | None
    n_users: int
    total_sessions: int
    total_converting_sessions: int
    users_with_conversion: int  # at least one session with a purchase
    users_with_non_conversion: int  # at least one session without
    session_level_standard_error: float  # wrong when people have several sessions
    design_effect: float | None  # (standard_error / session_level_standard_error) ** 2
    alpha: float
    reliable: bool  # False when any warning applies
    warnings: tuple[str, ...]  # "single_user", "no_variation", "small_cell_count"


@dataclass(frozen=True)
class RatioComparison:
    """Every difference and lift is treatment relative to control."""

    control: RatioEstimate
    treatment: RatioEstimate
    difference: float  # treatment.ratio - control.ratio
    standard_error: float | None
    z: float | None
    p_value: float | None  # two-sided, single look
    difference_ci: tuple[float, float] | None
    relative_lift: float | None  # 0.10 means +10% of the control ratio
    log_ratio_se: float | None
    relative_lift_ci: tuple[float, float] | None
    design_effect: float | None  # of the difference: delta variance / session variance
    alpha: float
    critical_value: float  # multiplier used by both intervals
    reliable: bool
    warnings: tuple[str, ...]  # as for one group, plus "relative_lift_undefined"


def ratio_from_users(
    *, sessions: ArrayLike, converting_sessions: ArrayLike, alpha: float = 0.05
) -> RatioEstimate:
    """One group from one entry per person."""
    s = _count_array("sessions", sessions)
    x = _count_array("converting_sessions", converting_sessions)
    _check_same_length(sessions=s, converting_sessions=x)
    return _estimate(s, x, np.ones_like(s), alpha)


def ratio_from_table(
    *, sessions: ArrayLike, converting_sessions: ArrayLike, users: ArrayLike, alpha: float = 0.05
) -> RatioEstimate:
    """One group from a distribution table: `users` people had (sessions, converting_sessions)."""
    s = _count_array("sessions", sessions)
    x = _count_array("converting_sessions", converting_sessions)
    w = _count_array("users", users)
    _check_same_length(sessions=s, converting_sessions=x, users=w)
    return _estimate(s, x, w, alpha)


def compare_ratios(
    control: RatioEstimate,
    treatment: RatioEstimate,
    *,
    alpha: float = 0.05,
    critical_value: float | None = None,
) -> RatioComparison:
    """Compare two groups with the delta method (formulas in the module docstring)."""
    alpha = check_open_unit("alpha", alpha)
    if critical_value is None:
        critical_value = float(norm.isf(alpha / 2))
    elif not (math.isfinite(critical_value) and critical_value > 0):
        raise ValueError(f"critical_value must be a positive number, got {critical_value!r}")

    difference = treatment.ratio - control.ratio
    se = z = p_value = difference_ci = design_effect = None
    if control.standard_error is not None and treatment.standard_error is not None:
        se = math.hypot(control.standard_error, treatment.standard_error)
        session_se = math.hypot(
            control.session_level_standard_error, treatment.session_level_standard_error
        )
        if session_se > 0:
            design_effect = (se / session_se) ** 2
    if se is not None and se > 0:
        z = difference / se
        p_value = float(2 * norm.sf(abs(z)))
        difference_ci = _interval(difference, critical_value * se)

    lift = log_se = lift_ci = None
    if control.ratio > 0:
        lift = treatment.ratio / control.ratio - 1
        if treatment.ratio > 0 and se is not None and se > 0:
            log_se = math.hypot(
                control.standard_error / control.ratio,
                treatment.standard_error / treatment.ratio,
            )
            low, high = _interval(
                math.log(treatment.ratio / control.ratio), critical_value * log_se
            )
            lift_ci = (math.expm1(low), math.expm1(high))

    found = set(control.warnings) | set(treatment.warnings)
    if se == 0:
        found.add("no_variation")
    else:
        # One flat group is harmless as long as the other one varies.
        found.discard("no_variation")
    if lift is None:
        found.add("relative_lift_undefined")
    warnings = tuple(sorted(found))

    return RatioComparison(
        control=control,
        treatment=treatment,
        difference=difference,
        standard_error=se,
        z=z,
        p_value=p_value,
        difference_ci=difference_ci,
        relative_lift=lift,
        log_ratio_se=log_se,
        relative_lift_ci=lift_ci,
        design_effect=design_effect,
        alpha=alpha,
        critical_value=float(critical_value),
        reliable=not warnings,
        warnings=warnings,
    )


def compare_sessions_as_independent(
    control: RatioEstimate,
    treatment: RatioEstimate,
    *,
    alpha: float = 0.05,
    critical_value: float | None = None,
) -> ProportionComparison:
    """WRONG when people are assigned: a two-proportion test that counts every session.

    Only for showing how much the delta method matters. In the returned object the
    `*_users` fields hold numbers of SESSIONS.
    """
    return compare_proportions(
        control_conversions=control.total_converting_sessions,
        control_users=control.total_sessions,
        treatment_conversions=treatment.total_converting_sessions,
        treatment_users=treatment.total_sessions,
        alpha=alpha,
        critical_value=critical_value,
    )


def _count_array(name: str, values: ArrayLike) -> np.ndarray:
    """`values` as a 1-D float array of non-negative whole numbers, or ValueError."""
    array = np.asarray(values)
    if array.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional, got shape {array.shape}")
    if array.size == 0:
        raise ValueError(f"{name} is empty")
    if array.dtype.kind not in "iu":  # floats, booleans and missing values are not counts
        raise ValueError(f"{name} must have an integer type, got {array.dtype}")
    if array.min() < 0:
        raise ValueError(f"{name} must not be negative")
    return array.astype(np.float64)


def _check_same_length(**arrays: np.ndarray) -> None:
    lengths = {name: array.size for name, array in arrays.items()}
    if len(set(lengths.values())) > 1:
        raise ValueError(f"inputs must have the same length, got {lengths}")


def _estimate(s: np.ndarray, x: np.ndarray, w: np.ndarray, alpha: float) -> RatioEstimate:
    """Shared core: `w[j]` people each have `s[j]` sessions, `x[j]` of them with a purchase."""
    alpha = check_open_unit("alpha", alpha)
    if s.min() < 1:
        raise ValueError(
            "every person needs at least 1 session; remove people without sessions first"
        )
    if np.any(x > s):
        raise ValueError("converting_sessions must not exceed sessions")
    n = float(w.sum())
    if n == 0:
        raise ValueError("there are no users: every entry of users is 0")

    total_s = float(w @ s)
    total_x = float(w @ x)
    ratio = total_x / total_s
    session_se = math.sqrt(ratio * (1 - ratio) / total_s)

    se = ci = design_effect = None
    if n > 1:
        # d_i * total_s = x_i * total_s - total_x * s_i is a whole number, held exactly by a
        # float, so people who all share one rate give a variance of exactly 0.
        scaled = x * total_s - total_x * s
        sum_squared_residuals = float(w @ scaled**2) / total_s**2
        # Var_hat(d) / (n * sbar^2), with sbar = total_s / n.
        se = math.sqrt(n / (n - 1) * sum_squared_residuals) / total_s
        if session_se > 0:
            design_effect = (se / session_se) ** 2
        if se > 0:
            ci = _interval(ratio, float(norm.isf(alpha / 2)) * se)

    users_with_conversion = int(w[x > 0].sum())
    users_with_non_conversion = int(w[x < s].sum())
    warnings = []
    if n == 1:
        warnings.append("single_user")
    if se == 0:
        warnings.append("no_variation")
    if min(users_with_conversion, users_with_non_conversion) < MIN_CELL_COUNT:
        warnings.append("small_cell_count")

    return RatioEstimate(
        ratio=ratio,
        standard_error=se,
        ci=ci,
        n_users=int(n),
        total_sessions=int(total_s),
        total_converting_sessions=int(total_x),
        users_with_conversion=users_with_conversion,
        users_with_non_conversion=users_with_non_conversion,
        session_level_standard_error=session_se,
        design_effect=design_effect,
        alpha=alpha,
        reliable=not warnings,
        warnings=tuple(warnings),
    )


def _interval(center: float, half_width: float) -> tuple[float, float]:
    return (center - half_width, center + half_width)
