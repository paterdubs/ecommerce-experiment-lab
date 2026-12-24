"""C1: what does daily peeking cost when there is truly nothing to find? (A/A test)

Population
----------
The control group of segment A of the Criteo table: people who were all treated alike. Any
"difference" between two random halves of them is a false alarm by construction. The counts
are read from `criteo_moments.parquet`.

One run
-------
The N people are shuffled and cut into 2K cells of equal size (to within one person): two
fake arms (a, b) times K fake "days". THE DAYS ARE NOT REAL. The Criteo file has no time
column and is ordered by arm, so a "day" here is only a random K-th of the people.

Why no person-by-person shuffle is needed
-----------------------------------------
The outcome is 0 or 1. All that a shuffle decides is which cells the S people with a 1 land
in, and those S positions are a uniformly random subset of the N positions. The number of
them in each cell (sizes m_1 ... m_2K) therefore follows the multivariate hypergeometric
distribution

    P(x_1, ..., x_2K) = prod_i C(m_i, x_i) / C(N, S),        sum_i x_i = S

so drawing from that distribution is the same experiment as shuffling, not an approximation.
It holds for one outcome at a time: visits and conversions are drawn separately, which gives
each its exact distribution but says nothing about how the two move together.

Statistic at look k (cumulative over days 1 ... k)
--------------------------------------------------
    p_a = x_a / n_a,  p_b = x_b / n_b
    z_k = (p_b - p_a) / sqrt(p_a (1 - p_a) / n_a + p_b (1 - p_b) / n_b)

the same unpooled z as `explab.stats.proportions`; z = 0 when the standard error is 0 (no
successes, or nothing but successes).

Decision rules (information fraction t_k = k / K)
-------------------------------------------------
    every_look_1_96   alarm if |z_k| >= z_0.025 at any look
    final_look_only   alarm if |z_K| >= z_0.025
    obrien_fleming    alarm if |z_k| >= c_k at any look (Lan-DeMets spending)
    pocock            the same with Pocock-type spending

`exact_rate` is the large-sample value for normal, independent increments, integrated
numerically by `crossing_probabilities`. The simulation error of a rate r over R runs is
sqrt(r (1 - r) / R); `half_width_95` is 1.96 times that.

Limit: all runs re-split the same N people. A run is a new random assignment, not a new
experiment on new people.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

from explab.stats.sequential import crossing_probabilities, sequential_boundaries

ALPHA = 0.05
Z_SINGLE_LOOK = float(norm.isf(ALPHA / 2))
# Fixed before the first run and not changed afterwards.
SEED = 31415
RUNS = 20_000
LOOKS = (7, 14, 28)
OUTCOMES = ("visit", "conversion")
SPENDING = {"obrien_fleming": "obrien-fleming", "pocock": "pocock"}


@dataclass(frozen=True, eq=False)
class RandomSplit:
    """Successes and people per fake day; rows of `successes_*` are runs."""

    successes_a: np.ndarray  # shape (runs, K)
    successes_b: np.ndarray  # shape (runs, K)
    people_a: np.ndarray  # shape (K,)
    people_b: np.ndarray  # shape (K,)


def cell_sizes(n_people: int, n_looks: int) -> np.ndarray:
    """Sizes of the 2K cells, ordered day 1 arm a, day 1 arm b, day 2 arm a, ..."""
    if n_looks < 1 or n_people < 2 * n_looks:
        raise ValueError(f"need at least one person per cell, got {n_people} for {n_looks} looks")
    edges = np.arange(2 * n_looks + 1, dtype=np.int64) * n_people // (2 * n_looks)
    return np.diff(edges)


def random_split(
    n_people: int, n_successes: int, n_looks: int, n_runs: int, rng: np.random.Generator
) -> RandomSplit:
    """`n_runs` shuffles of the same people, drawn as cell counts (see the module docstring)."""
    if not 0 <= n_successes <= n_people:
        raise ValueError(f"n_successes must be between 0 and {n_people}, got {n_successes}")
    sizes = cell_sizes(n_people, n_looks)
    # "Colours" are the cells; the sample drawn without replacement is the set of successes.
    cells = rng.multivariate_hypergeometric(sizes, n_successes, size=n_runs)
    return RandomSplit(
        successes_a=cells[:, 0::2],
        successes_b=cells[:, 1::2],
        people_a=sizes[0::2],
        people_b=sizes[1::2],
    )


def proportion_z(x_a: np.ndarray, x_b: np.ndarray, n_a, n_b) -> np.ndarray:
    """Unpooled z for b minus a, elementwise; 0 where the standard error is 0."""
    p_a, p_b = x_a / n_a, x_b / n_b
    se = np.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    return np.divide(p_b - p_a, se, out=np.zeros(np.shape(se)), where=se > 0)


def rules(n_looks: int) -> dict[str, tuple[np.ndarray, float]]:
    """For each rule: the boundary at every look and the exact false alarm rate.

    An infinite boundary means "not looked at".
    """
    fractions = np.arange(1, n_looks + 1) / n_looks
    every = np.full(n_looks, Z_SINGLE_LOOK)
    final = np.full(n_looks, np.inf)
    final[-1] = Z_SINGLE_LOOK
    result = {
        "every_look_1_96": (every, crossing_probabilities(fractions, every).total),
        "final_look_only": (final, ALPHA),
    }
    for rule, spending in SPENDING.items():
        boundaries = sequential_boundaries(fractions, ALPHA, spending)
        result[rule] = (np.array(boundaries.z_bounds), boundaries.type_i_error)
    return result


def false_alarm_rows(
    outcome: str,
    n_people: int,
    n_successes: int,
    *,
    n_looks: int,
    n_runs: int,
    rng: np.random.Generator,
) -> tuple[list[dict], list[dict]]:
    """(one row per rule, one row per rule and look with the rate reached by that look)."""
    split = random_split(n_people, n_successes, n_looks, n_runs, rng)
    z = proportion_z(
        np.cumsum(split.successes_a, axis=1),
        np.cumsum(split.successes_b, axis=1),
        np.cumsum(split.people_a),
        np.cumsum(split.people_b),
    )
    summary, by_look = [], []
    for rule, (bounds, exact) in rules(n_looks).items():
        alarmed = np.logical_or.accumulate(np.abs(z) >= bounds, axis=1).mean(axis=0)
        rate = float(alarmed[-1])
        error = float(np.sqrt(rate * (1 - rate) / n_runs))
        key = {"outcome": outcome, "looks": n_looks, "rule": rule}
        summary.append(
            key
            | {
                "false_alarm_rate": rate,
                "mc_standard_error": error,
                "half_width_95": Z_SINGLE_LOOK * error,
                "exact_rate": float(exact),
                "runs": n_runs,
                "seed": SEED,
                "people": n_people,
                "successes": n_successes,
            }
        )
        for look in range(n_looks):
            bound = float(bounds[look])
            by_look.append(
                key
                | {
                    "look": look + 1,
                    "information_fraction": (look + 1) / n_looks,
                    "z_bound": bound if np.isfinite(bound) else "",
                    "false_alarm_rate_so_far": float(alarmed[look]),
                    "runs": n_runs,
                }
            )
    return summary, by_look


def run(n_people: int, successes: dict[str, int]) -> tuple[list[dict], list[dict]]:
    """All numbers of looks and outcomes; every combination has its own random stream."""
    summary, by_look = [], []
    for n_looks in LOOKS:
        for index, outcome in enumerate(OUTCOMES):
            rng = np.random.default_rng([SEED, n_looks, index])
            rows, paths = false_alarm_rows(
                outcome, n_people, successes[outcome], n_looks=n_looks, n_runs=RUNS, rng=rng
            )
            summary += rows
            by_look += paths
    return summary, by_look
