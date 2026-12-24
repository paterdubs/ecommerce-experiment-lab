"""Sample size, detectable effect and power for comparing two conversion rates.

Notation: baseline (control) rate p_c, treatment rate p_t = p_c + delta, control n_c,
treatment n_t = k n_c with k = treatment_share / (1 - treatment_share).

    n_c = (z_{1-alpha/2} + z_{power})^2 / delta^2 * [ p_c (1 - p_c) + p_t (1 - p_t) / k ]

It follows from asking the unpooled z test of `proportions` to reject with probability
`power`: |delta| = (z_{1-alpha/2} + z_{power}) * SE, with
SE^2 = p_c (1 - p_c) / n_c + p_t (1 - p_t) / n_t.

The same equation solved for another unknown gives the two inverses:
  power                    = P(Z > z_{1-alpha/2} - |delta| / SE)
  minimum detectable delta = the root of |delta| - (z_{1-alpha/2} + z_{power}) SE(delta),
                             solved numerically because p_t also appears inside SE.

"Power" here is the chance of a significant result in the direction of the true effect. The
chance of a significant result in the wrong direction is left out (negligible at usual
power; at delta = 0 the value is alpha / 2).

Why other calculators give slightly different numbers: some use a pooled variance under
the null hypothesis (statsmodels `samplesize_proportions_2indep_onetail`), others Cohen's h,
an arcsine transformation (statsmodels `NormalIndPower`).

`sequential_inflation` multiplies the sample size of a design that may stop early: the
maximum sample such a design needs to keep the same power. It is computed elsewhere; 1
means one look at the end. The inverses divide the sample by it.

Assumptions: random assignment, one observation per person, independent people, groups
large enough for the normal approximation, and a baseline rate that stays the same during
the experiment. The minimum detectable effect is a business choice made before the test,
not the effect observed afterwards.

Duration = total people / eligible people per day, rounded up to whole weeks so that every
day of the week is represented equally.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.optimize import brentq
from scipy.stats import norm

from explab.stats.proportions import check_count, check_open_unit

# Keeps a value that is a whole number up to rounding error from being rounded up by one.
_CEIL_SLACK = 1e-9


@dataclass(frozen=True)
class SampleSize:
    baseline_rate: float
    treatment_rate: float
    absolute_mde: float  # treatment_rate - baseline_rate (0.01 = 1 percentage point)
    relative_mde: float  # absolute_mde / baseline_rate (0.10 = 10% of the baseline)
    alpha: float
    power: float
    treatment_share: float
    sequential_inflation: float
    exact_control_users: float  # formula value before rounding up
    control_users: int
    treatment_users: int
    total_users: int
    duration_weeks: int | None  # None when users_per_day is not given
    duration_days: int | None  # 7 * duration_weeks


@dataclass(frozen=True)
class MinimumDetectableEffect:
    """The three effect fields are None when no rate in (0, 1) is detectable."""

    baseline_rate: float
    control_users: int
    treatment_users: int
    alpha: float
    power: float
    treatment_rate: float | None
    absolute_mde: float | None  # negative for direction="decrease"
    relative_mde: float | None


@dataclass(frozen=True)
class AchievedPower:
    baseline_rate: float
    treatment_rate: float
    absolute_mde: float
    relative_mde: float
    control_users: int
    treatment_users: int
    alpha: float
    standard_error: float  # of the difference, after dividing the sample by the inflation
    power: float


def _ceil(value: float) -> int:
    return math.ceil(value * (1 - _CEIL_SLACK))


def _effect(
    baseline_rate: float, relative_mde: float | None, absolute_mde: float | None
) -> tuple[float, float, float]:
    """(treatment rate, absolute effect, relative effect) from exactly one of the two."""
    if (relative_mde is None) == (absolute_mde is None):
        raise ValueError(
            "give exactly one of relative_mde and absolute_mde, got "
            f"relative_mde={relative_mde!r}, absolute_mde={absolute_mde!r}"
        )
    if relative_mde is not None:
        name, given = "relative_mde", relative_mde
        delta = baseline_rate * relative_mde
    else:
        name, given = "absolute_mde", absolute_mde
        delta = absolute_mde
    treatment_rate = baseline_rate + delta
    if delta == 0 or not 0 < treatment_rate < 1:
        raise ValueError(
            f"{name} must be non-zero and keep the treatment rate strictly between 0 and 1, "
            f"got {given!r} with baseline_rate={baseline_rate!r}"
        )
    return treatment_rate, delta, delta / baseline_rate


def _check_inflation(value: float) -> float:
    if not (math.isfinite(value) and value >= 1):
        raise ValueError(f"sequential_inflation must be a number >= 1, got {value!r}")
    return float(value)


def _check_alpha_power(alpha: float, power: float) -> None:
    check_open_unit("alpha", alpha)
    if not alpha < power < 1:
        raise ValueError(f"power must be above alpha={alpha!r} and below 1, got {power!r}")


def _standard_error(p_c: float, p_t: float, n_c: float, n_t: float) -> float:
    return math.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)


def sample_size(
    *,
    baseline_rate: float,
    relative_mde: float | None = None,
    absolute_mde: float | None = None,
    alpha: float = 0.05,
    power: float = 0.8,
    treatment_share: float = 0.5,
    users_per_day: float | None = None,
    sequential_inflation: float = 1.0,
) -> SampleSize:
    """People needed to detect the effect; a negative effect means a decrease."""
    baseline_rate = check_open_unit("baseline_rate", baseline_rate)
    treatment_rate, delta, relative = _effect(baseline_rate, relative_mde, absolute_mde)
    _check_alpha_power(alpha, power)
    share = check_open_unit("treatment_share", treatment_share)
    inflation = _check_inflation(sequential_inflation)
    if users_per_day is not None and not (math.isfinite(users_per_day) and users_per_day > 0):
        raise ValueError(f"users_per_day must be a positive number, got {users_per_day!r}")

    ratio = share / (1 - share)
    z_sum = norm.isf(alpha / 2) + norm.isf(1 - power)
    variance = baseline_rate * (1 - baseline_rate) + treatment_rate * (1 - treatment_rate) / ratio
    exact = float(inflation * z_sum**2 * variance / delta**2)
    control_users = _ceil(exact)
    treatment_users = _ceil(ratio * exact)
    total = control_users + treatment_users

    weeks = None
    if users_per_day is not None:
        weeks = _ceil(total / users_per_day / 7)

    return SampleSize(
        baseline_rate=baseline_rate,
        treatment_rate=treatment_rate,
        absolute_mde=delta,
        relative_mde=relative,
        alpha=alpha,
        power=power,
        treatment_share=share,
        sequential_inflation=inflation,
        exact_control_users=exact,
        control_users=control_users,
        treatment_users=treatment_users,
        total_users=total,
        duration_weeks=weeks,
        duration_days=None if weeks is None else 7 * weeks,
    )


def minimum_detectable_effect(
    *,
    baseline_rate: float,
    control_users: int,
    treatment_users: int,
    alpha: float = 0.05,
    power: float = 0.8,
    direction: str = "increase",
    sequential_inflation: float = 1.0,
) -> MinimumDetectableEffect:
    """Smallest increase (or decrease) detectable with these group sizes."""
    p_c = check_open_unit("baseline_rate", baseline_rate)
    n_c = check_count("control_users", control_users, minimum=1)
    n_t = check_count("treatment_users", treatment_users, minimum=1)
    _check_alpha_power(alpha, power)
    if direction not in ("increase", "decrease"):
        raise ValueError(f"direction must be 'increase' or 'decrease', got {direction!r}")
    inflation = _check_inflation(sequential_inflation)

    sign = 1 if direction == "increase" else -1
    limit = 1 - p_c if sign > 0 else p_c  # the treatment rate reaches 1 or 0 here
    z_sum = float(norm.isf(alpha / 2) + norm.isf(1 - power))

    def shortfall(size: float) -> float:
        p_t = min(max(p_c + sign * size, 0.0), 1.0)
        return size - z_sum * _standard_error(p_c, p_t, n_c / inflation, n_t / inflation)

    # shortfall starts below 0 and is convex in `size` (SE is concave), so it crosses zero
    # at most once: there is a root in (0, limit) exactly when it is positive at the limit.
    delta = treatment_rate = relative = None
    if shortfall(limit) > 0:
        size = brentq(shortfall, 0.0, limit, xtol=1e-15, rtol=1e-14)
        delta = sign * size
        treatment_rate = p_c + delta
        relative = delta / p_c

    return MinimumDetectableEffect(
        baseline_rate=p_c,
        control_users=n_c,
        treatment_users=n_t,
        alpha=alpha,
        power=power,
        treatment_rate=treatment_rate,
        absolute_mde=delta,
        relative_mde=relative,
    )


def achieved_power(
    *,
    baseline_rate: float,
    control_users: int,
    treatment_users: int,
    relative_mde: float | None = None,
    absolute_mde: float | None = None,
    alpha: float = 0.05,
    sequential_inflation: float = 1.0,
) -> AchievedPower:
    """Power of a test with these group sizes if the true effect is the one given."""
    p_c = check_open_unit("baseline_rate", baseline_rate)
    treatment_rate, delta, relative = _effect(p_c, relative_mde, absolute_mde)
    n_c = check_count("control_users", control_users, minimum=1)
    n_t = check_count("treatment_users", treatment_users, minimum=1)
    check_open_unit("alpha", alpha)
    inflation = _check_inflation(sequential_inflation)

    se = _standard_error(p_c, treatment_rate, n_c / inflation, n_t / inflation)
    power = float(norm.sf(norm.isf(alpha / 2) - abs(delta) / se))
    return AchievedPower(
        baseline_rate=p_c,
        treatment_rate=treatment_rate,
        absolute_mde=delta,
        relative_mde=relative,
        control_users=n_c,
        treatment_users=n_t,
        alpha=alpha,
        standard_error=se,
        power=power,
    )
