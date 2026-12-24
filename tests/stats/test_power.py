import itertools
import math

import numpy as np
import pytest
from scipy.stats import norm
from statsmodels.stats import power as sm_power
from statsmodels.stats import proportion as sm

from explab.stats.power import achieved_power, minimum_detectable_effect, sample_size
from explab.stats.proportions import compare_proportions

SEED = 20261224
DRAWS = 20_000

BASELINES = [0.00345, 0.02236, 0.2, 0.5, 0.9]
LIFTS = [-0.2, -0.05, 0.05, 0.1]
SHARES = [0.5, 0.85, 0.1]
GRID = list(itertools.product(BASELINES, LIFTS, SHARES))


def reference_std(p_c, p_t, share):
    k = share / (1 - share)
    return math.sqrt(p_c * (1 - p_c) + p_t * (1 - p_t) / k)


def test_grid_is_large_enough():
    assert len(GRID) >= 50


@pytest.mark.parametrize("baseline,lift,share", GRID)
def test_sample_size_and_power_match_statsmodels(baseline, lift, share):
    treatment = baseline * (1 + lift)
    std = reference_std(baseline, treatment, share)
    delta = abs(treatment - baseline)
    ours = sample_size(baseline_rate=baseline, relative_mde=lift, treatment_share=share)
    reference = sm_power.normal_sample_size_one_tail(delta, 0.8, 0.025, std, std)
    np.testing.assert_allclose(ours.exact_control_users, reference, rtol=1e-8)
    assert ours.control_users == math.ceil(reference)

    n_c, n_t = ours.control_users, ours.treatment_users
    se = math.sqrt(baseline * (1 - baseline) / n_c + treatment * (1 - treatment) / n_t)
    got = achieved_power(
        baseline_rate=baseline, relative_mde=lift, control_users=n_c, treatment_users=n_t
    )
    expected = sm_power.normal_power_het(delta / se, 1, 0.025, alternative="larger")
    np.testing.assert_allclose(got.power, expected, rtol=1e-8)
    assert got.power >= 0.8


def test_documented_example():
    ten = sample_size(baseline_rate=0.02236, relative_mde=0.10)
    five = sample_size(baseline_rate=0.02236, relative_mde=0.05)
    # The worked example quotes the nearest integer; the function rounds up.
    assert round(ten.exact_control_users) == 71_980
    assert round(five.exact_control_users) == 281_238
    assert (ten.control_users, ten.treatment_users) == (71_981, 71_981)
    assert (five.control_users, five.treatment_users) == (281_239, 281_239)


def test_unequal_split_costs_about_1_9_times_as_many_people():
    even = sample_size(baseline_rate=0.02236, relative_mde=0.10)
    skew = sample_size(baseline_rate=0.02236, relative_mde=0.10, treatment_share=0.85)
    assert skew.total_users / even.total_users == pytest.approx(1.9, abs=0.05)
    assert skew.treatment_users / skew.control_users == pytest.approx(0.85 / 0.15, rel=1e-3)


def test_statsmodels_two_proportion_solver_uses_a_pooled_null_variance():
    p_c, p_t = 0.2, 0.24
    theirs = sm.samplesize_proportions_2indep_onetail(diff=p_t - p_c, prop2=p_c, power=0.8)
    pooled = (p_c + p_t) / 2
    std_null = math.sqrt(2 * pooled * (1 - pooled))
    std_alt = reference_std(p_c, p_t, 0.5)
    rebuilt = sm_power.normal_sample_size_one_tail(p_t - p_c, 0.8, 0.025, std_null, std_alt)
    np.testing.assert_allclose(theirs, rebuilt, rtol=1e-8)
    ours = sample_size(baseline_rate=p_c, absolute_mde=p_t - p_c).exact_control_users
    assert abs(theirs - ours) > 0.5


def test_cohens_h_is_a_different_approximation():
    p_c, p_t = 0.02, 0.04
    h = 2 * (math.asin(math.sqrt(p_t)) - math.asin(math.sqrt(p_c)))
    theirs = sm_power.NormalIndPower().solve_power(effect_size=h, alpha=0.05, power=0.8)
    ours = sample_size(baseline_rate=p_c, absolute_mde=p_t - p_c).exact_control_users
    assert theirs == pytest.approx(ours, rel=0.05)
    assert abs(theirs - ours) > 1


def test_relative_and_absolute_mde_are_the_same_request():
    a = sample_size(baseline_rate=0.2, relative_mde=0.1)
    b = sample_size(baseline_rate=0.2, absolute_mde=0.2 * 0.1)
    assert a.control_users == b.control_users
    assert a.absolute_mde == pytest.approx(b.absolute_mde)
    assert b.relative_mde == pytest.approx(0.1)


@pytest.mark.parametrize("baseline,lift,share", GRID)
def test_round_trip_sample_size_mde_sample_size(baseline, lift, share):
    first = sample_size(baseline_rate=baseline, relative_mde=lift, treatment_share=share)
    back = minimum_detectable_effect(
        baseline_rate=baseline,
        control_users=first.control_users,
        treatment_users=first.treatment_users,
        direction="increase" if lift > 0 else "decrease",
    )
    # Rounding the sample up can only make the detectable effect a little smaller.
    assert np.sign(back.absolute_mde) == np.sign(lift)
    assert abs(back.relative_mde) <= abs(lift) * (1 + 1e-9)
    assert back.relative_mde == pytest.approx(lift, rel=0.02)
    again = sample_size(
        baseline_rate=baseline,
        absolute_mde=back.absolute_mde,
        treatment_share=first.treatment_users / first.total_users,
    )
    assert again.control_users == first.control_users
    assert again.treatment_users == pytest.approx(first.treatment_users, abs=1)


def test_mde_is_none_when_the_sample_is_too_small_for_any_effect():
    result = minimum_detectable_effect(baseline_rate=0.5, control_users=3, treatment_users=3)
    assert result.absolute_mde is None and result.relative_mde is None
    assert result.treatment_rate is None


def test_sequential_inflation_scales_the_sample_and_is_undone_by_the_inverses():
    plain = sample_size(baseline_rate=0.1, relative_mde=0.1)
    inflated = sample_size(baseline_rate=0.1, relative_mde=0.1, sequential_inflation=1.03)
    assert inflated.exact_control_users == pytest.approx(1.03 * plain.exact_control_users)
    sizes = {
        "control_users": inflated.control_users,
        "treatment_users": inflated.treatment_users,
        "sequential_inflation": 1.03,
    }
    back = minimum_detectable_effect(baseline_rate=0.1, **sizes)
    assert back.relative_mde == pytest.approx(0.1, rel=1e-4)
    assert achieved_power(baseline_rate=0.1, relative_mde=0.1, **sizes).power == pytest.approx(
        0.8, abs=1e-4
    )


def test_duration_is_rounded_up_to_whole_weeks():
    base = sample_size(baseline_rate=0.02236, relative_mde=0.10)
    assert base.duration_weeks is None and base.duration_days is None
    result = sample_size(baseline_rate=0.02236, relative_mde=0.10, users_per_day=10_000)
    assert (result.duration_weeks, result.duration_days) == (3, 21)  # 143,962 / 10,000 = 14.4
    exact = sample_size(
        baseline_rate=0.02236, relative_mde=0.10, users_per_day=result.total_users / 14
    )
    assert exact.duration_days == 14
    assert sample_size(baseline_rate=0.5, relative_mde=0.5, users_per_day=10**9).duration_days == 7


@pytest.mark.parametrize(
    "kwargs,name",
    [
        ({"baseline_rate": 0.0}, "baseline_rate"),
        ({"baseline_rate": 1.0}, "baseline_rate"),
        ({"baseline_rate": float("nan")}, "baseline_rate"),
        ({"relative_mde": None}, "exactly one"),
        ({"absolute_mde": 0.01}, "exactly one"),
        ({"relative_mde": 0.0}, "relative_mde"),
        ({"relative_mde": 20.0}, "relative_mde"),
        ({"relative_mde": -1.0}, "relative_mde"),
        ({"relative_mde": None, "absolute_mde": -0.5}, "absolute_mde"),
        ({"alpha": 1.0}, "alpha"),
        ({"power": 0.05}, "power"),
        ({"power": 1.0}, "power"),
        ({"treatment_share": 0.0}, "treatment_share"),
        ({"treatment_share": 1.0}, "treatment_share"),
        ({"users_per_day": 0}, "users_per_day"),
        ({"users_per_day": float("inf")}, "users_per_day"),
        ({"sequential_inflation": 0.9}, "sequential_inflation"),
    ],
)
def test_sample_size_rejects_nonsense(kwargs, name):
    arguments = {"baseline_rate": 0.1, "relative_mde": 0.1} | kwargs
    with pytest.raises(ValueError, match=name):
        sample_size(**arguments)


def test_inverse_functions_reject_nonsense():
    with pytest.raises(ValueError, match="control_users"):
        minimum_detectable_effect(baseline_rate=0.1, control_users=0, treatment_users=10)
    with pytest.raises(ValueError, match="direction"):
        minimum_detectable_effect(
            baseline_rate=0.1, control_users=10, treatment_users=10, direction="up"
        )
    with pytest.raises(ValueError, match="treatment_users"):
        achieved_power(baseline_rate=0.1, relative_mde=0.1, control_users=10, treatment_users=2.5)


@pytest.mark.slow
@pytest.mark.parametrize(
    "baseline,lift,share",
    [(0.02236, 0.10, 0.5), (0.02236, 0.10, 0.85), (0.2, -0.05, 0.5)],
)
def test_simulated_power_is_close_to_the_target(baseline, lift, share):
    plan = sample_size(baseline_rate=baseline, relative_mde=lift, treatment_share=share)
    rng = np.random.default_rng(SEED)
    control = rng.binomial(plan.control_users, baseline, DRAWS)
    treatment = rng.binomial(plan.treatment_users, plan.treatment_rate, DRAWS)
    detected = 0
    for x_c, x_t in zip(control.tolist(), treatment.tolist(), strict=True):
        result = compare_proportions(
            control_conversions=x_c,
            control_users=plan.control_users,
            treatment_conversions=x_t,
            treatment_users=plan.treatment_users,
        )
        detected += result.p_value < 0.05 and np.sign(result.difference) == np.sign(lift)
    rate = detected / DRAWS
    error = math.sqrt(0.8 * 0.2 / DRAWS)
    print(f"power baseline={baseline} lift={lift} share={share} rate={rate:.4f} mc_se={error:.4f}")
    assert abs(rate - 0.8) < 0.01


def test_zero_effect_power_is_half_alpha():
    result = achieved_power(
        baseline_rate=0.1, absolute_mde=1e-12, control_users=1000, treatment_users=1000
    )
    assert result.power == pytest.approx(norm.sf(norm.isf(0.025)), rel=1e-6)
