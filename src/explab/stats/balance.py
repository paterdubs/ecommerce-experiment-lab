"""Are two groups alike, and does the control group look like it lacks would-be-exposed people?

Everything here is computed from `Moments` tables (count, sums, cross-products). The inputs
are never person-level rows. All results are measurements; a verdict says which explanation
the numbers are compatible with, not what caused them.

1. Balance of two groups a and b
--------------------------------
    SMD_j = (mean_a,j - mean_b,j) / sqrt((s2_a,j + s2_b,j) / 2)
    d     = mean_a - mean_b,     V = S_a / n_a + S_b / n_b
    Q     = d' V^-1 d            approximately chi-square(rank of V) under random assignment

A constant column or one that is a linear combination of others adds no information. It is
removed first, so the degrees of freedom equal the true rank. If the two groups differ along
such a direction (for example a column that is constant in each group, with two different
values), random assignment cannot produce that and Q is reported as infinite.

2. The lambda diagnosis
-----------------------
Treatment is split into E (saw the ad) and U (did not); C is the control group. With
p = n_E / (n_E + n_U), find the weight lambda on the E group that makes control and
treatment agree:

    g(lambda) = g0 - lambda * h  = 0
    g0 = (1 - p) (mean_C - mean_U),    h = p (mean_E - mean_C)

which is the same as  lambda = n_U (mean_C - mean_U) / (n_E (mean_E - mean_C)).

Why a sound experiment gives 1. Call a person "would-see" if they see the ad when assigned
to treatment; let q be their share and m1, m0 the feature means of would-see and
would-not-see people. In treatment E and U are exactly these two kinds. Random assignment
gives control the same mix: mean_C = q m1 + (1 - q) m0, and in large samples p = q. Then

    mean_C - m0 = q (m1 - m0),      m1 - mean_C = (1 - q) (m1 - m0)

so (1 - q) (mean_C - m0) = q (m1 - mean_C), that is g(1) = 0.

Why a control group with no would-see people gives 0. Then mean_C = m0 = mean_U, so g0 = 0
and g(0) = 0. (If only a fraction f of them is missing, the same algebra gives 1 - f.)

Assumptions: features are fixed before assignment; nobody in control sees the ad; groups are
large enough for their means to be close to normal.

3. Pooling the features
-----------------------
The features are correlated and lambda is a ratio, so "estimate +- 1.96 SE" can be badly
wrong when few people see the ad. Instead a candidate lambda is tested through g(lambda),
which is linear in the means. Its variance includes the sampling of all three groups and of
p. With c = mean_C, per treated person i with S_i = 1 if exposed:

    g0 = mean_i[u_i],   u_i = -(1 - S_i) (x_i - c)
    h  = mean_i[v_i],   v_i =        S_i (x_i - c)

and the control mean enters g0 with weight (1 - p) and h with weight -p. That gives the
joint covariance of (g0, h), hence V(lambda) = Var(g0 - lambda h).

    S(lambda) = g' V(lambda)^-1 g          chi-square(k) at the true lambda

S is split in two, following Kleibergen (2005, Econometrica 73, "Testing parameters in GMM
without assuming that they are identified"), who extends Moreira's (2003) conditional
likelihood ratio (CLR) test. Let G be the derivative of g and D the part of G that is
uncorrelated with g:

    D = G - Cov(G, g) V^-1 g
    K = (g' V^-1 D)^2 / (D' V^-1 D)        the part of S that speaks about lambda (1 df)
    J = S - K                              the rest: does any single lambda fit? (k - 1 df)
    r = D' Var(D)^-1 D                     how much the data say about lambda at all
    CLR = (S - r + sqrt((S - r)^2 + 4 K r)) / 2

Given r, CLR is distributed like the same expression with K ~ chi-square(1) and
S - K ~ chi-square(k - 1), independent. When r is large (informative data) CLR is close
to K, a sharp one-degree-of-freedom test; when r is near 0 it becomes S, which stays valid
with no information. The confidence set is every lambda that is not rejected. It can be
unbounded, or two rays, when the data cannot pin lambda down. With one feature (k = 1) CLR
equals S and the set is Fieller's (1954) interval for a ratio.

lambda_hat minimises S, and min S is compared with chi-square(k - 1) to test whether all
features agree on one lambda. That test can have very little power, so the verdict does not
use it.

To reach lambda = +-infinity the code works with an angle, lambda = tan(theta):
g(theta) = cos(theta) g0 - sin(theta) h. All statistics above are unchanged by this scaling.

4. Verdict (fixed rule, 99% set)
--------------------------------
    contains 1, not 0      consistent with random assignment
    contains 0, not 1      control looks like it lacks would-be-exposed people
    contains neither       anomalous: none of the two explanations fits
    contains both          cannot be distinguished

99% rather than 95%, because with 95% a sound experiment is misjudged 5% of the time.
With fewer than `MIN_GROUP_SIZE` people in E, U or C the normal approximation is not
trusted and the answer is "cannot be distinguished".
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from scipy.special import chdtrc
from scipy.stats import chi2, norm

from explab.stats.moments import Moments

# Eigenvalues of a correlation matrix below this share of the largest are treated as zero.
RANK_TOLERANCE = 1e-10
# A standardised gap this large along a zero-variance direction cannot be chance.
_IMPOSSIBLE_GAP = 1e-3
MIN_GROUP_SIZE = 30
VERDICT_LEVEL = 0.99

_WHOLE_LINE = ((-np.inf, np.inf),)
_GRID_POINTS = 720
_REFINED_MINIMA = 4
_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(128)


class Diagnosis(StrEnum):
    CONSISTENT = "consistent_with_random_assignment"
    CONTROL_MISSING_EXPOSED = "control_missing_exposed"
    ANOMALOUS = "anomalous"
    NOT_DISTINGUISHABLE = "not_distinguishable"


@dataclass(frozen=True, eq=False)
class BalanceResult:
    """Comparison of group a with group b; every difference is a minus b."""

    features: tuple[str, ...]
    n_a: int
    n_b: int
    smd: np.ndarray
    smd_se: np.ndarray
    smd_low: np.ndarray
    smd_high: np.ndarray
    max_abs_smd: float
    max_feature: str
    statistic: float  # d' V^-1 d
    dof: int  # rank of V
    p_value: float  # nan if dof is 0 and the groups agree
    constant_features: tuple[str, ...]  # no variation in either group


@dataclass(frozen=True)
class MaxSmdReference:
    """How large the largest |SMD| usually is when the split is random."""

    median: float
    q95: float
    q99: float
    p_value: float | None  # share of random splits at least as large as `observed`
    draws: int


@dataclass(frozen=True)
class LambdaSet:
    """Confidence set for lambda: disjoint intervals, possibly reaching +-infinity."""

    level: float
    intervals: tuple[tuple[float, float], ...]

    @property
    def bounded(self) -> bool:
        return all(np.isfinite(low) and np.isfinite(high) for low, high in self.intervals)

    def contains(self, value: float) -> bool:
        return any(low <= value <= high for low, high in self.intervals)


@dataclass(frozen=True)
class LambdaEstimate:
    estimate: float  # nan when nothing can be computed or the best value is infinite
    se: float  # large-sample SE; do not build intervals from it when data are weak
    interval95: LambdaSet
    interval99: LambdaSet

    @property
    def informative(self) -> bool:
        """False when the 99% set is unbounded (for one feature: mean_E is not
        distinguishable from mean_C). A bounded set can still be very wide."""
        return self.interval99.bounded


@dataclass(frozen=True)
class FeatureLambda:
    feature: str
    result: LambdaEstimate


@dataclass(frozen=True)
class LambdaAnalysis:
    n_exposed: int
    n_unexposed: int
    n_control: int
    pooled: LambdaEstimate
    diagnosis: Diagnosis
    rank: int  # number of independent feature directions used
    common_statistic: float  # min over lambda of S
    common_dof: int
    common_p_value: float  # nan when rank < 2
    by_feature: tuple[FeatureLambda, ...]


# --- balance ----------------------------------------------------------------------------


def _basis(cov: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(W, N, scale) for a covariance matrix.

    Rows of W turn x into uncorrelated unit-variance coordinates; rows of N span the
    directions with no variance. Both act on x / scale, so that units do not matter.
    """
    sd = np.sqrt(np.diag(cov))
    scale = np.where(sd > 0, sd, 1.0)
    values, vectors = np.linalg.eigh(cov / np.outer(scale, scale))
    keep = values > RANK_TOLERANCE * max(values.max(), 0.0)
    whiten = vectors[:, keep].T / np.sqrt(values[keep])[:, None]
    return whiten, vectors[:, ~keep].T, scale


def _difference(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """first - second, with differences that are only rounding noise set to 0."""
    gap = first - second
    noise = 1e-9 * np.maximum(np.abs(first), np.abs(second))
    return np.where(np.abs(gap) <= noise, 0.0, gap)


def _joint_test(gap: np.ndarray, cov: np.ndarray) -> tuple[float, int]:
    whiten, null, scale = _basis(cov)
    # Columns with no variance keep scale 1, so any non-zero gap there is "impossible".
    standardised = gap / scale
    fixed = np.diag(cov) == 0
    if np.any(fixed & (gap != 0)) or np.any(
        np.abs(null[:, ~fixed] @ standardised[~fixed]) > _IMPOSSIBLE_GAP
    ):
        return np.inf, len(whiten)
    return float(np.sum((whiten @ standardised) ** 2)), len(whiten)


def _chi2_p_value(statistic: float, dof: int) -> float:
    if np.isinf(statistic):
        return 0.0
    return float(chi2.sf(statistic, dof)) if dof > 0 else np.nan


def compare_groups(a: Moments, b: Moments, features: Sequence[str] | None = None) -> BalanceResult:
    """SMD per feature (95% interval) and the joint test of equal means (module docstring, 1).

    Works for treatment vs control and equally for two halves of one group (a placebo split).
    SMD SE is sqrt(s2_a/n_a + s2_b/n_b) divided by the pooled SD, treating that SD as known.
    A column constant at two different values has an infinite SMD.
    """
    names = tuple(features) if features is not None else a.columns
    a, b = a.select(names), b.select(names)
    if a.n < 2 or b.n < 2:
        raise ValueError("each group needs at least two people")
    cov_a, cov_b = a.cov(), b.cov()
    gap = _difference(a.mean(), b.mean())
    pooled_sd = np.sqrt((np.diag(cov_a) + np.diag(cov_b)) / 2)
    cov_gap = cov_a / a.n + cov_b / b.n

    varies = pooled_sd > 0
    safe_sd = np.where(varies, pooled_sd, 1.0)
    degenerate = np.where(gap == 0, 0.0, np.copysign(np.inf, gap))
    smd = np.where(varies, gap / safe_sd, degenerate)
    smd_se = np.sqrt(np.diag(cov_gap)) / safe_sd
    half = norm.isf(0.025) * smd_se

    statistic, dof = _joint_test(gap, cov_gap)
    p_value = _chi2_p_value(statistic, dof)
    worst = int(np.argmax(np.abs(smd)))
    return BalanceResult(
        features=names,
        n_a=a.n,
        n_b=b.n,
        smd=smd,
        smd_se=smd_se,
        smd_low=smd - half,
        smd_high=smd + half,
        max_abs_smd=float(np.abs(smd[worst])),
        max_feature=names[worst],
        statistic=statistic,
        dof=dof,
        p_value=p_value,
        constant_features=tuple(n for n, v in zip(names, varies, strict=True) if not v),
    )


def max_smd_reference(
    pooled: Moments,
    n_a: int,
    n_b: int,
    *,
    rng: np.random.Generator,
    features: Sequence[str] | None = None,
    observed: float | None = None,
    draws: int = 100_000,
) -> MaxSmdReference:
    """Distribution of max |SMD| if `pooled` were split at random into n_a and n_b people.

    Large-sample result: the vector of SMDs is then normal with mean 0 and covariance
    R (1/n_a + 1/n_b), R being the correlation matrix of the features. It is sampled
    `draws` times. `pooled` is the union of the two groups.
    """
    if n_a < 2 or n_b < 2 or draws < 1:
        raise ValueError("need n_a >= 2, n_b >= 2 and draws >= 1")
    names = tuple(features) if features is not None else pooled.columns
    cov = pooled.select(names).cov()
    sd = np.sqrt(np.diag(cov))
    scale = np.where(sd > 0, sd, 1.0)
    correlation = cov / np.outer(scale, scale)
    values, vectors = np.linalg.eigh(correlation)
    root = vectors * np.sqrt(np.clip(values, 0.0, None))
    normals = rng.standard_normal((draws, len(names)))
    largest = np.abs(normals @ root.T).max(axis=1) * np.sqrt(1 / n_a + 1 / n_b)
    median, q95, q99 = np.quantile(largest, [0.5, 0.95, 0.99])
    p_value = None
    if observed is not None:
        # Add-one rule: a simulated p-value is never exactly zero.
        p_value = float((1 + np.sum(largest >= observed)) / (1 + draws))
    return MaxSmdReference(float(median), float(q95), float(q99), p_value, draws)


# --- lambda: test of one candidate value ------------------------------------------------


@dataclass(frozen=True, eq=False)
class _Equations:
    """g0, h and the blocks of their joint covariance."""

    g0: np.ndarray
    h: np.ndarray
    v00: np.ndarray
    v01: np.ndarray
    v11: np.ndarray

    def column(self, j: int) -> _Equations:
        pick = np.ix_([j], [j])
        return _Equations(self.g0[[j]], self.h[[j]], self.v00[pick], self.v01[pick], self.v11[pick])


def _equations(e: Moments, u: Moments, c: Moments) -> _Equations:
    n_t = e.n + u.n
    p = e.n / n_t
    centre = c.mean()
    gap_e = _difference(e.mean(), centre)
    gap_u = _difference(u.mean(), centre)
    mean_u, mean_v = -(1 - p) * gap_u, p * gap_e
    var_u = (1 - p) * (u.cov() + np.outer(gap_u, gap_u)) - np.outer(mean_u, mean_u)
    var_v = p * (e.cov() + np.outer(gap_e, gap_e)) - np.outer(mean_v, mean_v)
    cov_uv = -np.outer(mean_u, mean_v)  # S (1 - S) = 0, so E[u v'] vanishes
    control = c.cov() / c.n
    return _Equations(
        g0=mean_u,
        h=mean_v,
        v00=(1 - p) ** 2 * control + var_u / n_t,
        v01=-p * (1 - p) * control + cov_uv / n_t,
        v11=p**2 * control + var_v / n_t,
    )


def _statistics(eq: _Equations, theta: np.ndarray) -> tuple[np.ndarray, ...]:
    """S, K, r and D'V^-1 D for every angle in `theta` (lambda = tan(theta))."""
    cos, sin = np.cos(theta)[:, None], np.sin(theta)[:, None]
    g = cos * eq.g0 - sin * eq.h
    slope = -sin * eq.g0 - cos * eq.h  # derivative of g with respect to theta
    cos, sin = cos[:, :, None], sin[:, :, None]
    v10 = eq.v01.T
    var_g = cos**2 * eq.v00 - cos * sin * (eq.v01 + v10) + sin**2 * eq.v11
    var_slope = sin**2 * eq.v00 + cos * sin * (eq.v01 + v10) + cos**2 * eq.v11
    cov_slope_g = -cos * sin * eq.v00 + sin**2 * eq.v01 - cos**2 * v10 + cos * sin * eq.v11

    inverse = np.linalg.pinv(var_g, rcond=1e-12, hermitian=True)
    weighted_g = np.einsum("nij,nj->ni", inverse, g)
    s = np.einsum("ni,ni->n", g, weighted_g)
    d = slope - np.einsum("nij,nj->ni", cov_slope_g, weighted_g)
    var_d = var_slope - cov_slope_g @ inverse @ cov_slope_g.transpose(0, 2, 1)
    d_v_d = np.einsum("ni,nij,nj->n", d, inverse, d)
    g_v_d = np.einsum("ni,ni->n", weighted_g, d)
    k_stat = np.divide(g_v_d**2, d_v_d, out=np.zeros_like(s), where=d_v_d > 0)
    inverse_d = np.linalg.pinv(var_d, rcond=1e-12, hermitian=True)
    r = np.einsum("ni,nij,nj->n", d, inverse_d, d)
    return s, np.minimum(k_stat, s), np.maximum(r, 0.0), d_v_d


def _clr_p_value(s: np.ndarray, k_stat: np.ndarray, r: np.ndarray, dof: int) -> np.ndarray:
    """P(CLR* > CLR given r) for `dof` moment conditions.

    With x the observed CLR, A ~ chi2(1) and B ~ chi2(dof - 1), the event CLR* > x is
    A + B x / (x + r) > x. So p = P(B > x + r) + E[P(A > x (1 - B / (x + r))); B <= x + r].
    The integral is taken over phi with B = (x + r) sin(phi)^2, which makes it smooth.
    """
    if dof == 1:
        return chdtrc(1, s)
    x = np.maximum((s - r + np.sqrt((s - r) ** 2 + 4 * k_stat * r)) / 2, 0.0)
    total = np.maximum(x + r, 1e-300)
    upper = np.minimum(total, chi2.isf(1e-14, dof - 1))
    phi_max = np.arcsin(np.sqrt(upper / total))
    phi = (_NODES + 1) / 2 * phi_max[:, None]
    b = total[:, None] * np.sin(phi) ** 2
    jacobian = 2 * total[:, None] * np.sin(phi) * np.cos(phi)
    inner = chdtrc(1, x[:, None] * np.cos(phi) ** 2) * chi2.pdf(b, dof - 1) * jacobian
    p = chdtrc(dof - 1, total) + phi_max / 2 * (inner @ _WEIGHTS)
    return np.where(x <= 0, 1.0, np.minimum(p, 1.0))


def _p_values(eq: _Equations, theta: np.ndarray) -> np.ndarray:
    s, k_stat, r, _ = _statistics(eq, theta)
    return _clr_p_value(s, k_stat, r, len(eq.g0))


# --- lambda: estimate and confidence sets -----------------------------------------------


def _minimise(eq: _Equations) -> tuple[float, float, float]:
    """(theta_hat, min S, SE of theta_hat). S has period pi in theta."""
    step = np.pi / _GRID_POINTS
    grid = -np.pi / 2 + step * np.arange(_GRID_POINTS)
    s = _statistics(eq, grid)[0]
    local = np.flatnonzero((s <= np.roll(s, 1)) & (s < np.roll(s, -1)))
    # Only the lowest few can hold the global minimum; flat stretches give many tiny dips.
    local = local[np.argsort(s[local])][:_REFINED_MINIMA]
    best_theta, best_s = float(grid[np.argmin(s)]), float(s.min())
    for index in local:
        found = minimize_scalar(
            lambda t: _statistics(eq, np.array([t]))[0][0],
            bounds=(grid[index] - step, grid[index] + step),
            method="bounded",
            options={"xatol": 1e-10},
        )
        if found.fun < best_s:
            best_theta, best_s = float(found.x), float(found.fun)
    best_theta = (best_theta + np.pi / 2) % np.pi - np.pi / 2
    information = _statistics(eq, np.array([best_theta]))[3][0]
    se = float(information**-0.5) if information > 0 else np.inf
    return best_theta, best_s, se


def _search_grid(theta_hat: float, se: float) -> np.ndarray:
    """A coarse grid over the whole circle plus a fine one around the estimate."""
    coarse = -np.pi / 2 + np.pi / _GRID_POINTS * np.arange(_GRID_POINTS)
    reach = min(8 * se, np.pi / 2)
    fine = theta_hat + np.linspace(-reach, reach, 161)
    fine = (fine + np.pi / 2) % np.pi - np.pi / 2
    return np.unique(np.concatenate([coarse, fine]))


def _confidence_set(eq: _Equations, level: float, grid: np.ndarray, p: np.ndarray) -> LambdaSet:
    """Intervals of lambda whose p-value exceeds 1 - level; edges found by root search."""
    alpha = 1 - level
    inside = p > alpha
    if inside.all():
        return LambdaSet(level, _WHOLE_LINE)
    angles = np.append(grid, grid[0] + np.pi)  # close the circle at lambda = +infinity
    inside = np.append(inside, inside[0])
    intervals = []
    start = -np.inf if inside[0] else None
    for i in np.flatnonzero(inside[1:] != inside[:-1]):
        edge = brentq(
            lambda t: _p_values(eq, np.array([t]))[0] - alpha, angles[i], angles[i + 1], xtol=1e-12
        )
        if start is None:
            start = float(np.tan(edge))
        else:
            intervals.append((start, float(np.tan(edge))))
            start = None
    if start is not None:
        intervals.append((start, np.inf))
    return LambdaSet(level, tuple(intervals))


def _no_information() -> LambdaEstimate:
    return LambdaEstimate(
        np.nan, np.inf, LambdaSet(0.95, _WHOLE_LINE), LambdaSet(VERDICT_LEVEL, _WHOLE_LINE)
    )


def _solve(eq: _Equations) -> tuple[LambdaEstimate, float]:
    """Estimate and both confidence sets; also min S for the common-lambda test."""
    theta_hat, s_min, se_theta = _minimise(eq)
    grid = _search_grid(theta_hat, se_theta)
    p = _p_values(eq, grid)
    # theta = +-pi/2 means lambda is infinite: there is no number to report.
    finite = abs(np.cos(theta_hat)) > 1e-9
    estimate = float(np.tan(theta_hat)) if finite else np.nan
    return (
        LambdaEstimate(
            estimate=estimate,
            se=se_theta * (1 + estimate**2) if finite else np.inf,  # d tan / d theta
            interval95=_confidence_set(eq, 0.95, grid, p),
            interval99=_confidence_set(eq, VERDICT_LEVEL, grid, p),
        ),
        s_min,
    )


def _diagnose(interval: LambdaSet) -> Diagnosis:
    has_zero, has_one = interval.contains(0.0), interval.contains(1.0)
    if has_zero and has_one:
        return Diagnosis.NOT_DISTINGUISHABLE
    if has_one:
        return Diagnosis.CONSISTENT
    if has_zero:
        return Diagnosis.CONTROL_MISSING_EXPOSED
    return Diagnosis.ANOMALOUS


def estimate_lambda(
    exposed: Moments,
    unexposed: Moments,
    control: Moments,
    features: Sequence[str] | None = None,
) -> LambdaAnalysis:
    """Lambda per feature and pooled, with 95% and 99% sets and the verdict.

    `exposed` and `unexposed` are the two parts of the treatment group. Method, assumptions
    and the verdict rule are in the module docstring (2 to 4).
    """
    names = tuple(features) if features is not None else exposed.columns
    e, u, c = (group.select(names) for group in (exposed, unexposed, control))
    sizes = {"n_exposed": e.n, "n_unexposed": u.n, "n_control": c.n}
    empty = LambdaAnalysis(
        **sizes,
        pooled=_no_information(),
        diagnosis=Diagnosis.NOT_DISTINGUISHABLE,
        rank=0,
        common_statistic=np.nan,
        common_dof=0,
        common_p_value=np.nan,
        by_feature=tuple(FeatureLambda(name, _no_information()) for name in names),
    )
    if min(e.n, u.n, c.n) < MIN_GROUP_SIZE:
        return empty

    raw = _equations(e, u, c)
    everyone_cov = (e + u + c).cov()
    by_feature = tuple(
        FeatureLambda(
            name, _solve(raw.column(j))[0] if everyone_cov[j, j] > 0 else _no_information()
        )
        for j, name in enumerate(names)
    )

    whiten, _, scale = _basis(everyone_cov)
    rank = len(whiten)
    if rank == 0:
        return empty
    m = whiten / scale  # one matrix for "divide by the SD, then decorrelate"
    eq = _Equations(m @ raw.g0, m @ raw.h, m @ raw.v00 @ m.T, m @ raw.v01 @ m.T, m @ raw.v11 @ m.T)
    pooled, s_min = _solve(eq)
    return LambdaAnalysis(
        **sizes,
        pooled=pooled,
        diagnosis=_diagnose(pooled.interval99),
        rank=rank,
        common_statistic=s_min,
        common_dof=rank - 1,
        common_p_value=float(chi2.sf(s_min, rank - 1)) if rank > 1 else np.nan,
        by_feature=by_feature,
    )
