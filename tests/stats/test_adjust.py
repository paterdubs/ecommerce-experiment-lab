import math

import numpy as np
import pytest
import statsmodels.api as sm

from explab.stats.adjust import cuped, lin_regression
from explab.stats.iv import intention_to_treat
from explab.stats.moments import Moments

SEED = 20261224
COVERAGE_REPS = 20_000
NAMES = ("x1", "x2", "y")
FEATURES = ("x1", "x2")
TAU = 0.3
SLOPES_CONTROL = np.array([1.0, 0.5])
SLOPES_TREATMENT = np.array([2.0, -0.5])


def world(rng, shape, share=0.7):
    """Heteroskedastic outcomes whose slopes differ between the arms; the effect is TAU."""
    x = rng.standard_normal((*shape, 2))
    z = rng.random(shape) < share
    noise = rng.standard_normal(shape)
    y_control = x @ SLOPES_CONTROL + noise * (0.5 + np.abs(x[..., 0]))
    y_treatment = TAU + x @ SLOPES_TREATMENT + noise * (1.0 + np.abs(x[..., 1]))
    return x, z, np.where(z, y_treatment, y_control)


def draw(n=200, seed=1, share=0.7):
    x, z, y = world(np.random.default_rng(seed), (n,), share)
    return x, z, y


def arms(x, z, y, names=NAMES):
    data = np.column_stack([x, y])
    return Moments.from_array(data[z], names), Moments.from_array(data[~z], names)


def interacted_ols(x, z, y, cov_type="HC2"):
    centred = x - x.mean(axis=0)
    design = np.column_stack([np.ones(len(y)), z, centred, centred * z[:, None]])
    return sm.OLS(y, design).fit(cov_type=cov_type)


# --- agreement with statsmodels -----------------------------------------------------------


@pytest.mark.parametrize("n", [30, 500])
def test_cuped_is_ols_with_the_covariate(n):
    x, z, y = draw(n)
    result = cuped(*arms(x, z, y), "y", "x1")
    ancova = sm.OLS(y, np.column_stack([np.ones(n), z, x[:, 0]])).fit()
    assert result.estimate == pytest.approx(ancova.params[1], rel=1e-8)
    theta = result.coefficients_control[0]
    assert theta == pytest.approx(ancova.params[2], rel=1e-8)
    adjusted = sm.OLS(y - theta * x[:, 0], sm.add_constant(z * 1.0)).fit(cov_type="HC2")
    assert result.standard_error == pytest.approx(adjusted.bse[1], rel=1e-8)


@pytest.mark.parametrize("n", [40, 500])
def test_lin_estimate_is_the_treatment_coefficient_of_interacted_ols(n):
    x, z, y = draw(n)
    result = lin_regression(*arms(x, z, y), "y", FEATURES)
    ols = interacted_ols(x, z, y)
    assert result.estimate == pytest.approx(ols.params[1], rel=1e-8)
    np.testing.assert_allclose(result.coefficients_control, ols.params[2:4], rtol=1e-8)
    np.testing.assert_allclose(result.coefficients_treatment, ols.params[2:4] + ols.params[4:6])


@pytest.mark.parametrize("n", [40, 500])
def test_lin_fixed_mean_error_is_the_classical_error_of_each_arm(n):
    x, z, y = draw(n)
    result = lin_regression(*arms(x, z, y), "y", FEATURES)
    variance = 0.0
    for arm in (z, ~z):
        design = sm.add_constant(x[arm] - x.mean(axis=0))
        variance += sm.OLS(y[arm], design).fit().bse[0] ** 2
    assert result.standard_error_fixed_mean == pytest.approx(math.sqrt(variance), rel=1e-8)


def test_lin_full_error_adds_the_uncertainty_of_the_overall_mean():
    x, z, y = draw(300)
    result = lin_regression(*arms(x, z, y), "y", FEATURES)
    gap = np.subtract(result.coefficients_treatment, result.coefficients_control)
    extra = gap @ np.cov(x, rowvar=False) @ gap / len(y)
    assert result.standard_error**2 - result.standard_error_fixed_mean**2 == pytest.approx(
        extra, rel=1e-8
    )


def relative_gap_to_hc2(x, z, y):
    result = lin_regression(*arms(x, z, y), "y", FEATURES)
    return result.standard_error_fixed_mean / interacted_ols(x, z, y).bse[1] - 1


def test_fixed_mean_error_approaches_hc2_only_in_large_random_experiments():
    """Not identical: HC needs fourth moments. The gap closes as n grows."""
    typical = {
        n: np.mean([abs(relative_gap_to_hc2(*draw(n, SEED + i))) for i in range(40)])
        for n in (100, 1000, 10_000)
    }
    print("\nmean |se_fixed / HC2 - 1|:", typical)
    assert typical[100] > 1e-3
    assert typical[10_000] < typical[1000] < typical[100]
    assert typical[10_000] < 0.01


def test_fixed_mean_error_departs_from_hc2_when_groups_are_not_balanced():
    rng = np.random.default_rng(SEED)
    x, z, y = world(rng, (20_000,))
    keep = z | (rng.random(z.size) < 1 / (1 + np.exp(-3 * x[:, 0])))  # control is selected
    gap = relative_gap_to_hc2(x[keep], z[keep], y[keep])
    print(f"\nunbalanced groups: se_fixed / HC2 - 1 = {gap:.3f}")
    assert abs(gap) > 0.05


# --- properties ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "adjust",
    [lambda t, c: cuped(t, c, "y", "x1"), lambda t, c: lin_regression(t, c, "y", FEATURES)],
)
def test_swapping_groups_flips_the_sign_and_keeps_the_error(adjust):
    t, c = arms(*draw())
    forward, backward = adjust(t, c), adjust(c, t)
    assert backward.estimate == pytest.approx(-forward.estimate, rel=1e-12)
    assert backward.standard_error == pytest.approx(forward.standard_error, rel=1e-12)


def test_variance_reduction_compares_with_the_unadjusted_difference():
    x, z, y = draw(2000)
    t, c = arms(x, z, y)
    result = lin_regression(t, c, "y", FEATURES)
    plain = intention_to_treat(t, c, "y")
    assert result.unadjusted == plain
    assert result.variance_reduction == pytest.approx(
        1 - (result.standard_error / plain.standard_error) ** 2, abs=1e-15
    )
    assert result.variance_reduction > 0.2


def test_units_of_a_feature_do_not_matter():
    x, z, y = draw(300)
    base = lin_regression(*arms(x, z, y), "y", FEATURES)
    scaled = lin_regression(*arms(x * [1e6, 1e-4] + [3e6, 0], z, y), "y", FEATURES)
    assert scaled.features_used == FEATURES
    assert scaled.estimate == pytest.approx(base.estimate, rel=1e-8)
    assert scaled.standard_error == pytest.approx(base.standard_error, rel=1e-8)


def test_without_usable_features_lin_is_the_plain_difference():
    t, c = arms(*draw())
    result = lin_regression(t, c, "y", ())
    plain = result.unadjusted
    assert result.estimate == pytest.approx(plain.estimate, rel=1e-12)
    assert result.standard_error == pytest.approx(plain.standard_error, rel=1e-12)


# --- degenerate features ------------------------------------------------------------------


def with_extra(x, z, y, extra, name="extra"):
    return arms(np.column_stack([x, extra]), z, y, ("x1", "x2", name, "y"))


@pytest.mark.parametrize(
    "extra",
    [
        lambda x, z: np.full(len(x), 10.5),  # constant everywhere
        lambda x, z: z * 1.0 + 5,  # constant inside each arm, different between them
        lambda x, z: np.where(z, x[:, 0], 0.0),  # constant in control only
        lambda x, z: 2 * x[:, 0] - 3 * x[:, 1] + 7,  # collinear
        lambda x, z: x[:, 0] + 1e-7 * np.sin(np.arange(len(x))),  # nearly collinear
    ],
)
def test_unidentified_features_are_dropped(extra):
    x, z, y = draw(300)
    clean = lin_regression(*arms(x, z, y), "y", FEATURES)
    result = lin_regression(*with_extra(x, z, y, extra(x, z)), "y", (*FEATURES, "extra"))
    assert result.features_dropped == ("extra",)
    assert "features_dropped" in result.warnings and not result.reliable
    assert result.estimate == pytest.approx(clean.estimate, rel=1e-9)
    assert result.standard_error == pytest.approx(clean.standard_error, rel=1e-9)


def test_cuped_with_a_constant_covariate_leaves_the_difference_alone():
    x, z, y = draw()
    result = cuped(*with_extra(x, z, y, np.full(len(y), 5.0)), "y", "extra")
    assert result.estimate == result.unadjusted.estimate
    assert result.standard_error == pytest.approx(result.unadjusted.standard_error, rel=1e-12)
    assert result.features_dropped == ("extra",) and "constant_covariate" in result.warnings


@pytest.mark.parametrize("value", [0.0, 1.0])
def test_constant_outcome_gives_no_interval(value):
    x, z, y = draw()
    t, c = arms(x, z, np.full(len(y), value))
    for result in (cuped(t, c, "y", "x1"), lin_regression(t, c, "y", FEATURES)):
        assert result.estimate == 0
        assert result.standard_error is None and result.ci is None
        assert result.variance_reduction is None and "no_variation" in result.warnings


def test_too_few_people():
    x, z, y = draw(40)
    t, c = arms(x[:12], np.arange(12) < 9, y[:12])  # 3 people for 2 slopes and an intercept
    result = lin_regression(t, c, "y", FEATURES)
    assert result.standard_error is None and "too_few_people" in result.warnings
    one = Moments.from_array(np.ones((1, 3)), NAMES)
    assert cuped(t, one, "y", "x1").standard_error is None
    with pytest.raises(ValueError, match="at least two"):
        lin_regression(t, one, "y", FEATURES)


@pytest.mark.parametrize("name", ["exposure", "visit", "conversion", "y"])
def test_post_assignment_columns_cannot_be_features(name):
    t, c = arms(*draw(), ("x1", "x2", "y"))
    with pytest.raises(ValueError, match="before assignment"):
        cuped(t, c, "y", name)
    with pytest.raises(ValueError, match="before assignment"):
        lin_regression(t, c, "y", ("x1", name))


def test_bad_features_are_rejected():
    t, c = arms(*draw())
    with pytest.raises(ValueError, match="repeat"):
        lin_regression(t, c, "y", ("x1", "x1"))
    with pytest.raises(ValueError, match="unknown"):
        lin_regression(t, c, "y", ("x9",))
    with pytest.raises(ValueError, match="unknown"):
        cuped(t, c, "y", "x9")


# --- known answer -------------------------------------------------------------------------


def test_adjusted_estimates_hit_the_known_effect():
    x, z, y = draw(400_000, SEED)
    t, c = arms(x, z, y)
    for result in (cuped(t, c, "y", "x1"), lin_regression(t, c, "y", FEATURES)):
        assert abs(result.estimate - TAU) < 4 * result.standard_error
        assert 4 * result.standard_error < 0.05


def batched_arms(rng, reps, n):
    """Moments of both arms for `reps` experiments, summed all at once."""
    x, z, y = world(rng, (reps, n))
    data = np.concatenate([x, y[..., None]], axis=-1)
    stats = []
    for weight in (z, ~z):
        kept = data * weight[..., None]
        stats.append((weight.sum(1), kept.sum(1), np.einsum("rni,rnj->rij", kept, data)))
    for i in range(reps):
        yield tuple(Moments(NAMES, int(s[0][i]), s[1][i], s[2][i]) for s in stats)


@pytest.mark.slow
def test_interval_coverage():
    rng = np.random.default_rng(SEED)
    hits = dict.fromkeys(("cuped", "lin", "lin_fixed_mean"), 0)
    for _ in range(COVERAGE_REPS // 500):
        for t, c in batched_arms(rng, 500, 2000):
            one, full = cuped(t, c, "y", "x1"), lin_regression(t, c, "y", FEATURES)
            hits["cuped"] += one.ci[0] <= TAU <= one.ci[1]
            hits["lin"] += full.ci[0] <= TAU <= full.ci[1]
            hits["lin_fixed_mean"] += (
                abs(full.estimate - TAU) <= 1.959964 * full.standard_error_fixed_mean
            )
    rates = {name: count / COVERAGE_REPS for name, count in hits.items()}
    print("\ncoverage:", rates)
    assert 0.945 <= rates["cuped"] <= 0.955
    assert 0.945 <= rates["lin"] <= 0.955
    # Treating the overall mean as known is not enough when the slopes differ.
    assert rates["lin_fixed_mean"] < 0.945
