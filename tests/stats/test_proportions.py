import itertools
import math

import numpy as np
import pytest
from scipy.stats import norm
from statsmodels.stats import proportion as sm

from explab.stats.proportions import MIN_CELL_COUNT, compare_proportions

SEED = 20261224
DRAWS = 20_000

SIZES = [(100, 100), (1000, 1000), (5000, 900), (200_000, 35_000), (10**7, 10**7)]
RATES = [(0.02, 0.025), (0.3, 0.27), (0.5, 0.5), (0.9, 0.95), (0.022, 0.04)]
ALPHAS = [0.05, 0.01, 0.1]


def compare(control, treatment, **kwargs):
    """Both arguments are (conversions, users)."""
    return compare_proportions(
        control_conversions=control[0],
        control_users=control[1],
        treatment_conversions=treatment[0],
        treatment_users=treatment[1],
        **kwargs,
    )


GRID = [
    ((round(p_c * n_c), n_c), (round(p_t * n_t), n_t), alpha)
    for (n_c, n_t), (p_c, p_t), alpha in itertools.product(SIZES, RATES, ALPHAS)
]


def test_grid_is_large_enough():
    assert len(GRID) >= 50


@pytest.mark.parametrize("control,treatment,alpha", GRID)
def test_matches_statsmodels_unpooled_wald(control, treatment, alpha):
    ours = compare(control, treatment, alpha=alpha)
    counts = (treatment[0], treatment[1], control[0], control[1])

    wald = sm.test_proportions_2indep(*counts, method="wald", compare="diff", correction=False)
    np.testing.assert_allclose(ours.z, wald.statistic, rtol=1e-8)
    np.testing.assert_allclose(ours.p_value, wald.pvalue, rtol=1e-8)

    difference = sm.confint_proportions_2indep(*counts, method="wald", compare="diff", alpha=alpha)
    np.testing.assert_allclose(ours.difference_ci, difference, rtol=1e-8)

    ratio = sm.confint_proportions_2indep(*counts, method="log", compare="ratio", alpha=alpha)
    np.testing.assert_allclose(np.add(ours.relative_lift_ci, 1), ratio, rtol=1e-8)


def test_pooled_z_test_differs_only_through_its_standard_error():
    control, treatment = (100, 5000), (60, 900)
    ours = compare(control, treatment)
    pooled_z, _ = sm.proportions_ztest([treatment[0], control[0]], [treatment[1], control[1]])
    rate = (100 + 60) / 5900
    pooled_se = math.sqrt(rate * (1 - rate) * (1 / 5000 + 1 / 900))
    np.testing.assert_allclose(pooled_z, ours.difference / pooled_se, rtol=1e-8)
    assert abs(pooled_z - ours.z) > 0.1


def test_swapping_groups_flips_the_sign():
    a, b = (120, 4000), (150, 3000)
    ab, ba = compare(a, b), compare(b, a)
    assert ba.difference == -ab.difference
    assert ba.z == -ab.z
    assert ba.p_value == ab.p_value
    assert ba.standard_error == ab.standard_error
    np.testing.assert_allclose(ba.difference_ci, (-ab.difference_ci[1], -ab.difference_ci[0]))
    np.testing.assert_allclose(1 + ba.relative_lift, 1 / (1 + ab.relative_lift))


def test_four_times_the_sample_halves_the_standard_error():
    one = compare((120, 4000), (150, 3000))
    four = compare((480, 16000), (600, 12000))
    np.testing.assert_allclose(four.standard_error, one.standard_error / 2, rtol=1e-12)
    np.testing.assert_allclose(four.log_ratio_se, one.log_ratio_se / 2, rtol=1e-12)


@pytest.mark.parametrize("treatment_conversions", [100, 118, 119, 125, 126, 140, 82, 83])
def test_interval_covers_zero_exactly_when_p_is_at_least_alpha(treatment_conversions):
    result = compare((100, 2000), (treatment_conversions, 1600))
    low, high = result.difference_ci
    assert (low <= 0 <= high) == (result.p_value >= 0.05)


def test_critical_value_replaces_the_normal_quantile():
    result = compare((100, 2000), (130, 2000), critical_value=4.877)
    half = 4.877 * result.standard_error
    np.testing.assert_allclose(
        result.difference_ci, (result.difference - half, result.difference + half)
    )
    assert result.critical_value == 4.877
    assert result.p_value == compare((100, 2000), (130, 2000)).p_value


def assert_no_nan(result):
    for value in vars(result).values():
        for item in value if isinstance(value, tuple) else (value,):
            if isinstance(item, float):
                assert math.isfinite(item)


@pytest.mark.parametrize(
    "control,treatment",
    [((0, 500), (0, 500)), ((500, 500), (500, 500)), ((0, 500), (500, 500)), ((0, 1), (1, 1))],
)
def test_no_variation_gives_no_test_and_no_interval(control, treatment):
    result = compare(control, treatment)
    assert result.standard_error == 0
    assert result.z is None and result.p_value is None and result.difference_ci is None
    assert result.relative_lift_ci is None
    assert not result.reliable
    assert "no_variation" in result.warnings
    assert_no_nan(result)


def test_zero_control_conversions_leaves_relative_lift_undefined():
    result = compare((0, 1000), (20, 1000))
    assert result.relative_lift is None and result.relative_lift_ci is None
    assert result.p_value is not None
    assert not result.reliable
    assert "relative_lift_undefined" in result.warnings
    assert_no_nan(result)


def test_zero_treatment_conversions_gives_lift_minus_one_without_interval():
    result = compare((20, 1000), (0, 1000))
    assert result.relative_lift == -1
    assert result.relative_lift_ci is None and result.log_ratio_se is None
    assert not result.reliable
    assert_no_nan(result)


def test_full_conversion_in_one_group():
    result = compare((90, 100), (100, 100))
    assert result.difference == pytest.approx(0.1)
    assert result.difference_ci is not None
    assert "small_cell_count" in result.warnings
    assert_no_nan(result)


def test_reliability_flag_switches_at_the_named_threshold():
    ok = compare((MIN_CELL_COUNT, 1000), (MIN_CELL_COUNT, 1000))
    low = compare((MIN_CELL_COUNT - 1, 1000), (MIN_CELL_COUNT, 1000))
    assert ok.reliable and ok.warnings == ()
    assert not low.reliable and low.warnings == ("small_cell_count",)


def test_huge_and_very_unbalanced_groups_stay_finite():
    assert_no_nan(compare((2 * 10**10, 10**12), (2 * 10**10 + 10**6, 10**12)))
    result = compare((1, 2), (3000, 10**9))
    assert_no_nan(result)
    assert result.p_value is not None and not result.reliable


def test_numpy_integers_are_accepted():
    assert compare((np.int64(10), np.int64(100)), (np.int32(20), np.int32(100))).reliable


@pytest.mark.parametrize(
    "control,treatment,kwargs,name",
    [
        ((-1, 10), (1, 10), {}, "control_conversions"),
        ((11, 10), (1, 10), {}, "control_conversions"),
        ((1, 0), (1, 10), {}, "control_users"),
        ((1, 10), (1.5, 10), {}, "treatment_conversions"),
        ((1, 10), (1, 10.0), {}, "treatment_users"),
        ((1, 10), (11, 10), {}, "treatment_conversions"),
        ((True, 10), (1, 10), {}, "control_conversions"),
        ((1, 10), (1, 10), {"alpha": 0.0}, "alpha"),
        ((1, 10), (1, 10), {"alpha": float("nan")}, "alpha"),
        ((1, 10), (1, 10), {"critical_value": -1.0}, "critical_value"),
        ((1, 10), (1, 10), {"critical_value": float("inf")}, "critical_value"),
    ],
)
def test_rejects_nonsense(control, treatment, kwargs, name):
    with pytest.raises(ValueError, match=name):
        compare(control, treatment, **kwargs)


def coverage(rate_c, rate_t, n_c, n_t):
    """Share of simulated experiments whose 95% intervals cover the truth.

    A missing interval counts as not covering.
    """
    rng = np.random.default_rng(SEED)
    pairs = zip(
        rng.binomial(n_c, rate_c, DRAWS).tolist(),
        rng.binomial(n_t, rate_t, DRAWS).tolist(),
        strict=True,
    )
    hit_difference = hit_lift = 0
    cache = {}
    for pair in pairs:
        if pair not in cache:
            cache[pair] = compare((pair[0], n_c), (pair[1], n_t))
        result = cache[pair]
        if result.difference_ci is not None:
            low, high = result.difference_ci
            hit_difference += low <= rate_t - rate_c <= high
        if result.relative_lift_ci is not None:
            low, high = result.relative_lift_ci
            hit_lift += low <= rate_t / rate_c - 1 <= high
    return hit_difference / DRAWS, hit_lift / DRAWS


@pytest.mark.slow
@pytest.mark.parametrize(
    "rate_c,rate_t,n_c,n_t",
    [
        (0.02236, 0.024596, 71_981, 71_981),
        (0.3, 0.33, 2000, 2000),
        (0.02236, 0.024596, 40_964, 232_129),
    ],
)
def test_coverage_with_large_samples(rate_c, rate_t, n_c, n_t):
    difference, lift = coverage(rate_c, rate_t, n_c, n_t)
    print(f"coverage difference={difference:.4f} lift={lift:.4f}")
    assert 0.945 <= difference <= 0.955
    assert 0.945 <= lift <= 0.955


def test_small_sample_is_flagged():
    """With about 4 conversions per group the normal approximation is poor.

    Coverage is recorded, not required to reach 95%.
    """
    difference, lift = coverage(0.02, 0.02, 200, 200)
    print(f"small sample coverage difference={difference:.4f} lift={lift:.4f}")
    assert not compare((4, 200), (4, 200)).reliable
    assert 0.85 <= difference <= 1
    assert 0.85 <= lift <= 1


def test_default_critical_value():
    assert compare((100, 2000), (130, 2000)).critical_value == pytest.approx(norm.isf(0.025))
