"""Tests for group-sequential boundaries.

Published values: vignette of the R package `ldbounds`,
https://cloud.r-project.org/web/packages/ldbounds/vignettes/ldbounds.pdf
No published table was used for the Pocock type spending function; it is checked by
integration and simulation only.
"""

import dataclasses
import time

import numpy as np
import pytest
from scipy.stats import multivariate_normal, norm

from explab.simulate.sequential import simulate_z_paths
from explab.stats import sequential as seq

SEED = 20261224
FIVE_LOOKS = (0.2, 0.4, 0.6, 0.8, 1.0)
UNEVEN = (0.05, 0.1, 0.5, 0.52, 0.9, 1.0)
SPENDINGS = ("obrien-fleming", "pocock")


def even(k):
    return tuple((i + 1) / k for i in range(k))


def linear_spending(t, alpha):
    return alpha * t


def rejection_rate(paths, bounds):
    return float(np.any(np.abs(paths.z) >= np.array(bounds), axis=1).mean())


# -- published values ------------------------------------------------------------------------


def test_obrien_fleming_matches_published_boundaries():
    result = seq.sequential_boundaries(FIVE_LOOKS)

    np.testing.assert_allclose(
        result.z_bounds, [4.8769, 3.3569, 2.6803, 2.2898, 2.0310], rtol=0, atol=0.002
    )
    np.testing.assert_allclose(
        result.alpha_spent,
        [1.0777e-06, 7.8830e-04, 7.6161e-03, 2.4424e-02, 5.0000e-02],
        rtol=1e-4,
    )
    np.testing.assert_allclose(
        result.crossing_probabilities,
        [1.0777e-06, 7.8723e-04, 6.8278e-03, 1.6807e-02, 2.5576e-02],
        rtol=1e-4,
    )


def test_linear_spending_matches_published_boundaries_and_drift():
    result = seq.sequential_boundaries(FIVE_LOOKS, spending=linear_spending)

    np.testing.assert_allclose(
        result.z_bounds, [2.5758, 2.4919, 2.4108, 2.3391, 2.2754], rtol=0, atol=0.002
    )
    drift = seq.drift_for_power(FIVE_LOOKS, result.z_bounds, 0.9)
    assert drift == pytest.approx(3.455209, abs=1e-3)


# -- scipy -----------------------------------------------------------------------------------


@pytest.mark.parametrize("spending", SPENDINGS)
def test_single_look_is_the_ordinary_two_sided_test(spending):
    result = seq.sequential_boundaries([1.0], spending=spending)

    assert result.z_bounds[0] == pytest.approx(1.959964, abs=1e-6)
    assert result.z_bounds[0] == pytest.approx(norm.isf(0.025), rel=1e-10)


@pytest.mark.parametrize("fractions", [(0.5, 1.0), (0.2, 0.21), (0.9, 1.0)])
@pytest.mark.parametrize("drift", [0.0, 2.0])
def test_two_looks_match_bivariate_normal(fractions, drift):
    t1, t2 = fractions
    c1, c2 = seq.sequential_boundaries(fractions, spending="pocock").z_bounds
    rho = np.sqrt(t1 / t2)
    joint = multivariate_normal(
        mean=drift * np.sqrt(fractions),
        cov=[[1.0, rho], [rho, 1.0]],
        abseps=1e-10,
        releps=1e-10,
        maxpts=2_000_000,
    )
    stays_inside = joint.cdf([c1, c2], lower_limit=[-c1, -c2])

    result = seq.crossing_probabilities(fractions, (c1, c2), drift)

    assert result.total == pytest.approx(1.0 - stays_inside, abs=1e-7)


# -- accuracy and speed ----------------------------------------------------------------------


@pytest.mark.parametrize("fractions", [even(28), UNEVEN, (0.001, 0.0011, 0.5, 0.5001, 1.0)])
@pytest.mark.parametrize("spending", SPENDINGS)
def test_doubling_the_grid_changes_nothing(fractions, spending):
    function = seq.SPENDING_FUNCTIONS[spending]

    coarse = seq._solve_boundaries(fractions, 0.05, function)
    fine = seq._solve_boundaries(fractions, 0.05, function, refinement=2)

    np.testing.assert_allclose(coarse.z_bounds, fine.z_bounds, rtol=0, atol=1e-6)
    assert coarse.type_i_error == pytest.approx(0.05, abs=1e-6)


def test_28_looks_take_less_than_a_second():
    seq._cached_boundaries.cache_clear()
    start = time.perf_counter()

    seq.sequential_boundaries(even(28))

    assert time.perf_counter() - start < 1.0


# -- tiny information fractions --------------------------------------------------------------


@pytest.mark.parametrize("first", [0.001, 1 / 28, 1 / 14])
def test_tiny_first_look_gives_finite_capped_boundaries(first):
    result = seq.sequential_boundaries((first, 0.5, 1.0))

    assert all(np.isfinite(result.z_bounds))
    assert max(result.z_bounds) <= seq.MAX_Z_BOUND
    assert result.type_i_error == pytest.approx(0.05, abs=1e-6)
    if first < 0.04:
        assert result.z_bounds[0] == seq.MAX_Z_BOUND
    else:
        assert result.z_bounds[0] == pytest.approx(
            norm.isf(2 * norm.sf(2.241403 / first**0.5)), rel=1e-5
        )


def test_several_looks_with_nothing_to_spend():
    result = seq.sequential_boundaries((0.001, 0.002, 0.003, 1.0))

    assert result.z_bounds[:3] == (seq.MAX_Z_BOUND,) * 3
    assert result.z_bounds[3] == pytest.approx(norm.isf(0.025), abs=1e-6)


# -- properties ------------------------------------------------------------------------------


@pytest.mark.parametrize("spending", SPENDINGS)
def test_later_looks_do_not_change_earlier_boundaries(spending):
    partial = seq.sequential_boundaries(even(14)[:6], spending=spending)
    full = seq.sequential_boundaries(even(14), spending=spending)

    np.testing.assert_allclose(partial.z_bounds, full.z_bounds[:6], rtol=0, atol=1e-6)
    assert partial.type_i_error == pytest.approx(partial.alpha_spent[-1], rel=1e-6)
    assert partial.type_i_error < 0.05


def test_crossing_is_symmetric_in_the_sign_of_the_drift():
    bounds = seq.sequential_boundaries(UNEVEN).z_bounds

    plus = seq.crossing_probabilities(UNEVEN, bounds, 2.5)
    minus = seq.crossing_probabilities(UNEVEN, bounds, -2.5)

    np.testing.assert_allclose(plus.upper, minus.lower, rtol=1e-9)
    np.testing.assert_allclose(plus.lower, minus.upper, rtol=1e-9)


def test_very_large_drift_stops_at_the_first_look():
    result = seq.crossing_probabilities((0.5, 1.0), (3.0, 2.0), drift=50.0)

    assert result.total == pytest.approx(1.0)
    assert result.expected_information == pytest.approx(0.5)


def test_repeating_196_every_look_inflates_false_alarms():
    rates = [seq.crossing_probabilities(even(k), [1.959964] * k).total for k in (1, 2, 5, 14, 28)]

    assert rates[0] == pytest.approx(0.05, abs=1e-6)
    assert np.all(np.diff(rates) > 0)
    assert rates[3] > 0.2


def test_results_are_cached_and_cannot_be_modified():
    first = seq.sequential_boundaries(even(7))
    again = seq.sequential_boundaries([i / 7 for i in range(1, 8)])

    assert first is again
    assert isinstance(first.z_bounds, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        first.alpha = 0.1


def test_design_reaches_the_requested_power():
    design = seq.sequential_design(even(14), power=0.8)

    assert design.under_alternative.total == pytest.approx(0.8, abs=1e-8)
    assert design.under_null.total == pytest.approx(0.05, abs=1e-6)
    assert 1.0 < design.inflation_factor < 1.1
    assert design.average_sample_ratio_alternative < 1.0
    assert design.average_sample_ratio_null < design.inflation_factor


def test_single_look_design_needs_no_extra_sample():
    design = seq.sequential_design([1.0])

    assert design.inflation_factor == pytest.approx(1.0, abs=1e-5)


# -- decisions and intervals -----------------------------------------------------------------


def test_evaluate_looks_reports_the_first_crossing():
    boundaries = seq.sequential_boundaries(FIVE_LOOKS)

    none = seq.evaluate_looks([2.5, 2.5, 2.5], boundaries)
    negative = seq.evaluate_looks([0.0, -3.4, 5.0], boundaries)
    positive = seq.evaluate_looks([4.9], boundaries)

    assert none == seq.LooksDecision(False, None, None, None)
    assert negative == seq.LooksDecision(True, 2, 0.4, "negative")
    assert positive == seq.LooksDecision(True, 1, 0.2, "positive")


def test_repeated_intervals_use_each_looks_boundary():
    boundaries = seq.sequential_boundaries(FIVE_LOOKS)

    first, second = seq.repeated_confidence_intervals([0.01, 0.02], [0.004, 0.0], boundaries)

    assert first.lower == pytest.approx(0.01 - boundaries.z_bounds[0] * 0.004)
    assert first.upper == pytest.approx(0.01 + boundaries.z_bounds[0] * 0.004)
    assert (second.lower, second.upper) == (0.02, 0.02)


def test_repeated_intervals_cover_the_truth_at_all_looks_together():
    drift, n_paths = 2.0, 50_000
    boundaries = seq.sequential_boundaries(FIVE_LOOKS, spending="pocock")
    paths = simulate_z_paths(n_paths, FIVE_LOOKS, seed=SEED, drift=drift)
    t = np.array(FIVE_LOOKS)
    # The effect estimate is B(t) / t with standard error 1 / sqrt(t); its true value is drift.
    estimates, errors = paths.z / np.sqrt(t), 1.0 / np.sqrt(t)
    half = np.array(boundaries.z_bounds) * errors

    coverage = np.all(np.abs(estimates - drift) < half, axis=1).mean()

    assert coverage == pytest.approx(0.95, abs=4 * np.sqrt(0.05 * 0.95 / n_paths))


# -- mSPRT -----------------------------------------------------------------------------------


def test_msprt_bound_is_where_the_mixture_ratio_reaches_one_over_alpha():
    t, tau = np.array(even(5)), 2.8
    z = np.array(seq.msprt_z_bounds(t, tau))
    v = tau**2 * t

    ratio = np.exp(v * z**2 / (2 * (1 + v))) / np.sqrt(1 + v)

    np.testing.assert_allclose(ratio, 20.0, rtol=1e-12)


def test_msprt_false_alarm_rate_stays_below_alpha():
    bounds = seq.msprt_z_bounds(even(28), mixing_sd=2.8)

    assert seq.crossing_probabilities(even(28), bounds).total < 0.05
    assert seq.msprt_z_bounds((1e-4, 1.0), 2.8)[0] == seq.MAX_Z_BOUND


# -- invalid input ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fractions",
    [(), (0.0, 1.0), (0.5, 0.5), (0.6, 0.4), (0.5, 0.50001), (0.5, float("nan")), (0.5, 1.01)],
)
def test_bad_schedules_are_rejected(fractions):
    with pytest.raises(ValueError):
        seq.sequential_boundaries(fractions)


def test_looking_past_the_maximum_sample_is_explained():
    with pytest.raises(ValueError, match="maximum sample size was exceeded"):
        seq.sequential_boundaries((0.5, 1.2))


@pytest.mark.parametrize(
    "call",
    [
        lambda b: seq.sequential_boundaries((1.0,), alpha=0.0),
        lambda b: seq.sequential_boundaries((1.0,), spending="haybittle"),
        lambda b: seq.sequential_boundaries((0.5, 1.0), spending=lambda t, a: a * (1.5 - t)),
        lambda b: seq.crossing_probabilities((0.5, 1.0), (2.0,)),
        lambda b: seq.crossing_probabilities((1.0,), (0.0,)),
        lambda b: seq.crossing_probabilities((1.0,), (2.0,), drift=float("inf")),
        lambda b: seq.drift_for_power((1.0,), (1.96,), 0.01),
        lambda b: seq.drift_for_power((1.0,), (float("inf"),), 0.8),
        lambda b: seq.sequential_design((0.5, 0.8)),
        lambda b: seq.evaluate_looks([], b),
        lambda b: seq.evaluate_looks([float("nan")], b),
        lambda b: seq.repeated_confidence_intervals([], [], b),
        lambda b: seq.repeated_confidence_intervals([0.1], [0.1, 0.2], b),
        lambda b: seq.repeated_confidence_intervals([0.1], [-0.1], b),
        lambda b: seq.msprt_z_bounds((1.0,), mixing_sd=0.0),
    ],
)
def test_bad_arguments_are_rejected(call):
    boundaries = seq.sequential_boundaries(FIVE_LOOKS)

    with pytest.raises(ValueError):
        call(boundaries)


# -- simulation ------------------------------------------------------------------------------

SCHEDULES = {"k5": even(5), "k7": even(7), "k14": even(14), "k28": even(28), "uneven": UNEVEN}


@pytest.mark.parametrize("spending", SPENDINGS)
def test_type_one_error_in_a_quick_simulation(spending):
    n_paths = 40_000
    bounds = seq.sequential_boundaries(UNEVEN, spending=spending).z_bounds
    paths = simulate_z_paths(n_paths, UNEVEN, seed=SEED)

    rate = rejection_rate(paths, bounds)

    assert rate == pytest.approx(0.05, abs=4 * np.sqrt(0.05 * 0.95 / n_paths))


@pytest.mark.slow
@pytest.mark.parametrize("spending", SPENDINGS)
@pytest.mark.parametrize("name", SCHEDULES)
def test_type_one_error_with_200000_runs(name, spending):
    fractions = SCHEDULES[name]
    bounds = seq.sequential_boundaries(fractions, spending=spending).z_bounds
    paths = simulate_z_paths(200_000, fractions, seed=SEED)

    assert 0.0485 <= rejection_rate(paths, bounds) <= 0.0515
