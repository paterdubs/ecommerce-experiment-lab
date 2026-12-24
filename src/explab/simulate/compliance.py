"""Randomised experiment with one-sided non-compliance and a known ITT and CACE.

Model
-----
Each person has k independent N(0, 1) features F and an index X = w.F / |w| (also N(0, 1)).

* would-see indicator  S ~ Bernoulli(q(X)),  q(x) = expit(a + exposure_slope * x),
  where the intercept a is solved so that E[q(X)] = exposure_rate
* assignment           T ~ Bernoulli(treatment_share), independent of (F, S)
* exposure             E = T and S        (nobody in control sees the ad)
* outcome              Y ~ Bernoulli(p0(X) + effect * E)
  p0(x) = low + (high - low) * expit(baseline_slope * (x - baseline_midpoint))

X drives both S and p0, so exposed people would have had a higher outcome without the ad.

Answers (integrals over X ~ N(0, 1); pi = exposure_rate, f = treatment_share)
---------------------------------------------------------------------------
    control mean    mu_C = E[p0]
    ITT                  = effect * pi
    CACE                 = ITT / pi = effect          (the same effect for every complier)
    exposed mean    mu_E = E[q * p0] / pi + effect
    unexposed mean  mu_U = [f * E[(1 - q) * p0] + (1 - f) * E[p0]] / [f * (1 - pi) + 1 - f]
    naive difference     = mu_E - mu_U

"Unexposed" means everybody who did not see the ad, control group included.
Assumptions built in: random assignment, the exclusion restriction, no exposure in control.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq
from scipy.special import expit

from explab.simulate._common import (
    Seed,
    check_count,
    check_open_share,
    check_outcome_range,
    make_rng,
    normal_grid,
)


@dataclass(frozen=True, eq=False)
class ComplianceTruth:
    """Population answers, computed from the parameters only (never from the sample)."""

    exposure_rate: float
    itt: float
    cace: float
    relative_lift: float  # ITT / control mean; nan if the control mean is 0
    naive_difference: float  # exposed minus everybody unexposed (control included)
    mean_control: float
    mean_treatment: float
    mean_exposed: float
    mean_unexposed: float
    complier_baseline: float  # what exposed people would have done without the ad
    feature_mean_exposed: np.ndarray  # shape (k,)
    feature_mean_unexposed_treated: np.ndarray  # shape (k,); nan if exposure_rate is 1


@dataclass(frozen=True, eq=False)
class ComplianceData:
    treatment: np.ndarray  # bool, shape (n,)
    exposure: np.ndarray  # bool, shape (n,)
    features: np.ndarray  # float64, shape (n, k)
    outcome: np.ndarray  # bool, shape (n,)
    truth: ComplianceTruth


def simulate_compliance(
    n: int,
    *,
    seed: Seed,
    treatment_share: float = 0.5,
    exposure_rate: float = 0.04,
    effect: float = 0.10,
    feature_weights: Sequence[float] = (0.8, 0.6, 0.0),
    exposure_slope: float = 1.5,
    baseline_low: float = 0.02,
    baseline_high: float = 0.40,
    baseline_midpoint: float = 2.0,
    baseline_slope: float = 2.0,
) -> ComplianceData:
    """Draw `n` people from the model in the module docstring.

    `effect` is the change in outcome probability caused by seeing the ad (a proportion,
    so 0.10 means 10 percentage points). A feature with weight 0 is pure noise.
    """
    check_count("n", n)
    check_open_share("treatment_share", treatment_share)
    if not 0.0 < exposure_rate <= 1.0:
        raise ValueError(f"exposure_rate must lie in (0, 1], got {exposure_rate!r}")
    check_outcome_range(baseline_low, baseline_high, effect)
    weights = np.asarray(feature_weights, dtype=float)
    if weights.ndim != 1 or not np.isfinite(weights).all() or not np.any(weights):
        raise ValueError("feature_weights must be a 1-d sequence with at least one non-zero value")
    direction = weights / np.linalg.norm(weights)
    intercept = _solve_intercept(exposure_rate, exposure_slope)

    def see_probability(x: np.ndarray) -> np.ndarray:
        return expit(intercept + exposure_slope * x)

    def baseline(x: np.ndarray) -> np.ndarray:
        rise = expit(baseline_slope * (x - baseline_midpoint))
        return baseline_low + (baseline_high - baseline_low) * rise

    truth = _truth(see_probability, baseline, direction, exposure_rate, treatment_share, effect)

    rng = make_rng(seed)
    features = rng.standard_normal((n, direction.size))
    index = features @ direction
    would_see = rng.random(n) < see_probability(index)
    treatment = rng.random(n) < treatment_share
    exposure = treatment & would_see
    outcome = rng.random(n) < baseline(index) + effect * exposure
    return ComplianceData(treatment, exposure, features, outcome, truth)


def _solve_intercept(exposure_rate: float, slope: float) -> float:
    """Find a with E[expit(a + slope * X)] = exposure_rate."""
    if exposure_rate == 1.0:
        return np.inf
    x, w = normal_grid()
    reach = 50.0 + 10.0 * abs(slope)
    return brentq(lambda a: w @ expit(a + slope * x) - exposure_rate, -reach, reach, xtol=1e-13)


def _truth(
    see_probability: Callable[[np.ndarray], np.ndarray],
    baseline: Callable[[np.ndarray], np.ndarray],
    direction: np.ndarray,
    exposure_rate: float,
    share: float,
    effect: float,
) -> ComplianceTruth:
    x, w = normal_grid()
    q = see_probability(x)
    p0 = baseline(x)
    pi = exposure_rate

    mean_control = w @ p0
    complier_baseline = w @ (q * p0) / (w @ q)
    mean_exposed = complier_baseline + effect

    # "Unexposed" mixes the never-exposed part of treatment with the whole control group.
    treated_unexposed_mass = share * (w @ (1 - q))
    control_mass = 1 - share
    unexposed_outcome = share * (w @ ((1 - q) * p0)) + control_mass * mean_control
    mean_unexposed = unexposed_outcome / (treated_unexposed_mass + control_mass)

    index_mean_exposed = w @ (x * q) / (w @ q)
    # With full exposure there are no unexposed treated people to average over.
    index_mean_unexposed = w @ (x * (1 - q)) / (w @ (1 - q)) if pi < 1.0 else np.nan

    itt = effect * pi
    return ComplianceTruth(
        exposure_rate=pi,
        itt=itt,
        cace=effect,
        relative_lift=float(itt / mean_control) if mean_control > 0 else np.nan,
        naive_difference=float(mean_exposed - mean_unexposed),
        mean_control=float(mean_control),
        mean_treatment=float(mean_control + itt),
        mean_exposed=float(mean_exposed),
        mean_unexposed=float(mean_unexposed),
        complier_baseline=float(complier_baseline),
        feature_mean_exposed=direction * index_mean_exposed,
        feature_mean_unexposed_treated=direction * index_mean_unexposed,
    )
