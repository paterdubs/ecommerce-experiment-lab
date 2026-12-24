"""Delta method for ratio metrics: agreement with other methods, edge cases, simulations."""

import dataclasses
import math

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from explab.simulate import simulate_sessions
from explab.stats.proportions import compare_proportions
from explab.stats.ratio import (
    compare_ratios,
    compare_sessions_as_independent,
    ratio_from_table,
    ratio_from_users,
)

SEED = 20261224
N_USERS = 4_000  # both arms together
N_SIMULATIONS = 20_000
# Relative Monte Carlo error of a bootstrap SE is about 1 / sqrt(2 (B - 1)) = 0.5%,
# six times smaller than the 3% threshold.
N_BOOTSTRAP = 20_000


def arm(data, treated):
    rows = data.treatment == treated
    return data.sessions[rows], data.conversions[rows]


def estimate(data, treated):
    sessions, conversions = arm(data, treated)
    return ratio_from_users(sessions=sessions, converting_sessions=conversions)


def to_table(sessions, conversions):
    pairs, users = np.unique(np.column_stack([sessions, conversions]), axis=0, return_counts=True)
    return pairs[:, 0], pairs[:, 1], users


def assert_same_numbers(first, second, rtol=1e-12):
    for field in dataclasses.fields(first):
        a, b = getattr(first, field.name), getattr(second, field.name)
        if dataclasses.is_dataclass(a):
            assert_same_numbers(a, b, rtol)
        elif isinstance(a, float | tuple) and field.name != "warnings":
            np.testing.assert_allclose(a, b, rtol=rtol, err_msg=field.name)
        else:
            assert a == b, field.name


# --- formula and input forms ------------------------------------------------------------


def test_hand_computed_example():
    # Three users: (sessions, converting) = (1, 1), (2, 0), (5, 2). R = 3 / 8.
    result = ratio_from_users(sessions=[1, 2, 5], converting_sessions=[1, 0, 2])
    residuals = np.array([1 - 3 / 8, 0 - 2 * 3 / 8, 2 - 5 * 3 / 8])
    mean_sessions = 8 / 3
    variance = residuals.var(ddof=1) / (3 * mean_sessions**2)
    assert result.ratio == pytest.approx(3 / 8, rel=1e-15)
    assert result.standard_error == pytest.approx(math.sqrt(variance), rel=1e-13)
    assert result.session_level_standard_error == pytest.approx(math.sqrt(3 / 8 * 5 / 8 / 8))
    assert result.design_effect == pytest.approx(variance / (3 / 8 * 5 / 8 / 8))
    assert (result.n_users, result.total_sessions, result.total_converting_sessions) == (3, 8, 3)


def test_per_user_and_table_inputs_agree():
    data = simulate_sessions(20_000, seed=SEED, effect=0.01)
    by_user, by_table = [], []
    for treated in (False, True):
        sessions, conversions = arm(data, treated)
        s, x, users = to_table(sessions, conversions)
        assert len(users) < len(sessions) / 10  # the table really is aggregated
        by_user.append(estimate(data, treated))
        by_table.append(ratio_from_table(sessions=s, converting_sessions=x, users=users))
        assert_same_numbers(by_user[-1], by_table[-1])
    assert_same_numbers(compare_ratios(*by_user), compare_ratios(*by_table))


def test_table_order_split_rows_and_empty_rows_do_not_matter():
    base = ratio_from_table(sessions=[1, 2, 5], converting_sessions=[1, 0, 2], users=[10, 7, 4])
    frame = pd.DataFrame(
        {"s": [5, 1, 2, 1, 3], "x": [2, 1, 0, 1, 3], "n": [4, 6, 7, 4, 0]}, dtype="Int64"
    )
    other = ratio_from_table(sessions=frame.s, converting_sessions=frame.x, users=frame.n)
    assert_same_numbers(base, other)


# --- agreement with statsmodels ---------------------------------------------------------


def session_rows(data):
    """One row per session: purchase (0/1), treatment flag, user id."""
    user = np.repeat(np.arange(data.sessions.size), data.sessions)
    position = np.concatenate([np.arange(s) for s in data.sessions])
    bought = (position < data.conversions[user]).astype(float)
    return bought, data.treatment[user].astype(float), user


def cluster_fit(y, design, user, correction):
    return sm.OLS(y, design).fit(
        cov_type="cluster",
        cov_kwds={"groups": user, "use_correction": correction},
        use_t=False,
    )


def test_one_arm_matches_statsmodels_cluster_robust():
    data = simulate_sessions(3_000, seed=SEED)
    bought, treated, user = session_rows(data)
    rows = treated == 0
    # With an intercept only, the small-sample factor of statsmodels is
    # G / (G - 1) * (N - 1) / (N - 1) = G / (G - 1), exactly our n - 1 divisor.
    fit = cluster_fit(bought[rows], np.ones(rows.sum()), user[rows], correction=True)
    ours = estimate(data, False)
    assert ours.ratio == pytest.approx(fit.params[0], rel=1e-8)
    assert ours.standard_error == pytest.approx(fit.bse[0], rel=1e-8)
    np.testing.assert_allclose(ours.ci, fit.conf_int()[0], rtol=1e-8)


def test_difference_matches_statsmodels_cluster_robust():
    data = simulate_sessions(3_000, seed=SEED, effect=0.02)
    bought, treated, user = session_rows(data)
    design = sm.add_constant(treated)
    fit = cluster_fit(bought, design, user, correction=False)
    c, t = estimate(data, False), estimate(data, True)
    ours = compare_ratios(c, t)

    # Without correction statsmodels divides each arm's squared residuals by n, not n - 1.
    converted = math.sqrt(sum(e.standard_error**2 * (e.n_users - 1) / e.n_users for e in (c, t)))
    assert ours.difference == pytest.approx(fit.params[1], rel=1e-8)
    assert converted == pytest.approx(fit.bse[1], rel=1e-8)

    # The corrected version uses one pooled factor G/(G-1) * (N-1)/(N-2) instead.
    users, sessions = data.sessions.size, int(data.sessions.sum())
    factor = users / (users - 1) * (sessions - 1) / (sessions - 2)
    corrected = cluster_fit(bought, design, user, correction=True)
    assert corrected.bse[1] == pytest.approx(converted * math.sqrt(factor), rel=1e-8)


def test_session_level_method_matches_statsmodels_hc0():
    data = simulate_sessions(2_000, seed=SEED, effect=0.02)
    bought, treated, _ = session_rows(data)
    fit = sm.OLS(bought, sm.add_constant(treated)).fit(cov_type="HC0", use_t=False)
    wrong = compare_sessions_as_independent(estimate(data, False), estimate(data, True))
    assert wrong.difference == pytest.approx(fit.params[1], rel=1e-8)
    assert wrong.standard_error == pytest.approx(fit.bse[1], rel=1e-8)
    assert wrong.p_value == pytest.approx(fit.pvalues[1], rel=1e-8)


# --- properties -------------------------------------------------------------------------


def test_one_session_per_user_is_the_two_proportion_test():
    n_c, n_t, x_c, x_t = 500, 700, 40, 90
    c = ratio_from_table(sessions=[1, 1], converting_sessions=[1, 0], users=[x_c, n_c - x_c])
    t = ratio_from_table(sessions=[1, 1], converting_sessions=[1, 0], users=[x_t, n_t - x_t])
    # The two methods differ only by the divisor: n - 1 here, n for a proportion.
    assert c.design_effect == pytest.approx(n_c / (n_c - 1), rel=1e-12)
    assert t.design_effect == pytest.approx(n_t / (n_t - 1), rel=1e-12)
    wrong = compare_sessions_as_independent(c, t)
    plain = compare_proportions(
        control_conversions=x_c,
        control_users=n_c,
        treatment_conversions=x_t,
        treatment_users=n_t,
    )
    assert wrong == plain
    right = compare_ratios(c, t)
    expected = math.sqrt(
        x_c / n_c * (1 - x_c / n_c) / (n_c - 1) + x_t / n_t * (1 - x_t / n_t) / (n_t - 1)
    )
    assert right.standard_error == pytest.approx(expected, rel=1e-12)


def test_comparison_intervals_and_critical_value():
    data = simulate_sessions(5_000, seed=SEED, effect=0.02)
    c, t = estimate(data, False), estimate(data, True)
    result = compare_ratios(c, t)
    wide = compare_ratios(c, t, critical_value=3.0)
    se = math.hypot(c.standard_error, t.standard_error)
    assert result.standard_error == pytest.approx(se)
    assert result.z == pytest.approx(result.difference / se)
    assert result.p_value == wide.p_value
    np.testing.assert_allclose(
        wide.difference_ci, (result.difference - 3 * se, result.difference + 3 * se)
    )
    log_se = math.hypot(c.standard_error / c.ratio, t.standard_error / t.ratio)
    assert result.log_ratio_se == pytest.approx(log_se)
    np.testing.assert_allclose(
        np.log1p(wide.relative_lift_ci),
        math.log(t.ratio / c.ratio) + np.array([-3, 3]) * log_se,
    )
    wrong = compare_sessions_as_independent(c, t)
    assert result.design_effect == pytest.approx((se / wrong.standard_error) ** 2)
    assert result.reliable and result.warnings == ()


def test_ratio_weights_sessions_not_users():
    # Nine users with one session and no purchase, one user with 91 sessions, all buying.
    result = ratio_from_table(sessions=[1, 91], converting_sessions=[0, 91], users=[9, 1])
    assert result.ratio == pytest.approx(0.91)  # the average of per-user rates is 0.1


# --- edge cases -------------------------------------------------------------------------


def assert_finite_or_none(result):
    for field in dataclasses.fields(result):
        value = getattr(result, field.name)
        if dataclasses.is_dataclass(value):
            assert_finite_or_none(value)
        elif isinstance(value, float | tuple) and field.name != "warnings":
            assert np.all(np.isfinite(value)), field.name


def arm_of(sessions, converting, users):
    return ratio_from_table(sessions=sessions, converting_sessions=converting, users=users)


NORMAL = ([1, 3], [0, 2], [80, 40])


@pytest.mark.parametrize("converting", [[0, 0], [1, 3]], ids=["none", "all"])
def test_no_conversions_or_all_conversions(converting):
    flat = arm_of([1, 3], converting, [50, 50])
    assert flat.standard_error == 0 and flat.ci is None and flat.design_effect is None
    result = compare_ratios(flat, flat)
    assert (result.z, result.p_value, result.difference_ci, result.design_effect) == (None,) * 4
    assert result.relative_lift_ci is None
    assert "no_variation" in result.warnings and not result.reliable
    assert_finite_or_none(result)


def test_same_rate_for_every_user_has_exactly_zero_variance():
    result = arm_of([3, 6, 9], [1, 2, 3], [5, 5, 5])  # everyone buys in 1/3 of sessions
    assert result.standard_error == 0
    assert result.design_effect == 0


def test_no_conversions_in_one_arm_only():
    none, normal = arm_of([1, 3], [0, 0], [60, 60]), arm_of(*NORMAL)
    from_zero = compare_ratios(none, normal)
    assert from_zero.relative_lift is None and from_zero.relative_lift_ci is None
    assert "relative_lift_undefined" in from_zero.warnings
    assert from_zero.difference_ci is not None
    to_zero = compare_ratios(normal, none)
    assert to_zero.relative_lift == -1 and to_zero.relative_lift_ci is None
    assert_finite_or_none(from_zero)
    assert_finite_or_none(to_zero)


def test_single_user_has_no_variance():
    one = arm_of([4], [1], [1])
    assert one.standard_error is None and one.ci is None and one.design_effect is None
    assert "single_user" in one.warnings
    result = compare_ratios(one, arm_of(*NORMAL))
    assert (result.standard_error, result.z, result.p_value, result.difference_ci) == (None,) * 4
    assert result.relative_lift is not None and result.relative_lift_ci is None
    assert "single_user" in result.warnings and not result.reliable
    assert_finite_or_none(result)


def test_small_and_lopsided_samples_are_flagged():
    tiny = ratio_from_users(sessions=[2, 3], converting_sessions=[1, 0])
    big = arm_of([1, 3], [0, 2], [80_000, 40_000])
    result = compare_ratios(big, tiny)
    assert result.difference_ci is not None
    assert result.warnings == ("small_cell_count",)
    assert big.reliable


@pytest.mark.parametrize(
    ("sessions", "converting", "users", "message"),
    [
        ([1, 2], [2, 0], [1, 1], "exceed"),
        ([0, 2], [0, 0], [1, 1], "at least 1"),
        ([1, 2], [-1, 0], [1, 1], "negative"),
        ([1, 2], [0, 0], [-1, 2], "negative"),
        ([1.5, 2], [0, 0], [1, 1], "integer"),
        ([1, 2], [0.0, np.nan], [1, 1], "integer"),
        ([1, 2], [True, False], [1, 1], "integer"),
        ([1, 2], [0], [1, 1], "same length"),
        ([], [], [], "empty"),
        ([1, 2], [0, 0], [0, 0], "no users"),
        ([[1, 2]], [[0, 0]], [[1, 1]], "one-dimensional"),
    ],
)
def test_bad_table_is_rejected(sessions, converting, users, message):
    with pytest.raises(ValueError, match=message):
        arm_of(sessions, converting, users)


def test_bad_arguments_are_rejected():
    with pytest.raises(ValueError, match="same length"):
        ratio_from_users(sessions=[1, 2], converting_sessions=[1])
    with pytest.raises(ValueError, match="empty"):
        ratio_from_users(sessions=[], converting_sessions=[])
    with pytest.raises(ValueError, match="alpha"):
        ratio_from_users(sessions=[1], converting_sessions=[0], alpha=0)
    normal = arm_of(*NORMAL)
    with pytest.raises(ValueError, match="alpha"):
        compare_ratios(normal, normal, alpha=1)
    for bad in (0, -1.0, math.inf, math.nan):
        with pytest.raises(ValueError, match="critical_value"):
            compare_ratios(normal, normal, critical_value=bad)


# --- bootstrap by user ------------------------------------------------------------------


def test_standard_error_matches_user_bootstrap():
    data = simulate_sessions(N_USERS, seed=SEED, effect=0.01)
    rng = np.random.default_rng(SEED)
    ratios, errors = [], []
    for treated in (False, True):
        s, x, users = to_table(*arm(data, treated))
        # Drawing n users with replacement only changes how often each (s, x) pair occurs,
        # and those counts are multinomial. So this is the user bootstrap, done on counts.
        counts = rng.multinomial(users.sum(), users / users.sum(), size=N_BOOTSTRAP)
        ratios.append((counts @ x) / (counts @ s))
        errors.append(estimate(data, treated).standard_error)
        assert errors[-1] == pytest.approx(ratios[-1].std(ddof=1), rel=0.03)
    difference_se = compare_ratios(estimate(data, False), estimate(data, True)).standard_error
    assert difference_se == pytest.approx((ratios[1] - ratios[0]).std(ddof=1), rel=0.03)


# --- simulations with a known answer ----------------------------------------------------


def run_simulation(effect, repeats=N_SIMULATIONS, n_users=N_USERS, seed=SEED):
    """Share of runs where each method rejects "no difference" or covers the true value."""
    rng = np.random.default_rng(seed)
    totals = dict.fromkeys(("delta_reject", "session_reject", "coverage", "lift_coverage"), 0)
    for _ in range(repeats):
        data = simulate_sessions(n_users, seed=rng, effect=effect)
        c, t = estimate(data, False), estimate(data, True)
        delta = compare_ratios(c, t)
        naive = compare_sessions_as_independent(c, t)
        truth = data.truth.difference
        true_lift = truth / data.truth.control.ratio
        totals["delta_reject"] += delta.p_value < 0.05
        totals["session_reject"] += naive.p_value < 0.05
        totals["coverage"] += delta.difference_ci[0] <= truth <= delta.difference_ci[1]
        low, high = delta.relative_lift_ci
        totals["lift_coverage"] += low <= true_lift <= high
    return {name: float(total) / repeats for name, total in totals.items()}


@pytest.mark.slow
def test_type_one_error_without_effect():
    result = run_simulation(effect=0.0)
    assert 0.045 <= result["delta_reject"] <= 0.055, result
    assert result["session_reject"] > 0.08, result


@pytest.mark.slow
def test_coverage_with_effect():
    result = run_simulation(effect=0.01)
    assert 0.945 <= result["coverage"] <= 0.955, result
