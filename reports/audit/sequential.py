"""Our own recursive integration for group sequential boundaries (Armitage et al. 1969).

The state is the score W(t) ~ N(theta * t, t), so z = W / sqrt(t). The density of the paths
still running is carried on a uniform grid and integrated with Simpson's rule.
"""

from __future__ import annotations

import numpy as np
from scipy import optimize, stats

CAP = 10.0


def spent_obf(t, alpha=0.05):
    return 4 * stats.norm.sf(stats.norm.isf(alpha / 4) / np.sqrt(t))


def spent_pocock(t, alpha=0.05):
    return alpha * np.log1p((np.e - 1) * t)


def _grid(half: float, step_next: float):
    n = int(min(12_000, max(400, np.ceil(2 * half / (np.sqrt(step_next) / 6)))))
    n += n % 2
    x = np.linspace(-half, half, n + 1)
    w = np.ones(n + 1)
    w[1:-1:2], w[2:-1:2] = 4, 2
    return x, w * (x[1] - x[0]) / 3


def walk(times, bounds=None, spending=None, theta: float = 0.0):
    """Per look exit probabilities (upper, lower) and the bounds used or solved."""
    upper, lower, used = [], [], []
    x, mass, previous = np.array([0.0]), np.array([1.0]), 0.0
    for k, t in enumerate(times):
        step = t - previous
        sd, mean = np.sqrt(step), x + theta * step

        def exits(c, sd=sd, mean=mean, t=t, mass=mass):
            edge = c * np.sqrt(t)
            return (
                float(mass @ stats.norm.sf((edge - mean) / sd)),
                float(mass @ stats.norm.cdf((-edge - mean) / sd)),
            )

        if bounds is not None:
            c = bounds[k]
        else:
            target = spending(t) - (spending(previous) if previous > 0 else 0.0)
            if sum(exits(CAP)) >= target:
                c = CAP
            else:
                c = optimize.brentq(
                    lambda v, goal=target: sum(exits(v)) - goal, 0.0, CAP, xtol=1e-10
                )
        up, down = exits(c)
        upper.append(up)
        lower.append(down)
        used.append(c)
        if k + 1 < len(times):
            y, w = _grid(c * np.sqrt(t), times[k + 1] - t)
            density = np.empty_like(y)
            # banded kernel: paths further than 9 sd contribute nothing
            for lo in range(0, len(y), 64):
                block = y[lo : lo + 64]
                a = np.searchsorted(mean, block[0] - 9 * sd)
                b = np.searchsorted(mean, block[-1] + 9 * sd, side="right")
                part = block[:, None] - mean[None, a:b]
                density[lo : lo + 64] = np.exp(-0.5 * (part / sd) ** 2) @ mass[a:b]
            x, mass = y, w * density / (sd * np.sqrt(2 * np.pi))
        previous = t
    return np.array(upper), np.array(lower), np.array(used)


def equal_looks(k: int):
    return [(i + 1) / k for i in range(k)]


def drift_for_power(times, bounds, power=0.8):
    return optimize.brentq(
        lambda th: walk(times, bounds=bounds, theta=th)[0].sum() - power, 1.0, 6.0, xtol=1e-8
    )


def average_information(times, bounds, theta):
    up, down, _ = walk(times, bounds=bounds, theta=theta)
    stop = up + down
    return float(np.dot(times, stop) + times[-1] * (1 - stop.sum()))
