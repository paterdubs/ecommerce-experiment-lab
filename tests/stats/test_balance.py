import numpy as np
import pytest
from scipy.stats import chi2, ttest_ind
from statsmodels.stats.multivariate import test_mvmean_2indep as hotelling

from explab.simulate import simulate_diagnosis
from explab.stats import balance
from explab.stats.balance import (
    Diagnosis,
    LambdaSet,
    compare_groups,
    estimate_lambda,
    max_smd_reference,
)
from explab.stats.moments import Moments

SEED = 20261224
NAMES = ("a", "b", "c")
FEATURES = tuple(f"f{i}" for i in range(12))
N_DIAGNOSIS = 1_340_000  # about 200,000 control users at an 85/15 split


def table(x, names=NAMES):
    return Moments.from_array(x, names)


def draw(n, seed, shift=(0.0, 0.0, 0.0)):
    rng = np.random.default_rng(seed)
    mix = np.array([[1.0, 0.5, 0.2], [0.0, 1.0, 0.3], [0.0, 0.0, 2.0]])
    return rng.standard_normal((n, 3)) @ mix + np.asarray(shift)


def three_groups(seed=3, sizes=(1500, 9000, 2000)):
    """Person-level E, U, C with control a true mix of the two (lambda = 1)."""
    rng = np.random.default_rng(seed)
    e_shift = np.array([0.6, 0.4, 0.2])
    n_e, n_u, n_c = sizes
    e = draw(n_e, seed + 1, e_shift)
    u = draw(n_u, seed + 2)
    sees = rng.random(n_c) < n_e / (n_e + n_u)
    c = draw(n_c, seed + 3) + sees[:, None] * e_shift
    return e, u, c


def analyse(e, u, c, names=NAMES):
    return estimate_lambda(table(e, names), table(u, names), table(c, names))


# --- balance ----------------------------------------------------------------------------


def test_smd_matches_the_definition_on_person_data():
    a, b = draw(3000, 1, (0.1, 0, 0)), draw(700, 2)
    result = compare_groups(table(a), table(b))
    expected = (a.mean(0) - b.mean(0)) / np.sqrt((a.var(0, ddof=1) + b.var(0, ddof=1)) / 2)
    np.testing.assert_allclose(result.smd, expected, rtol=1e-9)
    assert result.max_abs_smd == np.abs(result.smd).max()
    assert result.max_feature == NAMES[np.argmax(np.abs(expected))]
    assert np.all(result.smd_low < result.smd) and np.all(result.smd < result.smd_high)
    assert (result.n_a, result.n_b, result.dof) == (3000, 700, 3)


def test_one_feature_joint_test_is_welch_t_squared():
    a, b = draw(800, 1, (0.1, 0, 0)), draw(500, 2)
    result = compare_groups(table(a), table(b), ["a"])
    welch = ttest_ind(a[:, 0], b[:, 0], equal_var=False)
    assert result.statistic == pytest.approx(welch.statistic**2, rel=1e-8)


def test_joint_test_matches_hotelling_for_equal_group_sizes():
    # With n_a = n_b the pooled and the separate-covariance forms are the same number.
    a, b = draw(900, 1, (0.1, -0.05, 0)), draw(900, 2)
    result = compare_groups(table(a), table(b))
    assert result.statistic == pytest.approx(hotelling(a, b).t2, rel=1e-8)
    assert result.p_value == pytest.approx(chi2.sf(result.statistic, 3))


def test_swapping_groups_and_changing_units():
    a, b = draw(1000, 1, (0.1, 0, 0)), draw(600, 2)
    base = compare_groups(table(a), table(b))
    swapped = compare_groups(table(b), table(a))
    np.testing.assert_allclose(swapped.smd, -base.smd)
    assert swapped.statistic == pytest.approx(base.statistic)
    scale, move = np.array([1000.0, 0.01, 3.0]), np.array([25.0, -4.0, 0.0])
    changed = compare_groups(table(a * scale + move), table(b * scale + move))
    np.testing.assert_allclose(changed.smd, base.smd, rtol=1e-6)
    assert changed.statistic == pytest.approx(base.statistic, rel=1e-6)


def test_duplicate_and_constant_features_do_not_add_degrees_of_freedom():
    a, b = draw(1000, 1, (0.1, 0, 0)), draw(600, 2)
    base = compare_groups(table(a), table(b))
    names = (*NAMES, "a_again", "seven")

    def extend(x):
        return table(np.column_stack([x, x[:, 0], np.full(len(x), 7.0)]), names)

    result = compare_groups(extend(a), extend(b))
    assert result.dof == 3
    assert result.statistic == pytest.approx(base.statistic, rel=1e-8)
    assert result.constant_features == ("seven",)
    assert result.smd[-1] == 0.0


def test_a_gap_that_chance_cannot_produce_is_infinite():
    a, b = draw(100, 1), draw(100, 2)
    # Constant inside each group, at different values.
    a[:, 0], b[:, 0] = 1.0, 2.0
    result = compare_groups(table(a), table(b))
    assert result.statistic == np.inf and result.p_value == 0.0
    assert result.smd[0] == -np.inf and result.max_feature == "a"
    # An exact linear relation that differs between the groups.
    a, b = draw(100, 1), draw(100, 2)
    a[:, 2], b[:, 2] = a[:, 0], b[:, 0] + 1.0
    assert compare_groups(table(a), table(b)).statistic == np.inf


def test_all_constant_and_too_small_groups():
    flat = table(np.ones((10, 3)))
    result = compare_groups(flat, flat)
    assert result.dof == 0 and result.statistic == 0.0 and np.isnan(result.p_value)
    with pytest.raises(ValueError, match="two people"):
        compare_groups(table(np.ones((1, 3))), flat)


def test_placebo_split_rejects_about_five_percent():
    rng = np.random.default_rng(SEED)
    x = draw(4000, 9)
    rejected = 0
    for _ in range(600):
        order = rng.permutation(len(x))
        halves = compare_groups(table(x[order[:2000]]), table(x[order[2000:]]))
        rejected += halves.p_value < 0.05
    assert abs(rejected / 600 - 0.05) < 3 * np.sqrt(0.05 * 0.95 / 600)


def test_max_smd_reference_against_random_splits():
    rng = np.random.default_rng(SEED)
    x = draw(3000, 9)
    observed = []
    for _ in range(2000):
        order = rng.permutation(len(x))
        halves = compare_groups(table(x[order[:2000]]), table(x[order[2000:]]))
        observed.append(halves.max_abs_smd)
    reference = max_smd_reference(table(x), 2000, 1000, rng=rng, observed=np.median(observed))
    assert reference.median == pytest.approx(np.median(observed), rel=0.05)
    assert reference.q95 == pytest.approx(np.quantile(observed, 0.95), rel=0.07)
    assert reference.q99 > reference.q95 > reference.median
    assert reference.p_value == pytest.approx(0.5, abs=0.05)


def test_max_smd_reference_one_feature_is_the_normal_quantile():
    rng = np.random.default_rng(SEED)
    reference = max_smd_reference(table(draw(500, 1)), 400, 100, rng=rng, features=["a"])
    assert reference.q95 == pytest.approx(1.959964 * np.sqrt(1 / 400 + 1 / 100), rel=0.02)
    assert reference.p_value is None
    with pytest.raises(ValueError):
        max_smd_reference(table(draw(500, 1)), 1, 100, rng=rng)


# --- lambda: building blocks ------------------------------------------------------------


def test_equations_from_moments_match_person_level_influence_values():
    e, u, c = three_groups()
    eq = balance._equations(table(e), table(u), table(c))
    n_t, n_c = len(e) + len(u), len(c)
    p = len(e) / n_t
    centre = c.mean(0)
    per_u = np.vstack([np.zeros_like(e), -(u - centre)])
    per_v = np.vstack([e - centre, np.zeros_like(u)])
    np.testing.assert_allclose(eq.g0, (1 - p) * (centre - u.mean(0)), rtol=1e-8)
    np.testing.assert_allclose(eq.h, p * (e.mean(0) - centre), rtol=1e-8)
    np.testing.assert_allclose(eq.g0, per_u.mean(0), rtol=1e-8)

    control = np.cov(c, rowvar=False) / n_c
    joint = np.cov(np.hstack([per_u, per_v]), rowvar=False, ddof=0) / n_t
    # Sample (n - 1) and population (n) divisors differ by about 1/n.
    np.testing.assert_allclose(eq.v00, (1 - p) ** 2 * control + joint[:3, :3], rtol=2e-3)
    np.testing.assert_allclose(eq.v11, p**2 * control + joint[3:, 3:], rtol=2e-3)
    np.testing.assert_allclose(eq.v01, -p * (1 - p) * control + joint[:3, 3:], rtol=2e-3)


@pytest.mark.parametrize(("dof", "x", "r"), [(2, 3.0, 2.0), (12, 8.0, 15.0), (12, 4.0, 500.0)])
def test_clr_p_value_matches_monte_carlo(dof, x, r):
    # Pick (S, K) whose CLR statistic equals x: with K = x, S = x the formula returns x.
    p = balance._clr_p_value(np.array([x]), np.array([x]), np.array([r]), dof)[0]
    rng = np.random.default_rng(SEED)
    a, b = rng.chisquare(1, 2_000_000), rng.chisquare(dof - 1, 2_000_000)
    s = a + b
    simulated = (s - r + np.sqrt((s - r) ** 2 + 4 * a * r)) / 2
    assert p == pytest.approx(np.mean(simulated > x), abs=1.5e-3)


def test_clr_p_value_limits():
    s, k_stat = np.array([20.0]), np.array([6.0])
    no_information = balance._clr_p_value(s, k_stat, np.array([0.0]), 12)[0]
    assert no_information == pytest.approx(chi2.sf(20.0, 12), rel=1e-8)
    strong = balance._clr_p_value(s, k_stat, np.array([1e9]), 12)[0]
    assert strong == pytest.approx(chi2.sf(6.0, 1), rel=1e-4)
    assert balance._clr_p_value(np.array([0.0]), np.array([0.0]), np.array([5.0]), 12)[0] == 1.0


def fieller(e, u, c, j, level):
    """Closed form for one feature: the roots of (g0 - l h)^2 = q Var(g0 - l h)."""
    eq = balance._equations(table(e), table(u), table(c))
    q = chi2.isf(1 - level, 1)
    a = eq.h[j] ** 2 - q * eq.v11[j, j]
    b = -2 * (eq.g0[j] * eq.h[j] - q * eq.v01[j, j])
    constant = eq.g0[j] ** 2 - q * eq.v00[j, j]
    return a, np.sort(np.roots([a, b, constant]))


@pytest.mark.parametrize("sizes", [(1500, 9000, 2000), (60, 500, 80), (40, 4000, 300)])
def test_one_feature_set_is_fiellers_interval(sizes):
    e, u, c = three_groups(sizes=sizes)
    for j, item in enumerate(analyse(e, u, c).by_feature):
        assert item.result.estimate == pytest.approx(
            (len(u) * (c[:, j].mean() - u[:, j].mean()))
            / (len(e) * (e[:, j].mean() - c[:, j].mean())),
            rel=1e-6,
        )
        for level, found in ((0.95, item.result.interval95), (0.99, item.result.interval99)):
            a, roots = fieller(e, u, c, j, level)
            if np.iscomplexobj(roots):
                assert found.intervals == ((-np.inf, np.inf),)
            elif a > 0:
                np.testing.assert_allclose(found.intervals, [roots], rtol=1e-6)
            else:
                expected = [(-np.inf, roots[0]), (roots[1], np.inf)]
                np.testing.assert_allclose(found.intervals, expected, rtol=1e-6)


def test_weak_feature_is_reported_as_uninformative():
    e, u, c = three_groups()
    e[:, 1] += u[:, 1].mean() - e[:, 1].mean()
    c[:, 1] += u[:, 1].mean() - c[:, 1].mean()  # exposed, unexposed and control agree
    item = analyse(e, u, c).by_feature[1]
    assert not item.result.informative
    assert np.isnan(item.result.estimate) and item.result.se == np.inf
    assert item.result.interval99.contains(0) and item.result.interval99.contains(1)


def test_lambda_set_membership():
    two_rays = LambdaSet(0.99, ((-np.inf, -2.0), (0.5, np.inf)))
    assert two_rays.contains(1) and not two_rays.contains(0) and not two_rays.bounded
    assert LambdaSet(0.99, ((0.9, 1.1),)).bounded
    assert not LambdaSet(0.99, ()).contains(1)


@pytest.mark.parametrize(
    ("intervals", "expected"),
    [
        (((0.8, 1.2),), Diagnosis.CONSISTENT),
        (((-0.2, 0.3),), Diagnosis.CONTROL_MISSING_EXPOSED),
        (((0.5, 0.8),), Diagnosis.ANOMALOUS),
        ((), Diagnosis.ANOMALOUS),
        (((-1.0, 2.0),), Diagnosis.NOT_DISTINGUISHABLE),
        (((-np.inf, np.inf),), Diagnosis.NOT_DISTINGUISHABLE),
    ],
)
def test_verdict_rule(intervals, expected):
    assert balance._diagnose(LambdaSet(0.99, intervals)) is expected


# --- lambda: properties and edge cases --------------------------------------------------


def assert_same_analysis(first, second):
    assert first.diagnosis is second.diagnosis
    assert first.pooled.estimate == pytest.approx(second.pooled.estimate, rel=1e-5)
    np.testing.assert_allclose(
        first.pooled.interval99.intervals, second.pooled.interval99.intervals, rtol=1e-5
    )
    assert first.common_statistic == pytest.approx(second.common_statistic, rel=1e-5)
    assert first.rank == second.rank


def test_units_do_not_change_lambda():
    e, u, c = three_groups()
    scale, move = np.array([1000.0, 0.01, -3.0]), np.array([25.0, -4.0, 1.0])
    base = analyse(e, u, c)
    changed = analyse(e * scale + move, u * scale + move, c * scale + move)
    assert_same_analysis(base, changed)
    for x, y in zip(base.by_feature, changed.by_feature, strict=True):
        assert x.result.estimate == pytest.approx(y.result.estimate, rel=1e-5)


def test_duplicate_and_constant_features_change_nothing_pooled():
    e, u, c = three_groups()
    base = analyse(e, u, c)
    names = (*NAMES, "a_again", "seven")

    def extend(x):
        return np.column_stack([x, x[:, 0], np.full(len(x), 7.0)])

    result = analyse(extend(e), extend(u), extend(c), names)
    assert_same_analysis(base, result)
    assert result.rank == 3 and result.common_dof == 2
    assert not result.by_feature[-1].result.informative


def test_only_constant_features_cannot_distinguish():
    flat = np.ones((100, 3))
    result = analyse(flat, flat, flat)
    assert result.diagnosis is Diagnosis.NOT_DISTINGUISHABLE
    assert result.rank == 0 and np.isnan(result.pooled.estimate)


@pytest.mark.parametrize("sizes", [(0, 500, 100), (500, 0, 100), (29, 500, 100), (50, 500, 1)])
def test_empty_or_tiny_groups_cannot_distinguish(sizes):
    groups = [draw(n, i) for i, n in enumerate(sizes)]
    result = analyse(*groups)
    assert result.diagnosis is Diagnosis.NOT_DISTINGUISHABLE
    assert result.pooled.interval99.intervals == ((-np.inf, np.inf),)
    assert np.isnan(result.common_p_value)
    assert not any(item.result.informative for item in result.by_feature)


def test_single_feature_has_no_common_lambda_test():
    e, u, c = three_groups()
    result = estimate_lambda(table(e), table(u), table(c), ["a"])
    assert result.rank == 1 and result.common_dof == 0 and np.isnan(result.common_p_value)
    np.testing.assert_allclose(
        result.pooled.interval99.intervals, result.by_feature[0].result.interval99.intervals
    )


def test_estimate_is_inside_its_own_interval():
    result = analyse(*three_groups())
    pooled = result.pooled
    assert pooled.interval95.contains(pooled.estimate)
    assert pooled.se > 0
    (low95, high95), (low99, high99) = (
        pooled.interval95.intervals[0],
        pooled.interval99.intervals[0],
    )
    assert low99 < low95 < pooled.estimate < high95 < high99


# --- lambda: scenarios with a known answer ----------------------------------------------


def diagnosis_tables(scenario, seed=SEED, n=N_DIAGNOSIS, **kwargs):
    data = simulate_diagnosis(scenario, n, seed=seed, **kwargs)
    t, e, x = data.treatment, data.exposure, data.features
    masks = (e, t & ~e, ~t)
    return tuple(Moments.from_array(x[m], FEATURES) for m in masks), data.truth


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("correct", Diagnosis.CONSISTENT),
        ("missing_exposed", Diagnosis.CONTROL_MISSING_EXPOSED),
        ("label_sampled", Diagnosis.ANOMALOUS),
        ("rare_exposure", Diagnosis.NOT_DISTINGUISHABLE),
    ],
)
def test_four_scenarios(scenario, expected):
    groups, truth = diagnosis_tables(scenario)
    result = estimate_lambda(*groups)
    assert result.diagnosis is expected
    if truth.true_lambda is not None:
        assert abs(result.pooled.estimate - truth.true_lambda) < 3 * result.pooled.se


@pytest.mark.slow
@pytest.mark.parametrize(
    ("scenario", "kwargs", "expected"),
    [
        ("correct", {}, Diagnosis.CONSISTENT),
        ("correct", {"exposure_rate": 0.02}, Diagnosis.CONSISTENT),
        ("missing_exposed", {}, Diagnosis.CONTROL_MISSING_EXPOSED),
        ("missing_exposed", {"exposure_rate": 0.02}, Diagnosis.CONTROL_MISSING_EXPOSED),
        ("label_sampled", {}, Diagnosis.ANOMALOUS),
        ("label_sampled", {"exposure_rate": 0.02}, Diagnosis.ANOMALOUS),
        ("rare_exposure", {}, Diagnosis.NOT_DISTINGUISHABLE),
    ],
)
def test_diagnosis_rate_over_many_experiments(scenario, kwargs, expected):
    runs = 100
    hits = 0
    for seed in np.random.SeedSequence(SEED).spawn(runs):
        rng = np.random.default_rng(seed)
        groups, _ = diagnosis_tables(scenario, seed=rng, **kwargs)
        hits += estimate_lambda(*groups).diagnosis is expected
    assert hits >= 95
