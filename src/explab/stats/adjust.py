"""Variance reduction with features measured before assignment: CUPED and Lin's regression.

Notation: T / C are the assigned groups, y the outcome, x the feature(s), n = n_T + n_C.
For a group g: mean (xbar_g, ybar_g) and sample covariance S_g (divisor n_g - 1).
d_y = ybar_T - ybar_C and d_x = xbar_T - xbar_C.

Why the features must be measured before assignment. Random assignment then gives E[d_x] = 0,
so subtracting a multiple of d_x removes noise and no effect. Anything that happens after
assignment (exposure, visit, conversion) can be moved by the treatment; adjusting for it
subtracts part of the effect or compares different kinds of people. The code rejects the known
post-assignment column names; for every other column it has to trust the caller.

1. CUPED with one feature (Deng et al., 2013, WSDM)
---------------------------------------------------
    theta = [(n_T - 1) S_T,xy + (n_C - 1) S_C,xy] / [(n_T - 1) S_T,xx + (n_C - 1) S_C,xx]
    estimate = d_y - theta d_x
    SE^2 = sum over g of (S_g,yy - 2 theta S_g,xy + theta^2 S_g,xx) / n_g

theta is the slope inside the groups (each group centred on its own mean), so a treatment
effect does not leak into it. It is the coefficient of x in y ~ 1 + T + x. SE is the HC2
standard error of y - theta x on T, with theta treated as fixed: its error is multiplied by
d_x, both of order 1 / sqrt(n), and is negligible in large samples.

2. Regression with interaction (Lin, 2013, Annals of Applied Statistics 7)
--------------------------------------------------------------------------
Fit y on x separately in each group (slopes b_g = S_g,xx^-1 S_g,xy) and predict both groups at
the mean xbar of all n people:

    mu_g = ybar_g - b_g' (xbar_g - xbar),        estimate = mu_T - mu_C

which is the coefficient of T in OLS of y on T, (x - xbar) and T * (x - xbar).

Standard error. Two sources of noise are added:

    V_fixed = sum over g of s2_g [1 / n_g + (xbar - xbar_g)' ((n_g - 1) S_g,xx)^-1 (xbar - xbar_g)]
    V_mean  = (b_T - b_C)' S_xx (b_T - b_C) / n
    SE = sqrt(V_fixed + V_mean)

s2_g is the residual sum of squares over n_g - 1 - k. V_fixed treats xbar as a known constant.
V_mean is needed because xbar is itself an estimate of the population mean, and when the two
slopes differ the effect depends on where it is evaluated. `standard_error` includes both;
`standard_error_fixed_mean` is sqrt(V_fixed) only.

What is assumed about the residual variance. V_fixed uses one residual variance per group, as
classical OLS does inside that group. Robust (HC) errors need fourth moments, which `Moments`
does not hold, so the two are NOT identical in a finite sample. Under random assignment
xbar_g - xbar tends to 0, the estimate is then essentially the group mean of the residuals, and
the variance of that mean is Var(residual) / n_g whether or not the variance changes with x. So
V_fixed and HC agree in large random experiments. If the groups are NOT balanced on x, xbar is
far from xbar_g, this argument fails and V_fixed can differ a lot from a robust error.

3. Degenerate features
----------------------
A feature is used only if, in BOTH groups, it varies and is not (numerically) a linear
combination of the features already kept: the share of its variance left unexplained must
exceed `COLLINEARITY_TOLERANCE`. Without this a slope cannot be estimated in one group. The
others are listed in `features_dropped`. Order matters for which of two copies is kept, not
for the estimate. The test is relative, so it does not depend on the units of a feature.

4. Variance reduction
---------------------
    variance_reduction = 1 - SE^2 / SE_unadjusted^2        (negative if adjusting added noise)

A large move from the unadjusted to the adjusted estimate is a sign that the groups are not
balanced; adjustment does not make such a comparison causal.

Assumptions: random assignment, independent people, features fixed before assignment, groups
large compared with the number of features. None of this can be checked here.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from explab.stats.iv import IttResult, intention_to_treat, interval, outcome_index
from explab.stats.moments import Moments

COLLINEARITY_TOLERANCE = 1e-8
# Columns that are decided or measured after a person has been assigned.
POST_ASSIGNMENT_COLUMNS = frozenset({"treatment", "exposure", "visit", "conversion"})


@dataclass(frozen=True)
class AdjustedEffect:
    """Treatment minus control after adjustment; coefficients follow `features_used`."""

    method: str  # "cuped" or "lin"
    outcome: str
    n_treatment: int
    n_control: int
    estimate: float
    standard_error: float | None
    standard_error_fixed_mean: float | None  # Lin only
    ci: tuple[float, float] | None
    unadjusted: IttResult
    variance_reduction: float | None
    features_used: tuple[str, ...]
    features_dropped: tuple[str, ...]
    coefficients_treatment: tuple[float, ...]
    coefficients_control: tuple[float, ...]
    alpha: float
    reliable: bool
    warnings: tuple[str, ...]


def _check_features(features: Sequence[str], outcome: str) -> tuple[str, ...]:
    features = tuple(features)
    if len(set(features)) != len(features):
        raise ValueError(f"features must not repeat, got {features}")
    after = [name for name in features if name in POST_ASSIGNMENT_COLUMNS or name == outcome]
    if after:
        raise ValueError(f"features must be measured before assignment, got {after}")
    return features


def _variance_reduction(standard_error: float | None, unadjusted: IttResult) -> float | None:
    if standard_error is None or unadjusted.standard_error is None:
        return None
    return 1.0 - (standard_error / unadjusted.standard_error) ** 2


def cuped(
    treatment: Moments,
    control: Moments,
    outcome: str,
    covariate: str,
    *,
    alpha: float = 0.05,
) -> AdjustedEffect:
    """CUPED with one pre-assignment covariate (module docstring, section 1)."""
    _check_features((covariate,), outcome)
    unadjusted = intention_to_treat(treatment, control, outcome, alpha=alpha)
    outcome_index((treatment, control), covariate)
    groups = (treatment.select((covariate, outcome)), control.select((covariate, outcome)))

    warnings = list(unadjusted.warnings)
    enough = all(group.n >= 2 for group in groups)
    covs = []
    within_xx = within_xy = 0.0
    if enough:
        covs = [group.cov() for group in groups]
        for group, cov in zip(groups, covs, strict=True):
            within_xx += (group.n - 1) * float(cov[0, 0])
            within_xy += (group.n - 1) * float(cov[0, 1])

    theta = 0.0
    used: tuple[str, ...] = ()
    dropped: tuple[str, ...] = (covariate,)
    if within_xx > 0:
        theta = float(within_xy / within_xx)
        used, dropped = (covariate,), ()
    elif enough:
        warnings.append("constant_covariate")

    mean_t, mean_c = groups[0].mean(), groups[1].mean()
    estimate = unadjusted.estimate - theta * float(mean_t[0] - mean_c[0])

    standard_error = ci = None
    if enough:
        variance = 0.0
        for group, cov in zip(groups, covs, strict=True):
            residual = cov[1, 1] - 2 * theta * cov[0, 1] + theta**2 * cov[0, 0]
            variance += max(float(residual), 0.0) / group.n
        if variance > 0:
            standard_error = math.sqrt(variance)
            ci = interval(estimate, standard_error, unadjusted.alpha)
        elif "no_variation" not in warnings:
            warnings.append("no_variation")

    return AdjustedEffect(
        method="cuped",
        outcome=outcome,
        n_treatment=treatment.n,
        n_control=control.n,
        estimate=estimate,
        standard_error=standard_error,
        standard_error_fixed_mean=None,
        ci=ci,
        unadjusted=unadjusted,
        variance_reduction=_variance_reduction(standard_error, unadjusted),
        features_used=used,
        features_dropped=dropped,
        coefficients_treatment=(theta,) if used else (),
        coefficients_control=(theta,) if used else (),
        alpha=unadjusted.alpha,
        reliable=not warnings,
        warnings=tuple(warnings),
    )


def _adds_information(cov: np.ndarray, kept: list[int], j: int) -> bool:
    """Does column j vary beyond what the kept columns already explain?"""
    if cov[j, j] <= 0:
        return False
    if not kept:
        return True
    # Work with correlations so that the units of the features do not matter.
    scale = np.sqrt(np.diag(cov)[kept])
    between_kept = cov[np.ix_(kept, kept)] / np.outer(scale, scale)
    with_j = cov[kept, j] / (scale * math.sqrt(cov[j, j]))
    unexplained = 1.0 - with_j @ np.linalg.solve(between_kept, with_j)
    return bool(unexplained > COLLINEARITY_TOLERANCE)


def _identified_columns(covs: Sequence[np.ndarray], count: int) -> list[int]:
    """Columns (of the first `count`) whose slope can be estimated in every group."""
    kept: list[int] = []
    for j in range(count):
        if all(_adds_information(cov, kept, j) for cov in covs):
            kept.append(j)
    return kept


@dataclass(frozen=True, eq=False)
class _ArmFit:
    slopes: np.ndarray
    adjusted_mean: float
    variance_fixed_mean: float | None  # None without residual degrees of freedom


def _fit_arm(group: Moments, cov: np.ndarray, kept: list[int], overall_x: np.ndarray) -> _ArmFit:
    """OLS of the outcome (last column) on the kept features, predicted at `overall_x`."""
    k = len(kept)
    s_xx = cov[np.ix_(kept, kept)]
    s_xy = cov[kept, -1]
    scale = np.sqrt(np.diag(s_xx))
    correlation = s_xx / np.outer(scale, scale)
    slopes = np.linalg.solve(correlation, s_xy / scale) / scale

    mean = group.mean()
    gap = overall_x - mean[kept]
    adjusted_mean = float(mean[-1] + slopes @ gap)

    variance = None
    residual_df = group.n - 1 - k
    if residual_df > 0:
        rss = max(float((group.n - 1) * (cov[-1, -1] - slopes @ s_xy)), 0.0)
        standardised_gap = gap / scale
        leverage = standardised_gap @ np.linalg.solve(correlation, standardised_gap)
        variance = rss / residual_df * (1 / group.n + float(leverage) / (group.n - 1))
    return _ArmFit(slopes, adjusted_mean, variance)


def lin_regression(
    treatment: Moments,
    control: Moments,
    outcome: str,
    features: Sequence[str],
    *,
    alpha: float = 0.05,
) -> AdjustedEffect:
    """Fully interacted regression adjustment (module docstring, sections 2 and 3)."""
    features = _check_features(features, outcome)
    unadjusted = intention_to_treat(treatment, control, outcome, alpha=alpha)
    for name in features:
        outcome_index((treatment, control), name)
    if treatment.n < 2 or control.n < 2:
        raise ValueError("a regression needs at least two people in each group")

    columns = (*features, outcome)
    groups = (treatment.select(columns), control.select(columns))
    covs = [group.cov() for group in groups]
    kept = _identified_columns(covs, len(features))
    everybody = groups[0] + groups[1]
    overall_x = everybody.mean()[kept]
    fit_t, fit_c = (
        _fit_arm(group, cov, kept, overall_x) for group, cov in zip(groups, covs, strict=True)
    )

    warnings = list(unadjusted.warnings)
    used = tuple(features[j] for j in kept)
    dropped = tuple(name for name in features if name not in used)
    if dropped:
        warnings.append("features_dropped")

    estimate = fit_t.adjusted_mean - fit_c.adjusted_mean
    standard_error = standard_error_fixed = ci = None
    if fit_t.variance_fixed_mean is None or fit_c.variance_fixed_mean is None:
        warnings.append("too_few_people")
    else:
        variance_fixed = fit_t.variance_fixed_mean + fit_c.variance_fixed_mean
        slope_gap = fit_t.slopes - fit_c.slopes
        s_xx = everybody.cov()[np.ix_(kept, kept)]
        variance_mean = float(slope_gap @ s_xx @ slope_gap) / everybody.n
        total = variance_fixed + variance_mean
        if total > 0:
            standard_error = math.sqrt(total)
            standard_error_fixed = math.sqrt(variance_fixed)
            ci = interval(estimate, standard_error, unadjusted.alpha)
        elif "no_variation" not in warnings:
            warnings.append("no_variation")

    return AdjustedEffect(
        method="lin",
        outcome=outcome,
        n_treatment=treatment.n,
        n_control=control.n,
        estimate=estimate,
        standard_error=standard_error,
        standard_error_fixed_mean=standard_error_fixed,
        ci=ci,
        unadjusted=unadjusted,
        variance_reduction=_variance_reduction(standard_error, unadjusted),
        features_used=used,
        features_dropped=dropped,
        coefficients_treatment=tuple(float(value) for value in fit_t.slopes),
        coefficients_control=tuple(float(value) for value in fit_c.slopes),
        alpha=unadjusted.alpha,
        reliable=not warnings,
        warnings=tuple(warnings),
    )
