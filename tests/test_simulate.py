"""The generators must agree with their own stated answers.

Every large-sample comparison allows 3 standard errors. The seed was fixed up front.
"""

import time

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.special import expit
from scipy.stats import norm

from explab.simulate import (
    Scenario,
    simulate_compliance,
    simulate_diagnosis,
    simulate_sessions,
    simulate_z_paths,
)

SEED = 20261224
# 200,000 expected control users at an 85/15 split.
N_DIAGNOSIS = 1_340_000
LOOKS_14 = np.arange(1, 15) / 14


def assert_close(estimate, truth, standard_error):
    z = np.abs(np.asarray(estimate) - truth) / standard_error
    assert np.all(z <= 3), f"estimate {estimate} vs truth {truth}: {z} standard errors"


def assert_mean(sample, truth):
    sample = np.asarray(sample, dtype=np.float64)
    assert_close(sample.mean(axis=0), truth, sample.std(axis=0) / np.sqrt(len(sample)))


# --- compliance experiment --------------------------------------------------------------


def check_compliance(n, share):
    data = simulate_compliance(n, seed=SEED, treatment_share=share, exposure_rate=0.04)
    t, e, y, truth = data.treatment, data.exposure, data.outcome, data.truth
    n_t, n_c = t.sum(), (~t).sum()

    assert not e[~t].any()
    assert_close(t.mean(), share, np.sqrt(share * (1 - share) / n))
    assert_mean(e[t], truth.exposure_rate)
    assert_mean(y[~t], truth.mean_control)
    assert_mean(y[t], truth.mean_treatment)
    assert_mean(y[e], truth.mean_exposed)
    assert_mean(y[~e], truth.mean_unexposed)
    assert_mean(data.features[e], truth.feature_mean_exposed)
    assert_mean(data.features[t & ~e], truth.feature_mean_unexposed_treated)

    itt = y[t].mean() - y[~t].mean()
    itt_se = np.sqrt(y[t].var() / n_t + y[~t].var() / n_c)
    assert_close(itt, truth.itt, itt_se)

    # Delta method for ITT / exposure share: linearise around the true CACE.
    residual = y[t] - truth.cace * e[t]
    cace_se = np.sqrt(residual.var() / n_t + y[~t].var() / n_c) / e[t].mean()
    assert_close(itt / e[t].mean(), truth.cace, cace_se)

    naive = y[e].mean() - y[~e].mean()
    naive_se = np.sqrt(y[e].var() / e.sum() + y[~e].var() / (~e).sum())
    assert_close(naive, truth.naive_difference, naive_se)
    # The point of the generator: the naive comparison is visibly wrong.
    assert naive - truth.cace > 5 * naive_se


@pytest.mark.parametrize("share", [0.85, 0.5])
def test_compliance_matches_theory(share):
    check_compliance(1_000_000, share)


@pytest.mark.slow
@pytest.mark.parametrize("share", [0.85, 0.5])
def test_compliance_matches_theory_large(share):
    check_compliance(6_000_000, share)


def test_compliance_truth_matches_adaptive_quadrature():
    truth = simulate_compliance(10, seed=SEED).truth

    def expectation(g):
        return quad(lambda x: g(x) * norm.pdf(x), -12, 12, epsabs=1e-14, limit=200)[0]

    def p0(x):
        return 0.02 + 0.38 * expit(2.0 * (x - 2.0))

    assert truth.mean_control == pytest.approx(expectation(p0), rel=1e-9)
    # Recover the propensity intercept independently from the stated exposed feature mean.
    from scipy.optimize import brentq

    a = brentq(lambda a: expectation(lambda x: expit(a + 1.5 * x)) - 0.04, -20, 20, xtol=1e-13)
    exposed = expectation(lambda x: expit(a + 1.5 * x) * p0(x)) / 0.04
    assert truth.complier_baseline == pytest.approx(exposed, rel=1e-8)


def test_compliance_answers_are_consistent():
    truth = simulate_compliance(10, seed=SEED, effect=0.07, exposure_rate=0.2).truth
    assert truth.itt == pytest.approx(0.07 * 0.2)
    assert truth.cace == 0.07
    assert truth.relative_lift == pytest.approx(truth.itt / truth.mean_control)


def test_compliance_extreme_outcomes_and_full_exposure():
    nobody = simulate_compliance(1000, seed=SEED, baseline_low=0, baseline_high=0, effect=0)
    assert not nobody.outcome.any()
    assert np.isnan(nobody.truth.relative_lift)
    everybody = simulate_compliance(1000, seed=SEED, baseline_low=1, baseline_high=1, effect=0)
    assert everybody.outcome.all()

    full = simulate_compliance(1000, seed=SEED, exposure_rate=1.0)
    assert np.array_equal(full.exposure, full.treatment)
    assert full.truth.cace == pytest.approx(full.truth.itt)
    assert np.isnan(full.truth.feature_mean_unexposed_treated).all()
    # Only the control group is unexposed, so naive equals ITT.
    assert full.truth.naive_difference == pytest.approx(full.truth.itt)


def test_compliance_tiny_and_very_unbalanced():
    assert simulate_compliance(1, seed=SEED).outcome.shape == (1,)
    data = simulate_compliance(100_000, seed=SEED, treatment_share=0.999)
    assert 0 < (~data.treatment).sum() < 200


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"n": 0}, "n must be"),
        ({"n": 2.5}, "n must be"),
        ({"seed": None}, "seed is required"),
        ({"treatment_share": 1.0}, "treatment_share"),
        ({"exposure_rate": 0.0}, "exposure_rate"),
        ({"effect": 0.7}, "outside"),
        ({"effect": -0.05}, "outside"),
        ({"baseline_low": 0.5, "baseline_high": 0.4}, "baseline_low"),
        ({"feature_weights": (0.0, 0.0)}, "feature_weights"),
    ],
)
def test_compliance_rejects_bad_input(kwargs, message):
    with pytest.raises(ValueError, match=message):
        simulate_compliance(**{"n": 100, "seed": SEED, **kwargs})


# --- diagnosis scenarios ----------------------------------------------------------------


@pytest.mark.parametrize("scenario", list(Scenario))
def test_diagnosis_matches_theory(scenario):
    data = simulate_diagnosis(scenario, N_DIAGNOSIS, seed=SEED)
    t, e, y, x, truth = data.treatment, data.exposure, data.outcome, data.features, data.truth
    u, c = t & ~e, ~t

    assert not e[c].any()
    # The published sample ratio is healthy in every scenario, including missing people.
    assert_close(t.mean(), 0.85, np.sqrt(0.85 * 0.15 / N_DIAGNOSIS))
    assert_mean(e[t], truth.exposure_rate)
    assert_mean(x[e], truth.feature_mean_exposed)
    assert_mean(x[u], truth.feature_mean_unexposed_treated)
    assert_mean(x[c], truth.feature_mean_control)
    assert_mean(y[e], truth.mean_exposed)
    assert_mean(y[u], truth.mean_unexposed_treated)
    assert_mean(y[c], truth.mean_control)


@pytest.mark.parametrize(
    ("scenario", "kwargs", "expected"),
    [
        ("correct", {}, 1.0),
        ("missing_exposed", {}, 0.0),
        ("missing_exposed", {"missing_fraction": 0.4}, 0.6),
        ("rare_exposure", {}, 1.0),
    ],
)
def test_diagnosis_lambda_is_common_to_informative_features(scenario, kwargs, expected):
    truth = simulate_diagnosis(scenario, 10, seed=SEED, **kwargs).truth
    assert truth.true_lambda == pytest.approx(expected)
    informative = truth.lambda_by_feature[~np.isnan(truth.lambda_by_feature)]
    assert informative.size == 8  # four default features are unrelated to exposure
    np.testing.assert_allclose(informative, expected, atol=1e-8)
    assert truth.identifiable == (scenario != "rare_exposure")


def test_diagnosis_label_sampling_has_no_common_lambda():
    truth = simulate_diagnosis("label_sampled", 10, seed=SEED).truth
    assert truth.true_lambda is None
    assert np.nanmax(truth.lambda_by_feature) - np.nanmin(truth.lambda_by_feature) > 1


def test_diagnosis_label_sampling_without_effect_keeps_balance():
    truth = simulate_diagnosis("label_sampled", 10, seed=SEED, effect=0.0).truth
    informative = truth.lambda_by_feature[~np.isnan(truth.lambda_by_feature)]
    np.testing.assert_allclose(informative, 1.0, atol=1e-6)


def test_diagnosis_missing_people_makes_cace_equal_naive():
    truth = simulate_diagnosis("missing_exposed", 10, seed=SEED).truth
    assert truth.cace == pytest.approx(truth.naive_difference, abs=1e-10)
    correct = simulate_diagnosis("correct", 10, seed=SEED).truth
    assert correct.cace == pytest.approx(correct.effect, abs=1e-10)
    assert correct.naive_difference > correct.effect + 0.02


def test_diagnosis_table_layout():
    data = simulate_diagnosis("correct", 600_000, seed=SEED)
    assert data.features.shape == (600_000, 12)
    assert data.features.dtype == np.float32
    assert data.features.flags.f_contiguous


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"scenario": "nonsense"}, "nonsense"),
        ({"keep_negative": 0.5}, "keep_negative only"),
        ({"missing_fraction": 0.5}, "missing_fraction only"),
        ({"scenario": "missing_exposed", "missing_fraction": 1.5}, "missing_fraction"),
        ({"scenario": "label_sampled", "keep_negative": 0.0}, "keep_negative"),
        ({"exposure_rate": 1.0}, "exposure_rate"),
        ({"effect": 0.5}, "outside"),
        ({"exposure_shifts": (1.0, 0.0)}, "equal length"),
    ],
)
def test_diagnosis_rejects_bad_input(kwargs, message):
    with pytest.raises(ValueError, match=message):
        simulate_diagnosis(**{"scenario": "correct", "n": 100, "seed": SEED, **kwargs})


# --- users with several sessions --------------------------------------------------------


def linearised(data, arm, truth):
    """Per-user terms X - R S, whose mean square is the variance the delta method needs."""
    rows = data.treatment == arm
    return data.conversions[rows] - truth.ratio * data.sessions[rows], rows


def test_sessions_match_theory():
    data = simulate_sessions(1_000_000, seed=SEED, effect=0.01)
    assert np.all((data.conversions >= 0) & (data.conversions <= data.sessions))
    assert data.sessions.min() == 1
    assert data.truth.difference == pytest.approx(0.01)
    for arm, truth in ((False, data.truth.control), (True, data.truth.treatment)):
        z, rows = linearised(data, arm, truth)
        assert_mean(data.sessions[rows], truth.mean_sessions)
        assert_mean(z, 0.0)
        assert_mean(z**2, truth.residual_variance)
        ratio = data.conversions[rows].sum() / data.sessions[rows].sum()
        assert_close(ratio, truth.ratio, np.sqrt(truth.variance(rows.sum())))


def check_session_variance(repeats):
    rng = np.random.default_rng(SEED)
    ratios = np.empty(repeats)
    for i in range(repeats):
        data = simulate_sessions(4000, seed=rng)
        control = ~data.treatment
        ratios[i] = data.conversions[control].sum() / data.sessions[control].sum()
    truth = data.truth.control
    expected = truth.variance(2000)
    # Relative standard error of a sample variance is about sqrt(2 / (repeats - 1)).
    assert_close(ratios.var(ddof=1), expected, expected * np.sqrt(2 / (repeats - 1)))
    session_level = truth.ratio * (1 - truth.ratio) / (2000 * truth.mean_sessions)
    assert truth.design_effect > 1.5
    assert ratios.var(ddof=1) > 1.5 * session_level


def test_sessions_variance_exceeds_session_level_formula():
    check_session_variance(1000)


@pytest.mark.slow
def test_sessions_variance_exceeds_session_level_formula_large():
    check_session_variance(20_000)


def test_sessions_single_session_has_no_design_effect():
    data = simulate_sessions(1000, seed=SEED, mean_sessions=1.0)
    assert np.all(data.sessions == 1)
    assert data.truth.control.design_effect == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"mean_sessions": 0.5}, "mean_sessions"),
        ({"effect": -0.02}, "outside"),
        ({"concentration": 0}, "positive"),
        ({"rate_one_session": 0.0}, "rate_one_session"),
    ],
)
def test_sessions_reject_bad_input(kwargs, message):
    with pytest.raises(ValueError, match=message):
        simulate_sessions(100, seed=SEED, **kwargs)


# --- sequential z paths -----------------------------------------------------------------


@pytest.mark.parametrize("looks", [LOOKS_14, [0.1, 0.15, 0.6, 0.9, 1.0]])
@pytest.mark.parametrize("drift", [0.0, 2.8])
def test_z_paths_mean_and_covariance(looks, drift):
    n = 200_000
    paths = simulate_z_paths(n, looks, seed=SEED, drift=drift)
    t = np.asarray(looks)
    assert paths.z.shape == (n, t.size)
    assert_close(paths.z.mean(axis=0), drift * np.sqrt(t), 1 / np.sqrt(n))

    earlier = np.minimum.outer(t, t)
    later = np.maximum.outer(t, t)
    rho = np.sqrt(earlier / later)
    np.testing.assert_allclose(paths.covariance, rho)
    # Var of a sample covariance of unit normals with correlation rho is (1 + rho^2) / n.
    assert_close(np.atleast_2d(np.cov(paths.z, rowvar=False)), rho, np.sqrt((1 + rho**2) / n))


def test_z_paths_one_look_and_single_path():
    one = simulate_z_paths(200_000, [1.0], seed=SEED)
    share = np.mean(np.abs(one.z) > norm.isf(0.025))
    assert_close(share, 0.05, np.sqrt(0.05 * 0.95 / 200_000))
    assert simulate_z_paths(1, [0.5], seed=SEED).z.shape == (1, 1)


def test_z_paths_are_fast_enough():
    start = time.perf_counter()
    simulate_z_paths(200_000, LOOKS_14, seed=SEED)
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize(
    "looks", [[], [0.0, 1.0], [0.5, 0.5], [0.6, 0.4], [0.5, 1.1], [[0.5, 1.0]], [np.nan]]
)
def test_z_paths_reject_bad_schedules(looks):
    with pytest.raises(ValueError, match="information_fractions"):
        simulate_z_paths(10, looks, seed=SEED)


def test_z_paths_reject_bad_drift():
    with pytest.raises(ValueError, match="drift"):
        simulate_z_paths(10, [1.0], seed=SEED, drift=np.inf)


# --- reproducibility --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("draw", "field"),
    [
        (lambda seed: simulate_compliance(500, seed=seed), "features"),
        (lambda seed: simulate_diagnosis("label_sampled", 500, seed=seed), "features"),
        (lambda seed: simulate_sessions(500, seed=seed), "conversions"),
        (lambda seed: simulate_z_paths(500, [0.5, 1.0], seed=seed), "z"),
    ],
)
def test_same_seed_same_data(draw, field):
    np.random.seed(1)
    first = getattr(draw(SEED), field)
    np.random.seed(2)  # the global state must not matter
    assert np.array_equal(first, getattr(draw(SEED), field))
    assert np.array_equal(first, getattr(draw(np.random.default_rng(SEED)), field))
    assert not np.array_equal(first, getattr(draw(SEED + 1), field))
