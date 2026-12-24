"""D4: A/A test on real users. Do the intervals of the ratio metrics keep their 5%?

Population: the people of the main period, as the distribution (sessions, sessions that
reach the next step) -> number of people.

One run: every person goes to group a or b with probability 1/2, independently. People with
the same pair of counts are interchangeable, so for a cell of w people only the number
sent to a matters, and it is Binomial(w, 1/2); b gets the rest. Both groups were treated
alike, so every significant difference is a false alarm.

Two tests of each split, both two-sided at 5%:
    delta_method              `compare_ratios`, people are the unit
    sessions_as_independent   `compare_sessions_as_independent`, WRONG on purpose

All runs are computed at once with NumPy; the first ones of every metric are computed
again by the functions of `explab.stats.ratio`, and the script stops if they differ.

The simulation error of a rate r over R runs is sqrt(r (1 - r) / R). All runs re-split the
same people: a run is a new random assignment, not a new experiment on new people.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from d_common import ADJACENT_PAIRS, STEP_NAMES, select
from scipy.stats import norm

from explab.stats.ratio import (
    compare_ratios,
    compare_sessions_as_independent,
    ratio_from_table,
)

ALPHA = 0.05
# Fixed before the first run and not changed afterwards.
SEED = 31415
RUNS = 20_000
# Splits of every metric that are also computed by the library, one at a time.
CHECKED_RUNS = 100
Z_CRITICAL = float(norm.isf(ALPHA / 2))
# Order matters: it follows the variances returned by `group_statistics`.
METHODS = ("delta_method", "sessions_as_independent")


def metrics(user_ratio: pd.DataFrame, table: pd.DataFrame) -> dict[str, tuple]:
    """name -> (sessions, sessions with success, people), one entry per kind of person."""
    people = user_ratio[user_ratio["period"] == "main"]
    result = {
        "purchase_per_session": tuple(
            people[c].to_numpy() for c in ("sessions", "converting_sessions", "users")
        )
    }
    for start, end in ADJACENT_PAIRS:
        cell = select(table, period="main", step_from=start, step_to=end)
        result[f"{STEP_NAMES[start]}_to_{STEP_NAMES[end]}"] = tuple(
            cell[c].to_numpy() for c in ("sessions_from", "sessions_to", "users")
        )
    return result


def group_statistics(sessions, successes, users: np.ndarray) -> tuple[np.ndarray, ...]:
    """(ratio, delta variance, session-level variance) of many groups; `users` is runs x cells.

    The vectorised form of `ratio_from_table`, which `check_against_library` holds it to.
    With d = successes - R * sessions, sum(users * d^2) is expanded into three products.
    """
    s = sessions.astype(np.float64)
    x = successes.astype(np.float64)
    n = users.sum(axis=1)
    total_s = users @ s
    ratio = (users @ x) / total_s
    residuals = users @ x**2 - 2 * ratio * (users @ (x * s)) + ratio**2 * (users @ s**2)
    delta = n / (n - 1) * residuals / total_s**2
    return ratio, delta, ratio * (1 - ratio) / total_s


def split_z(sessions, successes, users, group_a: np.ndarray) -> dict[str, np.ndarray]:
    """method -> z of every run, b minus a."""
    a = group_statistics(sessions, successes, group_a)
    b = group_statistics(sessions, successes, users - group_a)
    difference = b[0] - a[0]
    return {
        method: difference / np.sqrt(a[index] + b[index])
        for index, method in enumerate(METHODS, start=1)
    }


def check_against_library(sessions, successes, users, group_a, z: dict) -> None:
    """The first splits, computed again one at a time by `explab.stats.ratio`."""
    for run, a_users in enumerate(group_a[:CHECKED_RUNS]):
        a = ratio_from_table(sessions=sessions, converting_sessions=successes, users=a_users)
        b = ratio_from_table(
            sessions=sessions, converting_sessions=successes, users=users - a_users
        )
        results = (compare_ratios(a, b), compare_sessions_as_independent(a, b))
        for method, result in zip(METHODS, results, strict=True):
            same_z = math.isclose(z[method][run], result.z, rel_tol=1e-9, abs_tol=1e-9)
            same_call = (abs(z[method][run]) > Z_CRITICAL) == (result.p_value < ALPHA)
            if not (same_z and same_call):
                raise ValueError(f"{method}, run {run}: z {z[method][run]!r} != {result.z!r}")


def aa_rows(name: str, data: tuple, n_runs: int, rng: np.random.Generator) -> list[dict]:
    sessions, successes, users = data
    whole = ratio_from_table(sessions=sessions, converting_sessions=successes, users=users)
    rows = []
    group_a = rng.binomial(users, 0.5, size=(n_runs, users.size))
    z_of = split_z(sessions, successes, users, group_a)
    check_against_library(sessions, successes, users, group_a, z_of)
    for method, z in z_of.items():
        rate = float(np.mean(np.abs(z) > Z_CRITICAL))
        error = math.sqrt(rate * (1 - rate) / n_runs)
        rows.append(
            {
                "metric": name,
                "method": method,
                "alpha": ALPHA,
                "false_alarm_rate": rate,
                "mc_standard_error": error,
                "half_width_95": Z_CRITICAL * error,
                # Close to 1 when the standard error is right.
                "z_standard_deviation": float(np.std(z, ddof=1)),
                "design_effect": whole.design_effect,
                "runs": n_runs,
                "seed": SEED,
                "users": whole.n_users,
                "sessions": whole.total_sessions,
                "successes": whole.total_converting_sessions,
            }
        )
    return rows


def run(user_ratio: pd.DataFrame, table: pd.DataFrame, n_runs: int = RUNS) -> list[dict]:
    """Every metric has its own random stream."""
    rows = []
    for index, (name, data) in enumerate(metrics(user_ratio, table).items()):
        rows += aa_rows(name, data, n_runs, np.random.default_rng([SEED, index]))
    return rows
