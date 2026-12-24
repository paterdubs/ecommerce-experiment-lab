import math

import numpy as np
import pytest
import statsmodels.api as sm
from statsmodels.sandbox.regression.gmm import IV2SLS

from explab.simulate import simulate_compliance
from explab.stats.iv import (
    WEAK_FIRST_STAGE_F,
    complier_effect,
    intention_to_treat,
    naive_comparison,
)
from explab.stats.moments import Moments

SEED = 20261224
COVERAGE_REPS = 20_000


def binary(n, ones):
    """Moments of a 0/1 outcome: the sum and the sum of squares are both the number of ones."""
    return Moments(("y",), n, [ones], [[ones]])


def cells(e, u, c, ce=None):
    return {
        "treatment_exposed": e,
        "treatment_unexposed": u,
        "control_unexposed": c,
        "control_exposed": ce,
    }


def person_level(n=300, seed=1, control_exposure=0.0, outcome="continuous"):
    rng = np.random.default_rng(seed)
    z = (rng.random(n) < 0.6).astype(float)
    ability = rng.standard_normal(n)
    e = (rng.random(n) < np.where(z == 1, 0.5 + 0.2 * (ability > 0), control_exposure)) * 1.0
    y = 1.0 + 0.7 * e + ability + rng.standard_normal(n) * (1 + e)
    if outcome == "binary":
        y = (y > 1.5) * 1.0
    return z, e, y


def cells_from(z, e, y):
    def cell(arm, exposed):
        return Moments.from_array(y[(z == arm) & (e == exposed), None], ("y",))

    return cells(cell(1, 1), cell(1, 0), cell(0, 0), cell(0, 1))


def arms_from(z, y):
    return tuple(Moments.from_array(y[z == arm, None], ("y",)) for arm in (1, 0))


# --- hand-computed answers ---------------------------------------------------------------


@pytest.mark.parametrize(
    "exposed, unexposed, control, itt, cace, naive",
    [
        (126, 126, 37, 0.04, 0.2, 0.6 - 163 / 1025),
        (42, 21, 5, 0.06 - 5 / 185, (0.06 - 5 / 185) / 0.2, 0.2 - 26 / 1025),
    ],
)
def test_hand_computed_answers(exposed, unexposed, control, itt, cace, naive):
    data = cells(binary(210, exposed), binary(840, unexposed), binary(185, control))
    result = complier_effect(**data, outcome="y")
    assert result.itt.estimate == pytest.approx(itt, abs=1e-12)
    assert result.estimate == pytest.approx(cace, abs=1e-12)
    assert result.first_stage == pytest.approx(0.2, abs=1e-12)
    assert naive_comparison(**data, outcome="y").estimate == pytest.approx(naive, abs=1e-12)


# --- agreement with statsmodels -----------------------------------------------------------


@pytest.mark.parametrize("n", [40, 300])
def test_itt_is_ols_on_assignment_with_hc2(n):
    z, _, y = person_level(n)
    result = intention_to_treat(*arms_from(z, y), "y")
    ols = sm.OLS(y, sm.add_constant(z)).fit(cov_type="HC2")
    assert result.estimate == pytest.approx(ols.params[1], rel=1e-8)
    assert result.standard_error == pytest.approx(ols.bse[1], rel=1e-8)
    np.testing.assert_allclose(result.ci, ols.conf_int()[1], rtol=1e-8)


@pytest.mark.parametrize("control_exposure", [0.0, 0.1])
@pytest.mark.parametrize("outcome", ["continuous", "binary"])
def test_cace_is_two_stage_least_squares(control_exposure, outcome):
    z, e, y = person_level(400, control_exposure=control_exposure, outcome=outcome)
    result = complier_effect(**cells_from(z, e, y), outcome="y")
    x, instruments = sm.add_constant(e), sm.add_constant(z)

    tsls = IV2SLS(y, x, instruments).fit()
    assert result.estimate == pytest.approx(tsls.params[1], rel=1e-8)

    # IV2SLS only offers classical errors, so the robust ones are taken two other ways.
    residual = y - x @ tsls.params
    # (a) statsmodels: HC2 error of the ITT of the 2SLS residual, over the first stage.
    reduced = sm.OLS(residual, instruments).fit(cov_type="HC2")
    assert result.standard_error == pytest.approx(reduced.bse[1] / result.first_stage, rel=1e-8)
    # (b) the sandwich written out, with the HC2 leverage of a binary instrument.
    sizes = np.where(z == 1, (z == 1).sum(), (z == 0).sum())
    bread = np.linalg.inv(instruments.T @ x)
    meat = (instruments * (residual**2 / (1 - 1 / sizes))[:, None]).T @ instruments
    sandwich = math.sqrt((bread @ meat @ bread.T)[1, 1])
    assert result.standard_error == pytest.approx(sandwich, rel=1e-8)


def test_first_stage_is_ols_of_exposure_on_assignment():
    z, e, y = person_level(200, control_exposure=0.1)
    result = complier_effect(**cells_from(z, e, y), outcome="y")
    ols = sm.OLS(e, sm.add_constant(z)).fit(cov_type="HC2")
    assert result.first_stage == pytest.approx(ols.params[1], rel=1e-8)
    assert result.first_stage_se == pytest.approx(ols.bse[1], rel=1e-8)


# --- properties ---------------------------------------------------------------------------


def test_swapping_assigned_groups_flips_the_itt():
    z, _, y = person_level()
    t, c = arms_from(z, y)
    forward, backward = intention_to_treat(t, c, "y"), intention_to_treat(c, t, "y")
    assert backward.estimate == -forward.estimate
    assert backward.standard_error == forward.standard_error


def test_four_times_the_people_halves_the_errors():
    small = cells(binary(200, 60), binary(800, 80), binary(1000, 100))
    large = cells(binary(800, 240), binary(3200, 320), binary(4000, 400))
    a, b = (complier_effect(**data, outcome="y") for data in (small, large))
    assert b.estimate == pytest.approx(a.estimate, abs=1e-12)
    assert b.standard_error == pytest.approx(a.standard_error / 2, rel=2e-3)


def test_full_exposure_makes_cace_equal_to_itt():
    data = cells(binary(500, 90), None, binary(500, 50))
    result = complier_effect(**data, outcome="y")
    assert result.estimate == pytest.approx(result.itt.estimate, abs=1e-15)
    assert result.standard_error == pytest.approx(result.itt.standard_error, rel=1e-12)
    assert result.first_stage_f is None and result.reliable


# --- boundaries ---------------------------------------------------------------------------


@pytest.mark.parametrize("ones_t, ones_c", [(0, 0), (1000, 1000)])
def test_no_variation_gives_no_interval(ones_t, ones_c):
    data = cells(binary(100, ones_t // 10), binary(900, ones_t * 9 // 10), binary(1000, ones_c))
    itt = intention_to_treat(binary(1000, ones_t), binary(1000, ones_c), "y")
    cace = complier_effect(**data, outcome="y")
    for result in (itt, cace):
        assert result.estimate == 0
        assert result.standard_error is None and result.ci is None
        assert "no_variation" in result.warnings and not result.reliable


@pytest.mark.parametrize("ones_t, ones_c", [(0, 20), (1000, 980), (3, 40)])
def test_rare_outcome_is_flagged(ones_t, ones_c):
    result = intention_to_treat(binary(1000, ones_t), binary(1000, ones_c), "y")
    assert result.ci is not None
    assert result.warnings == ("small_cell_count",)


def test_very_uneven_groups():
    result = intention_to_treat(binary(1_000_000, 50_000), binary(100, 20), "y")
    assert result.standard_error == pytest.approx(math.sqrt(0.16 / 99), rel=1e-3)
    assert result.reliable


def test_single_person_group_has_no_error():
    result = intention_to_treat(binary(1, 1), binary(50, 20), "y")
    assert result.standard_error is None
    assert "too_few_people" in result.warnings and "small_sample" in result.warnings


def test_nobody_exposed():
    data = cells(None, binary(1000, 100), binary(1000, 100))
    cace = complier_effect(**data, outcome="y")
    assert cace.estimate is None and cace.ci is None and "no_first_stage" in cace.warnings
    naive = naive_comparison(**data, outcome="y")
    assert naive.estimate is None and naive.warnings == ("no_exposed_people",)


def test_weak_first_stage_gives_a_point_but_no_interval():
    data = cells(binary(5, 3), binary(995, 100), binary(1000, 100))
    result = complier_effect(**data, outcome="y")
    assert result.first_stage_f < WEAK_FIRST_STAGE_F
    assert result.estimate is not None
    assert result.standard_error is None and result.ci is None
    assert "weak_first_stage" in result.warnings and not result.reliable


def test_perfectly_explained_outcome_is_not_reported_as_certain():
    # Every exposed person converts and nobody else does: the residual has no variation.
    data = cells(binary(300, 300), binary(700, 0), binary(1000, 0))
    result = complier_effect(**data, outcome="y")
    assert result.estimate == pytest.approx(1.0, abs=1e-15)
    assert result.standard_error is None and "no_variation" in result.warnings


def test_bad_input_is_rejected():
    with pytest.raises(ValueError, match="unknown outcome"):
        intention_to_treat(binary(10, 1), binary(10, 1), "z")
    with pytest.raises(ValueError, match="at least one person"):
        intention_to_treat(binary(0, 0), binary(10, 1), "y")
    with pytest.raises(ValueError, match="alpha"):
        intention_to_treat(binary(10, 1), binary(10, 1), "y", alpha=1.0)
    with pytest.raises(ValueError, match="at least one person"):
        complier_effect(**cells(None, None, binary(10, 1)), outcome="y")
    with pytest.raises(ValueError, match="same columns"):
        intention_to_treat(binary(10, 1), Moments(("v",), 10, [1], [[1]]), "y")
    with pytest.raises(ValueError, match="nobody"):
        naive_comparison(**cells(None, None, None), outcome="y")


# --- known answers from simulation --------------------------------------------------------

WORLD = {"treatment_share": 0.85, "exposure_rate": 0.04, "effect": 0.10}


def draw_cells(truth, n, share, rng, reps):
    """Draw `reps` experiments from the population behind `simulate_compliance`.

    With a 0/1 outcome an experiment is just the counts of six kinds of people.
    """
    pi = truth.exposure_rate
    p_exposed = truth.complier_baseline + truth.cace
    p_unexposed = (truth.mean_control - pi * truth.complier_baseline) / (1 - pi)
    shares = [share * pi, share * (1 - pi), 1 - share]
    rates = [p_exposed, p_unexposed, truth.mean_control]
    probabilities = [s * q for s, p in zip(shares, rates, strict=True) for q in (p, 1 - p)]
    for counts in rng.multinomial(n, probabilities, size=reps).tolist():
        yield cells(
            *(binary(one + zero, one) for one, zero in zip(counts[::2], counts[1::2], strict=True))
        )


def test_cell_sampler_matches_the_person_level_simulator():
    data = simulate_compliance(400_000, seed=SEED, **WORLD)
    counts = next(draw_cells(data.truth, 400_000, 0.85, np.random.default_rng(SEED), 1))
    for name, mask in (
        ("treatment_exposed", data.exposure),
        ("treatment_unexposed", data.treatment & ~data.exposure),
        ("control_unexposed", ~data.treatment),
    ):
        cell = counts[name]
        assert cell.n == pytest.approx(mask.sum(), rel=0.05)
        rate = data.outcome[mask].mean()
        se = math.sqrt(rate * (1 - rate) * (1 / cell.n + 1 / mask.sum()))
        assert abs(cell.mean()[0] - rate) < 4 * se


def test_estimates_hit_the_known_answers():
    """Mean over 400 experiments of 20 million people, within 4 Monte Carlo errors."""
    truth = simulate_compliance(1, seed=0, **WORLD).truth
    values = []
    for data in draw_cells(truth, 20_000_000, 0.85, np.random.default_rng(SEED), 400):
        cace = complier_effect(**data, outcome="y")
        naive = naive_comparison(**data, outcome="y")
        values.append((cace.itt.estimate, cace.estimate, naive.estimate - cace.estimate))
    values = np.array(values)
    bias = truth.naive_difference - truth.cace
    error = values.std(axis=0, ddof=1) / math.sqrt(len(values))
    assert np.all(np.abs(values.mean(axis=0) - [truth.itt, truth.cace, bias]) < 4 * error)
    # The tolerance itself must be far below the bias being demonstrated.
    assert 4 * error[2] < 0.01 * bias


def test_naive_bias_is_the_self_selection_predicted_by_theory():
    """Person-level data: naive - CACE = what exposed people would do anyway - unexposed."""
    data = simulate_compliance(1_000_000, seed=SEED, **WORLD)
    truth = data.truth
    z, e, y = data.treatment, data.exposure, data.outcome.astype(float)
    groups = cells_from(z.astype(int), e.astype(int), y)
    naive = naive_comparison(**groups, outcome="y")
    selection = truth.complier_baseline - truth.mean_unexposed
    assert truth.naive_difference - truth.cace == pytest.approx(selection, abs=1e-12)
    assert abs(naive.estimate - (truth.cace + selection)) < 4 * naive.standard_error
    assert naive.estimate - truth.cace > 20 * naive.standard_error


def coverage(n, share, exposure_rate, reps=COVERAGE_REPS):
    world = {"treatment_share": share, "exposure_rate": exposure_rate, "effect": 0.10}
    truth = simulate_compliance(1, seed=0, **world).truth
    hits = np.zeros(2)
    for data in draw_cells(truth, n, share, np.random.default_rng(SEED), reps):
        result = complier_effect(**data, outcome="y")
        assert result.ci is not None
        for i, (ci, answer) in enumerate(((result.itt.ci, truth.itt), (result.ci, truth.cace))):
            hits[i] += ci[0] <= answer <= ci[1]
    return hits / reps


@pytest.mark.slow
@pytest.mark.parametrize("n, share, exposure_rate", [(20_000, 0.5, 0.2), (50_000, 0.85, 0.04)])
def test_interval_coverage(n, share, exposure_rate):
    itt, cace = coverage(n, share, exposure_rate)
    print(f"\ncoverage n={n} share={share} pi={exposure_rate}: ITT {itt:.4f}, CACE {cace:.4f}")
    assert 0.945 <= itt <= 0.955
    assert 0.945 <= cace <= 0.955
