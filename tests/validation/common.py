"""Row format and small helpers shared by the validation checks."""

import numpy as np
import plan

from explab.stats.moments import Moments

COLUMNS = (
    "code",
    "group",
    "description",
    "value",
    "threshold",
    "runs",
    "mc_error",
    "seed",
    "verdict",
)


def rng(stream, chunk=0):
    return np.random.default_rng([plan.SEED, stream, chunk])


def row(
    code, group, description, value, threshold="", runs="", mc_error="", passed=None, seed=plan.SEED
):
    verdict = "ghi nhận" if passed is None else ("đạt" if passed else "không đạt")
    return {
        "code": code,
        "group": group,
        "description": description,
        "value": f"{value:.6g}" if isinstance(value, float) else str(value),
        "threshold": threshold,
        "runs": str(runs),
        "mc_error": f"{mc_error:.3g}" if isinstance(mc_error, float) else str(mc_error),
        "seed": str(seed),
        "verdict": verdict,
    }


def share_row(code, group, description, hits, runs, band=None, minimum=None, maximum=None):
    p = hits / runs
    error = float(np.sqrt(max(p * (1 - p), 0.0) / runs))
    if band is not None:
        passed, text = band[0] <= p <= band[1], f"{band[0]:g}..{band[1]:g}"
    elif minimum is not None:
        passed, text = p >= minimum, f">= {minimum:g}"
    elif maximum is not None:
        passed, text = p <= maximum, f"<= {maximum:g}"
    else:
        passed, text = None, ""
    return row(code, group, description, float(p), text, runs, error, passed)


def binary_moments(n, ones, name="visit"):
    """Moments of one 0/1 column built from its count."""
    return Moments((name,), int(n), np.array([float(ones)]), np.array([[float(ones)]]))


def rel_gap(got, want):
    got, want = np.asarray(got, float), np.asarray(want, float)
    scale = np.where(np.abs(want) > 1e-12, np.abs(want), 1.0)
    return float(np.max(np.abs(got - want) / scale))
