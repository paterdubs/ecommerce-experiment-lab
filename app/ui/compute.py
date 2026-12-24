"""Cached calls into `explab`. No formula lives here."""

from __future__ import annotations

import numpy as np
import streamlit as st

from explab.decision import ALPHA, Decision, decide
from explab.simulate.sequential import simulate_z_paths
from explab.stats.power import minimum_detectable_effect
from explab.stats.sequential import SequentialDesign, sequential_boundaries, sequential_design

N_PATHS = 100_000
SEED = 2026
FIXED_THRESHOLD = 1.96


def looks_schedule(looks: int) -> tuple[float, ...]:
    """Equally spaced looks ending at the planned sample size."""
    return tuple(i / looks for i in range(1, looks + 1))


@st.cache_data(max_entries=200, show_spinner="Đang tính…")
def cached_decide(**arguments) -> Decision:
    return decide(**arguments)


@st.cache_data(max_entries=40, show_spinner="Đang tính biên cho nhiều lần nhìn…")
def cached_design(looks: int) -> SequentialDesign:
    return sequential_design(looks_schedule(looks))


@st.cache_data(max_entries=16, show_spinner="Đang mô phỏng…")
def simulate_peeking(looks: int) -> dict:
    """Experiments with no real effect: who has raised a false alarm by each look."""
    t = looks_schedule(looks)
    bounds = np.array(sequential_boundaries(t, ALPHA).z_bounds)
    z = np.abs(simulate_z_paths(N_PATHS, t, seed=SEED).z)
    result = {"bounds": [float(c) for c in bounds]}
    for name, threshold in (("fixed", FIXED_THRESHOLD), ("sequential", bounds)):
        alarmed = np.logical_or.accumulate(z >= threshold, axis=1).mean(axis=0)
        result[name] = [float(share) for share in alarmed]
    return result


@st.cache_data(max_entries=100, show_spinner=False)
def mde_curve(
    baseline_rate: float,
    share: float,
    users_per_day: int,
    inflation: float,
    weeks: tuple[int, ...],
) -> list[tuple[int, int, float, float]]:
    """(weeks, total people, absolute MDE, relative MDE) where something is detectable."""
    points = []
    for week in weeks:
        total = users_per_day * 7 * week
        treatment = round(total * share)
        control = total - treatment
        if min(control, treatment) < 1:
            continue
        found = minimum_detectable_effect(
            baseline_rate=baseline_rate,
            control_users=control,
            treatment_users=treatment,
            sequential_inflation=inflation,
        )
        if found.absolute_mde is not None:
            points.append((week, total, found.absolute_mde, found.relative_mde))
    return points
