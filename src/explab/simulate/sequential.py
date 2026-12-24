"""Cumulative z statistics seen at several interim looks.

Model
-----
With information fraction t in (0, 1], the score process is a Brownian motion with drift,
B(t) = drift * t + W(t), and the z statistic is Z(t) = B(t) / sqrt(t). Increments between
looks are independent N(drift * dt, dt). Therefore, jointly normal with

    E[Z(t)]          = drift * sqrt(t)
    Var(Z(t))        = 1
    Cov(Z(ti), Z(tj)) = sqrt(ti / tj)          for ti <= tj

`drift` is the expected z at full information (t = 1), which is the final look whenever the
schedule ends at 1; drift = 0 means no effect.
Assumption: large-sample normality with independent increments, as for a difference of
means on users who each enter once (not for metrics that accumulate per user over time).
Source: Lan and DeMets (1983); Jennison and Turnbull (2000), chapter 3.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from explab.simulate._common import Seed, check_count, make_rng


@dataclass(frozen=True, eq=False)
class SequentialPaths:
    z: np.ndarray  # shape (n_paths, K): one row per experiment, one column per look
    information_fractions: np.ndarray  # shape (K,)
    drift: float
    expected_z: np.ndarray  # shape (K,): drift * sqrt(t)
    covariance: np.ndarray  # shape (K, K): sqrt(min(ti, tj) / max(ti, tj))


def simulate_z_paths(
    n_paths: int,
    information_fractions: Sequence[float],
    *,
    seed: Seed,
    drift: float = 0.0,
) -> SequentialPaths:
    """Draw `n_paths` independent experiments observed at the given information fractions.

    The fractions must be strictly increasing and lie in (0, 1]; they need not be even.
    """
    check_count("n_paths", n_paths)
    t = np.array(information_fractions, dtype=float)
    if t.ndim != 1 or t.size == 0:
        raise ValueError("information_fractions must be a non-empty 1-d sequence")
    steps = np.diff(t, prepend=0.0)
    if not (np.all(steps > 0) and t[-1] <= 1.0):
        raise ValueError("information_fractions must be strictly increasing and within (0, 1]")
    if not np.isfinite(drift):
        raise ValueError(f"drift must be finite, got {drift!r}")

    # Work in place so that only one (n_paths, K) array is ever allocated.
    paths = make_rng(seed).standard_normal((n_paths, t.size))
    paths *= np.sqrt(steps)
    paths += drift * steps
    np.cumsum(paths, axis=1, out=paths)
    paths /= np.sqrt(t)

    return SequentialPaths(
        z=paths,
        information_fractions=t,
        drift=float(drift),
        expected_z=drift * np.sqrt(t),
        covariance=np.sqrt(np.minimum.outer(t, t) / np.maximum.outer(t, t)),
    )
