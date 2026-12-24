"""Four worlds for testing the "are control-group people missing?" diagnosis.

Source population
-----------------
    S ~ Bernoulli(r)                would this person see the ad if assigned to treatment?
    F = Z + S * shift,  Z ~ N(0, I) features; a zero in `shift` = unrelated to exposure
    p(F) = low + (high - low) * expit(intercept + b.F)        outcome without the ad
    Y ~ Bernoulli(p(F) + effect * T * S)

Scenarios (what happens between randomisation and the published table)
---------------------------------------------------------------------
CORRECT            nothing.
MISSING_EXPOSED    a fraction m of the would-be-exposed people is missing from control. The
                   assignment share is rebuilt afterwards, so the sample ratio looks perfect.
LABEL_SAMPLED      in both arms, everybody with Y = 1 is kept and people with Y = 0 are kept
                   with probability `keep_negative`; the share is again rebuilt per arm.
RARE_EXPOSURE      like CORRECT but r is so small that the data cannot tell the cases apart.

In every scenario the published table has treatment ~ Bernoulli(treatment_share), and each
arm is drawn from its own post-selection distribution.

The diagnosis quantity
----------------------
With E/U = exposed/unexposed inside treatment, C = control, pi = P(S = 1 | T, published):

    lambda_j = (1 - pi) * (mu_C,j - mu_U,j) / (pi * (mu_E,j - mu_C,j))

which is the large-sample value of n_U (xbar_C - xbar_U) / (n_E (xbar_E - xbar_C)).

* CORRECT, RARE_EXPOSURE: C has the same mix as treatment, so lambda_j = 1 for all j.
* MISSING_EXPOSED: the exposed share of control is r' = r (1 - m) / (1 - r m). Since
  r' / (1 - r') = (1 - m) r / (1 - r), lambda_j = 1 - m for all j (m = 1 gives 0).
* LABEL_SAMPLED: there is no single lambda. Selection on Y changes feature means
  differently in the two arms once the ad changes Y, so lambda_j differs between features
  (and equals 1 when effect = 0). `truth.lambda_by_feature` holds the exact values.
  Caution: with the default parameters the features that disagree carry very little signal,
  so a precision-weighted estimate settles near 0.70 and a test for "one common lambda" has
  almost no power at 200,000 people per arm. What separates this case there is that the
  pooled value is neither 0 nor 1; with milder sampling or a smaller effect it approaches 1.

How the group means are computed
--------------------------------
Let V = b.F. Given S, V ~ N(S * b.shift, |b|^2) and
E[F_j | V] = S * shift_j + b_j / |b|^2 * (V - E[V | S]). A person is kept with probability
k(Y), with k(0) = keep_negative and k(1) = 1 (both 1 outside LABEL_SAMPLED). Hence, with
V = E[V | S] + |b| Z and p = p(V) + effect * T * S:

    P(kept | S)          = E[k0 + (1 - k0) p]
    E[F_j ; kept | S]    = S * shift_j * P(kept | S) + (b_j / |b|) * (1 - k0) * E[Z p]
    P(Y = 1, kept | S)   = E[p]

so every answer is a one-dimensional integral over Z.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from scipy.special import expit

from explab.simulate._common import (
    Seed,
    check_count,
    check_open_share,
    check_outcome_range,
    make_rng,
    normal_grid,
)

DEFAULT_EXPOSURE_SHIFTS = (0.8, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05, 0.0, 0.0, 0.0, 0.0)
DEFAULT_OUTCOME_WEIGHTS = (0.5, 0.3, 0.0, 0.3, 0.0, 0.2, 0.0, 0.0, 0.6, 0.4, 0.0, 0.0)
DEFAULT_EXPOSURE_RATE = 0.03
RARE_EXPOSURE_RATE = 0.0005
DEFAULT_KEEP_NEGATIVE = 0.1

# Candidates drawn at a time; keeps temporary memory small for million-row samples.
_CHUNK = 250_000


class Scenario(StrEnum):
    CORRECT = "correct"
    MISSING_EXPOSED = "missing_exposed"
    LABEL_SAMPLED = "label_sampled"
    RARE_EXPOSURE = "rare_exposure"


@dataclass(frozen=True, eq=False)
class DiagnosisTruth:
    """Large-sample values of what an analyst can compute from the published table."""

    scenario: Scenario
    true_lambda: float | None  # None for LABEL_SAMPLED: no single value exists
    identifiable: bool  # False for RARE_EXPOSURE (too little signal in realistic samples)
    lambda_by_feature: np.ndarray  # nan where a feature carries no information
    exposure_rate: float  # pi: exposed share of the published treatment arm
    feature_mean_exposed: np.ndarray
    feature_mean_unexposed_treated: np.ndarray
    feature_mean_control: np.ndarray
    mean_exposed: float
    mean_unexposed_treated: float
    mean_control: float
    itt: float  # treatment minus control in the published table
    cace: float  # itt / pi
    naive_difference: float  # exposed minus everybody unexposed (control included)
    effect: float  # causal effect of seeing the ad, as built into the generator


@dataclass(frozen=True, eq=False)
class DiagnosisData:
    treatment: np.ndarray  # bool, shape (n,)
    exposure: np.ndarray  # bool, shape (n,)
    # float32, shape (n, k), column-major. Average with dtype=np.float64.
    features: np.ndarray
    outcome: np.ndarray  # bool, shape (n,)
    truth: DiagnosisTruth


@dataclass(frozen=True, eq=False)
class _World:
    """All parameters after validation."""

    share: float
    rate: float
    effect: float
    missing: float
    keep_negative: float
    shifts: np.ndarray
    weights: np.ndarray
    low: float
    high: float
    intercept: float

    def exposed_share(self, treated: bool) -> float:
        """Share of would-be-exposed people in one arm, before any label sampling."""
        if treated:
            return self.rate
        return self.rate * (1 - self.missing) / (1 - self.rate * self.missing)

    def baseline(self, index: np.ndarray) -> np.ndarray:
        return self.low + (self.high - self.low) * expit(self.intercept + index)


def simulate_diagnosis(
    scenario: Scenario | str,
    n: int,
    *,
    seed: Seed,
    treatment_share: float = 0.85,
    exposure_rate: float | None = None,
    effect: float = 0.10,
    missing_fraction: float | None = None,
    keep_negative: float | None = None,
    exposure_shifts: Sequence[float] = DEFAULT_EXPOSURE_SHIFTS,
    outcome_weights: Sequence[float] = DEFAULT_OUTCOME_WEIGHTS,
    baseline_low: float = 0.02,
    baseline_high: float = 0.60,
    baseline_intercept: float = -3.0,
) -> DiagnosisData:
    """Draw a published table of `n` people under one scenario (see the module docstring).

    `exposure_rate` defaults to 0.03 (0.0005 for RARE_EXPOSURE). `missing_fraction`
    (default 1) applies only to MISSING_EXPOSED and `keep_negative` (default 0.1) only to
    LABEL_SAMPLED.
    """
    scenario = Scenario(scenario)
    check_count("n", n)
    world = _build_world(
        scenario,
        treatment_share,
        exposure_rate,
        effect,
        missing_fraction,
        keep_negative,
        exposure_shifts,
        outcome_weights,
        (baseline_low, baseline_high, baseline_intercept),
    )
    truth = _truth(scenario, world)

    rng = make_rng(seed)
    treatment = rng.random(n) < world.share
    exposure = np.zeros(n, dtype=bool)
    outcome = np.zeros(n, dtype=bool)
    features = np.empty((n, world.shifts.size), dtype=np.float32, order="F")
    for treated in (True, False):
        rows = np.flatnonzero(treatment == treated)
        _fill_arm(rng, world, treated, rows, exposure, features, outcome)
    return DiagnosisData(treatment, exposure, features, outcome, truth)


def _build_world(
    scenario: Scenario,
    share: float,
    rate: float | None,
    effect: float,
    missing: float | None,
    keep_negative: float | None,
    shifts: Sequence[float],
    weights: Sequence[float],
    baseline: tuple[float, float, float],
) -> _World:
    if missing is not None and scenario is not Scenario.MISSING_EXPOSED:
        raise ValueError("missing_fraction only applies to the missing_exposed scenario")
    if keep_negative is not None and scenario is not Scenario.LABEL_SAMPLED:
        raise ValueError("keep_negative only applies to the label_sampled scenario")
    # Outside its own scenario each selection mechanism is switched off.
    if missing is None:
        missing = 1.0 if scenario is Scenario.MISSING_EXPOSED else 0.0
    if keep_negative is None:
        keep_negative = DEFAULT_KEEP_NEGATIVE if scenario is Scenario.LABEL_SAMPLED else 1.0
    if rate is None:
        is_rare = scenario is Scenario.RARE_EXPOSURE
        rate = RARE_EXPOSURE_RATE if is_rare else DEFAULT_EXPOSURE_RATE

    check_open_share("treatment_share", share)
    check_open_share("exposure_rate", rate)
    if not 0.0 <= missing <= 1.0:
        raise ValueError(f"missing_fraction must lie in [0, 1], got {missing!r}")
    if not 0.0 < keep_negative <= 1.0:
        raise ValueError(f"keep_negative must lie in (0, 1], got {keep_negative!r}")
    low, high, intercept = baseline
    check_outcome_range(low, high, effect)

    shifts = np.asarray(shifts, dtype=float)
    weights = np.asarray(weights, dtype=float)
    if shifts.ndim != 1 or shifts.shape != weights.shape or shifts.size == 0:
        raise ValueError("exposure_shifts and outcome_weights must be 1-d and of equal length")
    if not (np.isfinite(shifts).all() and np.isfinite(weights).all()):
        raise ValueError("exposure_shifts and outcome_weights must be finite")
    return _World(
        share, rate, effect, missing, keep_negative, shifts, weights, low, high, intercept
    )


def _fill_arm(
    rng: np.random.Generator,
    world: _World,
    treated: bool,
    rows: np.ndarray,
    exposure: np.ndarray,
    features: np.ndarray,
    outcome: np.ndarray,
) -> None:
    """Draw candidates and keep them until every row of this arm is filled."""
    shifts = world.shifts.astype(np.float32)
    weights = world.weights.astype(np.float32)
    filled = 0
    while filled < rows.size:
        would_see = rng.random(_CHUNK) < world.exposed_share(treated)
        candidates = rng.standard_normal((_CHUNK, shifts.size), dtype=np.float32)
        candidates[would_see] += shifts
        probability = world.baseline(candidates @ weights)
        if treated:
            probability = probability + world.effect * would_see
        y = rng.random(_CHUNK) < probability
        if world.keep_negative < 1.0:
            keep = np.flatnonzero(y | (rng.random(_CHUNK) < world.keep_negative))
        else:
            keep = np.arange(_CHUNK)
        keep = keep[: rows.size - filled]

        target = rows[filled : filled + keep.size]
        features[target] = candidates[keep]
        outcome[target] = y[keep]
        exposure[target] = would_see[keep] & treated
        filled += keep.size


def _group(world: _World, treated: bool, sees: bool) -> tuple[float, np.ndarray, float]:
    """For one arm and one value of S: (P(kept), E[F ; kept], P(Y = 1, kept))."""
    z, w = normal_grid()
    norm = np.linalg.norm(world.weights)
    index_mean = world.weights @ world.shifts if sees else 0.0
    p = world.baseline(index_mean + norm * z) + world.effect * (treated and sees)
    k0 = world.keep_negative

    kept = k0 + (1 - k0) * (w @ p)
    feature_sum = world.shifts * sees * kept
    if norm > 0:
        feature_sum = feature_sum + world.weights / norm * (1 - k0) * (w @ (z * p))
    return float(kept), feature_sum, float(w @ p)


def _truth(scenario: Scenario, world: _World) -> DiagnosisTruth:
    kept_e, features_e, positives_e = _group(world, treated=True, sees=True)
    kept_u, features_u, positives_u = _group(world, treated=True, sees=False)

    # Treatment arm: exposed share after selection.
    mass_e = world.rate * kept_e
    mass_u = (1 - world.rate) * kept_u
    pi = mass_e / (mass_e + mass_u)

    # Control arm: a mixture of would-see and would-not-see people that nobody can split.
    share_c = world.exposed_share(treated=False)
    kept_ce, features_ce, positives_ce = _group(world, treated=False, sees=True)
    kept_cu, features_cu, positives_cu = _group(world, treated=False, sees=False)
    mass_c = share_c * kept_ce + (1 - share_c) * kept_cu

    mu_e = features_e / kept_e
    mu_u = features_u / kept_u
    mu_c = (share_c * features_ce + (1 - share_c) * features_cu) / mass_c
    y_e = positives_e / kept_e
    y_u = positives_u / kept_u
    y_c = (share_c * positives_ce + (1 - share_c) * positives_cu) / mass_c

    informative = np.abs(mu_e - mu_u) > 1e-9
    lambdas = np.full(mu_e.shape, np.nan)
    lambdas[informative] = (1 - pi) * (mu_c - mu_u)[informative] / (pi * (mu_e - mu_c)[informative])

    true_lambda = None if scenario is Scenario.LABEL_SAMPLED else 1.0 - world.missing
    itt = pi * y_e + (1 - pi) * y_u - y_c
    treated_unexposed = world.share * (1 - pi)
    control = 1 - world.share
    mean_unexposed = (treated_unexposed * y_u + control * y_c) / (treated_unexposed + control)
    return DiagnosisTruth(
        scenario=scenario,
        true_lambda=true_lambda,
        identifiable=scenario is not Scenario.RARE_EXPOSURE,
        lambda_by_feature=lambdas,
        exposure_rate=float(pi),
        feature_mean_exposed=mu_e,
        feature_mean_unexposed_treated=mu_u,
        feature_mean_control=mu_c,
        mean_exposed=float(y_e),
        mean_unexposed_treated=float(y_u),
        mean_control=float(y_c),
        itt=float(itt),
        cace=float(itt / pi),
        naive_difference=float(y_e - mean_unexposed),
        effect=world.effect,
    )
