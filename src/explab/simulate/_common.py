"""Small helpers shared by the data generators: seeds, input checks, normal integrals."""

from __future__ import annotations

import numpy as np

Seed = int | np.random.Generator


def make_rng(seed: Seed) -> np.random.Generator:
    """Turn a seed into a generator; a generator is passed through unchanged."""
    if seed is None:
        raise ValueError("seed is required, so that every simulated dataset can be reproduced")
    return np.random.default_rng(seed)


def normal_grid() -> tuple[np.ndarray, np.ndarray]:
    """Points and weights such that sum(weights * g(points)) equals E[g(Z)], Z ~ N(0, 1).

    Plain trapezoid rule on a fine, evenly spaced grid. Because the normal density and all
    its derivatives vanish at both ends, the error is negligible for smooth g (the logistic
    curves used here), and the mass outside [-10, 10] is below 1e-22.
    """
    points = np.linspace(-10.0, 10.0, 20_001)
    weights = np.exp(-0.5 * points**2)
    return points, weights / weights.sum()


def check_count(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int | np.integer) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")


def check_open_share(name: str, value: float) -> None:
    if not 0.0 < value < 1.0:
        raise ValueError(f"{name} must lie strictly between 0 and 1, got {value!r}")


def check_outcome_range(low: float, high: float, effect: float) -> None:
    """Every outcome probability lies in [low, high], plus `effect` for exposed people.

    Rejecting bad combinations here (instead of clipping) keeps the stated answers exact.
    """
    if not 0.0 <= low <= high <= 1.0:
        raise ValueError(f"need 0 <= baseline_low <= baseline_high <= 1, got {low} and {high}")
    if not (low + effect >= 0.0 and high + effect <= 1.0):
        raise ValueError(
            f"effect={effect} pushes outcome probabilities outside [0, 1]: "
            f"baseline ranges over [{low}, {high}]"
        )
