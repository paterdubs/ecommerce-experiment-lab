import itertools

import numpy as np
import pytest
from scipy.stats import binomtest, chisquare

from explab.stats.srm import MIN_EXPECTED_COUNT, srm_test

SEED = 20261224
DRAWS = 20_000

SHARES = [(0.5, 0.5), (0.85, 0.15), (0.99, 0.01), (1 / 3, 1 / 3, 1 / 3), (0.7, 0.1, 0.1, 0.1)]
TOTALS = [1000, 5000, 100_000, 10**7]
TILTS = [0.0, 0.001, 0.02]


def counts(shares, total, tilt):
    values = [round(total * s) for s in shares]
    moved = round(total * tilt * min(shares))
    values[0] += moved
    values[1] -= moved
    return values


GRID = [(counts(s, n, t), s) for s, n, t in itertools.product(SHARES, TOTALS, TILTS)]


def test_grid_is_large_enough():
    assert len(GRID) >= 50


@pytest.mark.parametrize("observed,shares", GRID)
def test_matches_scipy_chisquare(observed, shares):
    result = srm_test(observed, shares)
    total = sum(observed)
    expected = np.array(shares) / sum(shares) * total
    reference = chisquare(observed, expected)
    np.testing.assert_allclose(result.statistic, reference.statistic, rtol=1e-8)
    np.testing.assert_allclose(result.p_value, reference.pvalue, rtol=1e-8)
    assert result.dof == len(shares) - 1
    assert result.method == "chi_square" and result.reliable
    assert result.mismatch == (reference.pvalue < 0.001)


def test_reports_shares_and_counts():
    result = srm_test([5200, 4800], [0.5, 0.5])
    assert result.observed == (5200, 4800)
    assert result.expected_counts == (5000.0, 5000.0)
    assert result.observed_shares == (0.52, 0.48)
    assert result.expected_shares == (0.5, 0.5)
    assert result.threshold == 0.001
    assert result.mismatch


def test_order_of_groups_does_not_matter():
    a = srm_test([8600, 1400], [0.85, 0.15])
    b = srm_test([1400, 8600], [0.15, 0.85])
    np.testing.assert_allclose(a.p_value, b.p_value, rtol=1e-12)


def test_far_tail_p_value_is_not_rounded_to_zero():
    assert 0 < srm_test([10_600, 9400], [0.5, 0.5]).p_value < 1e-16


@pytest.mark.parametrize("observed", [[0, 8], [3, 5], [8, 0]])
def test_small_two_group_sample_uses_the_exact_binomial_test(observed):
    result = srm_test(observed, [0.5, 0.5])
    assert result.method == "binomial_exact" and result.reliable
    np.testing.assert_allclose(result.p_value, binomtest(observed[0], 8, 0.5).pvalue, rtol=1e-12)


def test_rare_group_with_large_total_is_exact_too():
    result = srm_test([999, 1], [0.997, 0.003])
    assert MIN_EXPECTED_COUNT > 1000 * 0.003
    assert result.method == "binomial_exact"


def test_small_multi_group_sample_is_marked_unreliable():
    result = srm_test([4, 3, 5], [1 / 3, 1 / 3, 1 / 3])
    assert result.method == "chi_square" and not result.reliable


@pytest.mark.parametrize(
    "observed,shares,kwargs,name",
    [
        ([10], [1.0], {}, "observed"),
        ([10, 10], [0.5, 0.3, 0.2], {}, "expected_shares"),
        ([10, -1], [0.5, 0.5], {}, "observed"),
        ([10, 1.5], [0.5, 0.5], {}, "observed"),
        ([0, 0], [0.5, 0.5], {}, "observed"),
        ([10, 10], [1.0, 0.0], {}, "expected_shares"),
        ([10, 10], [0.6, 0.6], {}, "expected_shares"),
        ([10, 10], [85, 15], {}, "expected_shares"),
        ([10, 10], [float("nan"), 0.5], {}, "expected_shares"),
        ([10, 10], [0.5, 0.5], {"threshold": 1.0}, "threshold"),
    ],
)
def test_rejects_nonsense(observed, shares, kwargs, name):
    with pytest.raises(ValueError, match=name):
        srm_test(observed, shares, **kwargs)


@pytest.mark.slow
@pytest.mark.parametrize("shares", [(0.5, 0.5), (0.85, 0.15), (0.6, 0.2, 0.2)])
@pytest.mark.parametrize("threshold", [0.05, 0.001])
def test_type_one_error(shares, threshold):
    rng = np.random.default_rng(SEED)
    samples = rng.multinomial(20_000, shares, DRAWS)
    cache = {}
    rejected = 0
    for row in map(tuple, samples.tolist()):
        if row not in cache:
            cache[row] = srm_test(row, shares, threshold=threshold).mismatch
        rejected += cache[row]
    rate = rejected / DRAWS
    error = (threshold * (1 - threshold) / DRAWS) ** 0.5
    print(f"type I shares={shares} threshold={threshold} rate={rate:.5f} mc_se={error:.5f}")
    assert abs(rate - threshold) < 3 * error
