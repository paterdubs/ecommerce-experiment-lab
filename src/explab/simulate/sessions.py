"""Users with several sessions each: the unit of analysis differs from the unit of assignment.

Model (one row per user)
------------------------
    T ~ Bernoulli(treatment_share)                     assigned per user
    S ~ Geometric(1 / mean_sessions), S >= 1           number of sessions
    m(S) = one + (many - one) * (1 - exp(-(S - 1) / saturation))
    p ~ Beta(mu * kappa, (1 - mu) * kappa),  mu = m(S) + effect * T,  kappa = concentration
    X ~ Binomial(S, p)                                 sessions with a purchase

The buying propensity p differs between users and depends on how many sessions they have,
so sessions of one user are not independent observations.

Answers per arm (sums over the distribution of S)
-------------------------------------------------
    R = E[X] / E[S] = E[S * mu(S)] / E[S]        so R_treatment - R_control = effect
    rho = 1 / (kappa + 1)                        correlation of two sessions of one user
    E[(X - R S)^2] = E[ S mu (1 - mu) (1 + (S - 1) rho) + S^2 (mu - R)^2 ]
    Var(Rhat) ~= E[(X - R S)^2] / (n_users * E[S]^2)          (delta method)
    session-level (wrong) variance = R (1 - R) / (n_users * E[S])
    design_effect = delta-method variance / session-level variance     (free of n_users)

Note that the design effect can be below 1 in odd corners (e.g. rate falling steeply with S
and no heterogeneity); with the defaults it is well above 1.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from explab.simulate._common import Seed, check_count, check_open_share, make_rng


@dataclass(frozen=True)
class RatioArmTruth:
    ratio: float  # R: purchases per session
    mean_sessions: float  # E[S]
    residual_variance: float  # E[(X - R S)^2] per user
    design_effect: float  # true variance / session-level binomial variance

    def variance(self, n_users: int) -> float:
        """Large-sample variance of sum(X) / sum(S) over `n_users` users of this arm."""
        return self.residual_variance / (n_users * self.mean_sessions**2)


@dataclass(frozen=True)
class RatioTruth:
    control: RatioArmTruth
    treatment: RatioArmTruth
    difference: float  # R_treatment - R_control


@dataclass(frozen=True, eq=False)
class SessionData:
    treatment: np.ndarray  # bool, shape (n_users,)
    sessions: np.ndarray  # int64, S >= 1
    conversions: np.ndarray  # int64, 0 <= X <= S
    truth: RatioTruth


def simulate_sessions(
    n_users: int,
    *,
    seed: Seed,
    treatment_share: float = 0.5,
    effect: float = 0.0,
    mean_sessions: float = 4.0,
    rate_one_session: float = 0.02,
    rate_many_sessions: float = 0.12,
    saturation: float = 5.0,
    concentration: float = 5.0,
) -> SessionData:
    """Draw `n_users` users from the model in the module docstring.

    `effect` is added to the purchase probability of treated users (0.01 = 1 point).
    A smaller `concentration` means users differ more from each other.
    """
    check_count("n_users", n_users)
    check_open_share("treatment_share", treatment_share)
    check_open_share("rate_one_session", rate_one_session)
    check_open_share("rate_many_sessions", rate_many_sessions)
    for rate in (rate_one_session, rate_many_sessions):
        if not 0.0 < rate + effect < 1.0:
            raise ValueError(f"effect={effect} pushes the purchase rate {rate} outside (0, 1)")
    if not mean_sessions >= 1.0:
        raise ValueError(f"mean_sessions must be at least 1, got {mean_sessions!r}")
    if not (saturation > 0 and concentration > 0):
        raise ValueError("saturation and concentration must be positive")

    def rate_given_sessions(sessions: np.ndarray) -> np.ndarray:
        approach = 1 - np.exp(-(sessions - 1) / saturation)
        return rate_one_session + (rate_many_sessions - rate_one_session) * approach

    control = _arm_truth(rate_given_sessions, mean_sessions, concentration, 0.0)
    treated = _arm_truth(rate_given_sessions, mean_sessions, concentration, effect)
    truth = RatioTruth(control, treated, treated.ratio - control.ratio)

    rng = make_rng(seed)
    treatment = rng.random(n_users) < treatment_share
    sessions = rng.geometric(1 / mean_sessions, size=n_users)
    mu = rate_given_sessions(sessions) + effect * treatment
    propensity = rng.beta(mu * concentration, (1 - mu) * concentration)
    conversions = rng.binomial(sessions, propensity)
    return SessionData(treatment, sessions, conversions, truth)


def _arm_truth(
    rate_given_sessions: Callable[[np.ndarray], np.ndarray],
    mean_sessions: float,
    concentration: float,
    effect: float,
) -> RatioArmTruth:
    stop = 1 / mean_sessions
    # Sum far enough that the neglected geometric tail is below 1e-18.
    largest = 1 if stop == 1 else int(np.ceil(np.log(1e-18) / np.log1p(-stop)))
    s = np.arange(1, largest + 1, dtype=float)
    pmf = stop * (1 - stop) ** (s - 1)
    pmf = pmf / pmf.sum()

    mu = rate_given_sessions(s) + effect
    expected_sessions = pmf @ s
    ratio = pmf @ (s * mu) / expected_sessions
    rho = 1 / (concentration + 1)
    within = s * mu * (1 - mu) * (1 + (s - 1) * rho)
    between = s**2 * (mu - ratio) ** 2
    residual_variance = pmf @ (within + between)
    naive = ratio * (1 - ratio) / expected_sessions
    return RatioArmTruth(
        ratio=float(ratio),
        mean_sessions=float(expected_sessions),
        residual_variance=float(residual_variance),
        design_effect=float(residual_variance / expected_sessions**2 / naive),
    )
