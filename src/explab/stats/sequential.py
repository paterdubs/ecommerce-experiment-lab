"""Group-sequential testing: look at an experiment several times and keep alpha honest.

Why repeated looks inflate false alarms
---------------------------------------
With no real effect, one look with |z| >= 1.96 is a false alarm 5% of the time. Every extra
look with the same threshold is another chance for the running z statistic to wander past it,
and "stop as soon as it is significant" keeps the first such excursion. The chance of at
least one crossing keeps growing with the number of looks (above 20% for 14 looks).

Why alpha spending repairs it
-----------------------------
Decide in advance how the total alpha is *spent* as information accumulates: a
non-decreasing function alpha(t) of the information fraction t (share of the maximum sample
size), with alpha(1) = alpha. At look k the boundary c_k is chosen so that

    P(|Z_1| < c_1, ..., |Z_{k-1}| < c_{k-1}, |Z_k| >= c_k) = alpha(t_k) - alpha(t_{k-1})

under "no effect". These events are disjoint, so their probabilities add up to alpha(t_K),
which is at most alpha. Each c_k depends only on the looks made so far, so the number and
timing of looks need not be fixed beforehand; the maximum sample size must be. The timing
must not be chosen because of the results already seen.

Spending functions (two-sided, symmetric: alpha / 2 in each direction)
----------------------------------------------------------------------
    O'Brien-Fleming type: alpha(t) = 4 * [1 - Phi(z_{alpha/4} / sqrt(t))]
    Pocock type:          alpha(t) = alpha * ln(1 + (e - 1) * t)

where z_q is the point with upper tail probability q. About the 4: the one-sided
O'Brien-Fleming type function at level a is 2 * [1 - Phi(z_{a/2} / sqrt(t))]. A symmetric
two-sided test runs it in both directions with a = alpha / 2, which doubles the factor to 4
and turns z_{a/2} into z_{alpha/4}. At t = 1 the value is 4 * (alpha / 4) = alpha.

Model
-----
The score B(t) = Z(t) * sqrt(t) behaves like a Brownian motion with drift: increments are
independent N(drift * dt, dt), and `drift` is the expected z at t = 1. The boundary on the
B scale is c_k * sqrt(t_k).

Recursive integration (Armitage, McPherson and Rowe 1969)
---------------------------------------------------------
Let f_k be the (sub-)density of B(t_k) over experiments that have not stopped yet, sd_k =
sqrt(t_k - t_{k-1}) and mu_k = drift * (t_k - t_{k-1}). Start with all mass at B(0) = 0.

    P(first crossing upwards at k)   = integral f_{k-1}(x) * P(N(0,1) >= (b_k - x - mu_k) / sd_k)
    P(first crossing downwards at k) = integral f_{k-1}(x) * P(N(0,1) >= (b_k + x + mu_k) / sd_k)
    f_k(y) = integral f_{k-1}(x) * phi((y - x - mu_k) / sd_k) / sd_k dx,    for |y| < b_k

with b_k = c_k * sqrt(t_k). The integrals use Gauss-Legendre quadrature on panels no wider
than PANEL_WIDTH_IN_SD times the smaller of the two neighbouring sd values, so the grid gets
finer automatically when two looks are close together.

Assumptions
-----------
Large-sample normality and independent increments, as for a difference of means or
proportions on users who each enter once. For metrics that accumulate per user over time
(means and variances of the same users keep changing) the increments are not independent in
general, and the boundaries are then only an approximation.

Sources
-------
Lan and DeMets (1983), Biometrika 70; Armitage, McPherson and Rowe (1969), JRSS A 132;
Jennison and Turnbull (2000), "Group Sequential Methods", chapters 7 and 19.
Published values used to check this module: vignette of the R package `ldbounds`,
https://cloud.r-project.org/web/packages/ldbounds/vignettes/ldbounds.pdf
Johari, Koomen, Pekelis and Walsh, "Always Valid Inference", https://arxiv.org/abs/1512.04922
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.stats import norm

SpendingFunction = Callable[[float, float], float]  # (information fraction, alpha) -> spent

# A boundary above this is indistinguishable from "cannot stop here": P(|Z| >= 10) ~ 1.5e-23.
MAX_Z_BOUND = 10.0
# Looks closer than this would need very large integration grids and add no information.
MIN_INFORMATION_STEP = 1e-4
INFORMATION_DECIMALS = 10

NODES_PER_PANEL = 8
PANEL_WIDTH_IN_SD = 1.5
# Mass further than this many standard deviations away is negligible (below 1e-32).
TAIL_WIDTH_IN_SD = 12.0
ROWS_PER_BLOCK = 256
MAX_DRIFT = 100.0

_GAUSS_NODES, _GAUSS_WEIGHTS = np.polynomial.legendre.leggauss(NODES_PER_PANEL)


# --------------------------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SequentialBoundaries:
    """Two-sided boundaries: stop at look k if |z_k| >= z_bounds[k]."""

    information_fractions: tuple[float, ...]
    z_bounds: tuple[float, ...]
    alpha: float
    spending: str
    alpha_spent: tuple[float, ...]  # spending function at each look (cumulative)
    crossing_probabilities: tuple[float, ...]  # integrated, no effect, first crossing per look

    @property
    def type_i_error(self) -> float:
        return float(sum(self.crossing_probabilities))


@dataclass(frozen=True)
class CrossingProbabilities:
    """Probability of crossing a boundary for the first time at each look."""

    information_fractions: tuple[float, ...]
    drift: float
    upper: tuple[float, ...]
    lower: tuple[float, ...]

    @property
    def per_look(self) -> tuple[float, ...]:
        return tuple(up + low for up, low in zip(self.upper, self.lower, strict=True))

    @property
    def total(self) -> float:
        """Type I error when drift = 0, power otherwise (either direction counts)."""
        return float(sum(self.per_look))

    @property
    def expected_information(self) -> float:
        """Average information fraction at which the experiment ends.

        It ends at the first crossing, or at the last look if nothing is ever crossed.
        """
        stopped = sum(t * p for t, p in zip(self.information_fractions, self.per_look, strict=True))
        return float(stopped + self.information_fractions[-1] * (1.0 - self.total))


@dataclass(frozen=True)
class SequentialDesign:
    """What a sequential schedule costs compared with a single look at a fixed sample size."""

    boundaries: SequentialBoundaries
    power: float
    fixed_sample_drift: float  # z_{alpha/2} + z_{1-power}
    drift: float  # drift at t = 1 that gives the sequential test the same power
    inflation_factor: float  # maximum sample size / fixed sample size
    under_null: CrossingProbabilities
    under_alternative: CrossingProbabilities  # evaluated at `drift`

    @property
    def average_sample_ratio_null(self) -> float:
        """Average sample size relative to the fixed design, when there is no effect."""
        return self.inflation_factor * self.under_null.expected_information

    @property
    def average_sample_ratio_alternative(self) -> float:
        """Average sample size relative to the fixed design, at the design effect."""
        return self.inflation_factor * self.under_alternative.expected_information


@dataclass(frozen=True)
class LooksDecision:
    crossed: bool
    first_crossing_look: int | None  # 1-based
    information_fraction: float | None
    direction: str | None  # "positive" or "negative"


@dataclass(frozen=True)
class RepeatedInterval:
    """Interval estimate +/- c_k * SE; all looks cover the truth together with 1 - alpha."""

    estimate: float
    standard_error: float
    z_bound: float
    lower: float
    upper: float


# --------------------------------------------------------------------------------------------
# Spending functions
# --------------------------------------------------------------------------------------------


def obrien_fleming_spending(information_fraction: float, alpha: float) -> float:
    """Spends almost nothing early, so the final boundary stays close to 1.96."""
    return float(4.0 * norm.sf(norm.isf(alpha / 4.0) / np.sqrt(information_fraction)))


def pocock_spending(information_fraction: float, alpha: float) -> float:
    """Spends alpha much earlier: easier to stop early, harder to win at the end."""
    return float(alpha * np.log1p((np.e - 1.0) * information_fraction))


SPENDING_FUNCTIONS: dict[str, SpendingFunction] = {
    "obrien-fleming": obrien_fleming_spending,
    "pocock": pocock_spending,
}


# --------------------------------------------------------------------------------------------
# Input checks
# --------------------------------------------------------------------------------------------


def _check_fractions(information_fractions: Sequence[float]) -> tuple[float, ...]:
    raw = np.asarray(information_fractions, dtype=float)
    if raw.ndim != 1 or raw.size == 0 or not np.all(np.isfinite(raw)):
        raise ValueError("information_fractions must be a non-empty 1-d sequence of numbers")
    # Rounding removes floating point noise (and makes equal schedules share one cache entry).
    t = np.round(raw, INFORMATION_DECIMALS)
    if t[-1] > 1.0:
        raise ValueError(
            "information fraction above 1: the planned maximum sample size was exceeded. "
            "Alpha is fully spent at 1; analyse the data up to the planned maximum."
        )
    steps = np.diff(t, prepend=0.0)
    if np.any(steps < MIN_INFORMATION_STEP - 10.0**-INFORMATION_DECIMALS):
        raise ValueError(
            "information_fractions must be positive and increase by at least "
            f"{MIN_INFORMATION_STEP} from one look to the next"
        )
    return tuple(float(value) for value in t)


def _check_probability(name: str, value: float) -> float:
    if not 0.0 < value < 1.0:
        raise ValueError(f"{name} must be strictly between 0 and 1, got {value!r}")
    return float(value)


def _check_bounds(z_bounds: Sequence[float], n_looks: int) -> tuple[float, ...]:
    bounds = tuple(float(c) for c in z_bounds)
    if len(bounds) != n_looks or not all(c > 0.0 for c in bounds):
        raise ValueError(f"z_bounds must hold {n_looks} positive numbers, one per look")
    return bounds


# --------------------------------------------------------------------------------------------
# Recursive integration
# --------------------------------------------------------------------------------------------


def _quadrature_grid(low: float, high: float, max_panel_width: float):
    """Nodes and weights of composite Gauss-Legendre quadrature on [low, high]."""
    if high <= low:
        return np.empty(0), np.empty(0)
    n_panels = int(np.ceil((high - low) / max_panel_width))
    edges = np.linspace(low, high, n_panels + 1)
    half_widths = np.diff(edges) / 2.0
    centres = edges[:-1] + half_widths
    nodes = (centres[:, None] + half_widths[:, None] * _GAUSS_NODES).ravel()
    weights = (half_widths[:, None] * _GAUSS_WEIGHTS).ravel()
    return nodes, weights


def _propagate(x: np.ndarray, mass: np.ndarray, y: np.ndarray, shift: float, sd: float):
    """Density at the sorted points y after adding a N(shift, sd^2) step to (x, mass)."""
    density = np.zeros_like(y)
    reach = TAIL_WIDTH_IN_SD * sd
    # Work block by block, using only the old points close enough to matter.
    for start in range(0, y.size, ROWS_PER_BLOCK):
        block = y[start : start + ROWS_PER_BLOCK]
        first = np.searchsorted(x, block[0] - shift - reach)
        last = np.searchsorted(x, block[-1] - shift + reach, side="right")
        standardised = (block[:, None] - x[first:last] - shift) / sd
        kernel = np.exp(-0.5 * standardised**2)
        density[start : start + ROWS_PER_BLOCK] = kernel @ mass[first:last]
    return density / (sd * np.sqrt(2.0 * np.pi))


def _crossing_function(
    x: np.ndarray, mass: np.ndarray, t: float, shift: float, sd: float
) -> Callable[[float], tuple[float, float]]:
    """P(first crossing +c) and P(first crossing -c) at the look at information t."""

    def crossing(c: float) -> tuple[float, float]:
        limit = c * np.sqrt(t)
        up = mass @ norm.sf((limit - x - shift) / sd)
        down = mass @ norm.sf((limit + x + shift) / sd)
        return float(up), float(down)

    return crossing


def _walk_looks(
    t: tuple[float, ...],
    drift: float,
    choose_bound: Callable[[int, Callable[[float], tuple[float, float]]], float],
    refinement: int = 1,
) -> tuple[list[float], list[float], list[float]]:
    """Go through the looks once; return the bounds used and the crossing probabilities.

    `choose_bound(k, crossing)` returns c_k; `crossing(c)` gives the probabilities of first
    crossing +c and -c at look k. `refinement` > 1 makes the grid finer (accuracy checks).
    """
    x, mass = np.zeros(1), np.ones(1)  # everything starts at B(0) = 0
    previous = 0.0
    bounds, upper, lower = [], [], []
    for k, now in enumerate(t):
        step = now - previous
        sd, shift = np.sqrt(step), drift * step

        crossing = _crossing_function(x, mass, now, shift, sd)
        c = choose_bound(k, crossing)
        up, down = crossing(c)
        bounds.append(c)
        upper.append(up)
        lower.append(down)

        if k + 1 < len(t):
            limit = c * np.sqrt(now)
            centre, reach = drift * now, TAIL_WIDTH_IN_SD * np.sqrt(now)
            narrowest_sd = min(sd, np.sqrt(t[k + 1] - now))
            y, weights = _quadrature_grid(
                max(-limit, centre - reach),
                min(limit, centre + reach),
                PANEL_WIDTH_IN_SD * narrowest_sd / refinement,
            )
            mass = _propagate(x, mass, y, shift, sd) * weights
            x = y
        previous = now
    return bounds, upper, lower


def _solve_boundaries(
    t: tuple[float, ...], alpha: float, spending: SpendingFunction, refinement: int = 1
) -> SequentialBoundaries:
    spent = [spending(value, alpha) for value in t]
    increments = np.diff(spent, prepend=0.0)
    if np.any(increments < 0.0) or spent[-1] > alpha * (1.0 + 1e-12):
        raise ValueError("a spending function must be non-decreasing and never exceed alpha")

    def choose_bound(k, crossing):
        def excess(c):
            return sum(crossing(c)) - increments[k]

        # Nothing (or next to nothing) to spend: the root lies beyond the cap, or does not
        # exist in floating point, so use the cap.
        if excess(MAX_Z_BOUND) >= 0.0:
            return MAX_Z_BOUND
        return float(brentq(excess, 0.0, MAX_Z_BOUND, xtol=1e-12))

    bounds, upper, lower = _walk_looks(t, 0.0, choose_bound, refinement)
    return SequentialBoundaries(
        information_fractions=t,
        z_bounds=tuple(bounds),
        alpha=alpha,
        spending=getattr(spending, "__name__", "custom"),
        alpha_spent=tuple(spent),
        crossing_probabilities=tuple(u + d for u, d in zip(upper, lower, strict=True)),
    )


# The result is immutable (tuples in a frozen dataclass), so sharing it is safe.
_cached_boundaries = lru_cache(maxsize=256)(_solve_boundaries)


# --------------------------------------------------------------------------------------------
# Public functions
# --------------------------------------------------------------------------------------------


def sequential_boundaries(
    information_fractions: Sequence[float],
    alpha: float = 0.05,
    spending: str | SpendingFunction = "obrien-fleming",
) -> SequentialBoundaries:
    """Two-sided alpha-spending boundaries at the given looks.

    The last fraction may be below 1 (experiment still running): only alpha(t_k) has been
    spent so far. Fractions above 1 are rejected: the spending function is not defined past
    the planned maximum. `spending` is a name in SPENDING_FUNCTIONS or a function
    (t, alpha) -> cumulative alpha. Results are cached.
    """
    if isinstance(spending, str):
        if spending not in SPENDING_FUNCTIONS:
            raise ValueError(f"spending must be one of {sorted(SPENDING_FUNCTIONS)}")
        spending = SPENDING_FUNCTIONS[spending]
    t = _check_fractions(information_fractions)
    return _cached_boundaries(t, _check_probability("alpha", alpha), spending)


def crossing_probabilities(
    information_fractions: Sequence[float],
    z_bounds: Sequence[float],
    drift: float = 0.0,
) -> CrossingProbabilities:
    """Exact (integrated) operating characteristics of any two-sided symmetric boundary.

    With drift = 0 this gives the false alarm rate, e.g. of checking 1.96 every day.
    """
    t = _check_fractions(information_fractions)
    bounds = _check_bounds(z_bounds, len(t))
    if not abs(drift) <= MAX_DRIFT:
        raise ValueError(f"drift must be between -{MAX_DRIFT} and {MAX_DRIFT}, got {drift!r}")
    _, upper, lower = _walk_looks(t, float(drift), lambda k, _: bounds[k])
    return CrossingProbabilities(t, float(drift), tuple(upper), tuple(lower))


def drift_for_power(
    information_fractions: Sequence[float], z_bounds: Sequence[float], power: float
) -> float:
    """Drift (expected z at t = 1) at which the boundary is crossed with probability `power`."""
    _check_probability("power", power)

    def shortfall(drift):
        return crossing_probabilities(information_fractions, z_bounds, drift).total - power

    if shortfall(0.0) >= 0.0:
        raise ValueError("power must exceed the false alarm rate of the boundary")
    high = 4.0
    while shortfall(high) < 0.0:
        high *= 2.0
        if high > MAX_DRIFT:
            raise ValueError("the requested power cannot be reached with this boundary")
    return float(brentq(shortfall, 0.0, high, xtol=1e-10))


def sequential_design(
    information_fractions: Sequence[float],
    alpha: float = 0.05,
    power: float = 0.8,
    spending: str | SpendingFunction = "obrien-fleming",
) -> SequentialDesign:
    """Maximum and average sample size needed to keep `power` with interim looks.

    A fixed design needs drift z_{alpha/2} + z_{1-power}. The sequential design needs a
    slightly larger drift; since drift grows with the square root of the sample size,

        inflation_factor = (sequential drift / fixed drift) ** 2

    multiplies the fixed sample size to give the maximum sample size. The looks are at the
    given fractions of that maximum, and the last one must be 1.
    """
    _check_probability("power", power)
    boundaries = sequential_boundaries(information_fractions, alpha, spending)
    t = boundaries.information_fractions
    if t[-1] != 1.0:
        raise ValueError("a design needs a final look at information fraction 1")
    fixed = float(norm.isf(alpha / 2.0) + norm.isf(1.0 - power))
    drift = drift_for_power(t, boundaries.z_bounds, power)
    return SequentialDesign(
        boundaries=boundaries,
        power=float(power),
        fixed_sample_drift=fixed,
        drift=drift,
        inflation_factor=(drift / fixed) ** 2,
        under_null=crossing_probabilities(t, boundaries.z_bounds, 0.0),
        under_alternative=crossing_probabilities(t, boundaries.z_bounds, drift),
    )


def evaluate_looks(z_values: Sequence[float], boundaries: SequentialBoundaries) -> LooksDecision:
    """Find the first look where |z| reaches the boundary.

    `z_values` are the statistics of the looks made so far, in order; there may be fewer of
    them than boundaries.
    """
    z = [float(value) for value in z_values]
    if not 1 <= len(z) <= len(boundaries.z_bounds) or not all(np.isfinite(z)):
        raise ValueError("z_values must be finite, one per look made, in order")
    for k, (value, bound) in enumerate(zip(z, boundaries.z_bounds, strict=False)):
        if abs(value) >= bound:
            direction = "positive" if value > 0 else "negative"
            return LooksDecision(True, k + 1, boundaries.information_fractions[k], direction)
    return LooksDecision(False, None, None, None)


def repeated_confidence_intervals(
    estimates: Sequence[float],
    standard_errors: Sequence[float],
    boundaries: SequentialBoundaries,
) -> tuple[RepeatedInterval, ...]:
    """Repeated confidence intervals (Jennison and Turnbull, chapter 9).

        estimate_k +/- c_k * SE_k

    The probability that *every* look's interval contains the true effect is at least
    1 - alpha, so the latest interval stays valid however the decision to stop was made.
    One entry per look made, in order.
    """
    if not 1 <= len(estimates) <= len(boundaries.z_bounds):
        raise ValueError("estimates must have one entry per look made, in order")
    if len(standard_errors) != len(estimates):
        raise ValueError("estimates and standard_errors must have the same length")
    intervals = []
    for estimate, se, bound in zip(estimates, standard_errors, boundaries.z_bounds, strict=False):
        if not (np.isfinite(estimate) and np.isfinite(se) and se >= 0.0):
            raise ValueError("estimates must be finite and standard errors non-negative")
        half = bound * float(se)
        intervals.append(
            RepeatedInterval(
                float(estimate), float(se), bound, float(estimate) - half, float(estimate) + half
            )
        )
    return tuple(intervals)


def msprt_z_bounds(
    information_fractions: Sequence[float], mixing_sd: float, alpha: float = 0.05
) -> tuple[float, ...]:
    """Boundary of the mixture sequential probability ratio test, for comparison only.

    Johari et al.: B(t) ~ N(mu * t, t), and the effect mu (on the drift scale) is mixed over
    N(0, tau^2), tau = `mixing_sd`. The mixture likelihood ratio against mu = 0 is

        L(t) = (1 + tau^2 t) ** -0.5 * exp(tau^2 * B(t)^2 / (2 * (1 + tau^2 t)))

    Rejecting when L(t) >= 1 / alpha has false alarm probability at most alpha however often
    one looks (Ville's inequality), with no maximum sample size. Solving for z = B / sqrt(t):

        c(t) = sqrt( 2 * (1 + tau^2 t) / (tau^2 t) * ln( sqrt(1 + tau^2 t) / alpha ) )

    Assumes a known variance and normal increments. tau is chosen before seeing data, for
    instance as the drift of the effect the experiment was designed to detect.
    """
    t = np.array(_check_fractions(information_fractions))
    _check_probability("alpha", alpha)
    if not (np.isfinite(mixing_sd) and mixing_sd > 0.0):
        raise ValueError(f"mixing_sd must be positive, got {mixing_sd!r}")
    v = mixing_sd**2 * t
    bounds = np.sqrt(2.0 * (1.0 + v) / v * (0.5 * np.log1p(v) - np.log(alpha)))
    return tuple(float(c) for c in np.minimum(bounds, MAX_Z_BOUND))
