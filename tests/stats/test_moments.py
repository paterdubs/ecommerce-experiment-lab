import numpy as np
import pytest

from explab.stats.moments import Moments

NAMES = ("a", "b", "c")


def sample(n, seed=1, mean=(0.0, 1.0, -2.0), sd=(1.0, 2.0, 0.5)):
    rng = np.random.default_rng(seed)
    return np.asarray(mean) + np.asarray(sd) * rng.standard_normal((n, 3))


def test_mean_and_cov_match_numpy():
    x = sample(5000)
    m = Moments.from_array(x, NAMES)
    assert m.n == 5000
    np.testing.assert_allclose(m.mean(), x.mean(axis=0), rtol=1e-10)
    np.testing.assert_allclose(m.cov(), np.cov(x, rowvar=False), rtol=1e-10, atol=1e-13)


@pytest.mark.parametrize("sd", [1.0, 0.1, 0.01])
def test_precision_when_the_mean_is_large_compared_with_the_sd(sd):
    # 600,000 rows also crosses the internal chunk size.
    x = sample(600_000, mean=(25.0, 25.0, -25.0), sd=(sd, sd, sd))
    m = Moments.from_array(x.astype(np.float32), NAMES)
    exact = x.astype(np.float32).astype(np.float64)
    np.testing.assert_allclose(m.mean(), exact.mean(axis=0), rtol=1e-12)
    np.testing.assert_allclose(np.diag(m.cov()), exact.var(axis=0, ddof=1), rtol=1e-6)


def test_constant_column_is_exactly_zero_despite_rounding():
    x = sample(300_000)
    x[:, 0] = 25.3
    cov = Moments.from_array(x, NAMES).cov()
    assert np.all(cov[0] == 0) and np.all(cov[:, 0] == 0)
    assert cov[1, 1] > 0


def test_adding_disjoint_groups_equals_summarising_the_union():
    x = sample(1000)
    whole = Moments.from_array(x, NAMES)
    parts = Moments.from_array(x[:300], NAMES) + Moments.from_array(x[300:], NAMES)
    assert parts.n == whole.n
    np.testing.assert_allclose(parts.total, whole.total, rtol=1e-12)
    np.testing.assert_allclose(parts.cross, whole.cross, rtol=1e-12)


def test_select_reorders_columns():
    m = Moments.from_array(sample(100), NAMES)
    picked = m.select(["c", "a"])
    assert picked.columns == ("c", "a")
    np.testing.assert_array_equal(picked.total, m.total[[2, 0]])
    assert picked.cross[0, 1] == m.cross[2, 0]


def test_is_read_only_and_copies_its_input():
    total = np.zeros(3)
    m = Moments(NAMES, 0, total, np.zeros((3, 3)))
    total[0] = 9.0
    assert m.total[0] == 0.0
    with pytest.raises(ValueError):
        m.total[0] = 1.0


def test_empty_and_single_person_groups():
    empty = Moments.from_array(np.empty((0, 3)), NAMES)
    assert empty.n == 0
    with pytest.raises(ValueError, match="no mean"):
        empty.mean()
    one = Moments.from_array(sample(1), NAMES)
    with pytest.raises(ValueError, match="at least two"):
        one.cov()
    assert (empty + one).n == 1


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (((), 1, [], np.empty((0, 0))), "columns"),
        ((("a", "a"), 1, [0, 0], np.zeros((2, 2))), "columns"),
        ((("a",), -1, [0], [[0]]), "non-negative"),
        ((("a",), 1.5, [0], [[0]]), "non-negative"),
        ((("a",), 1, [0, 1], [[0]]), "shape"),
        ((("a",), 1, [np.nan], [[0]]), "finite"),
    ],
)
def test_rejects_bad_tables(args, message):
    with pytest.raises(ValueError, match=message):
        Moments(*args)


def test_rejects_bad_arrays_and_mismatched_groups():
    with pytest.raises(ValueError, match="shape"):
        Moments.from_array(np.zeros((4, 2)), NAMES)
    with pytest.raises(ValueError, match="finite"):
        Moments.from_array(np.full((4, 3), np.nan), NAMES)
    m = Moments.from_array(sample(10), NAMES)
    with pytest.raises(ValueError, match="same columns"):
        m + m.select(["b", "a", "c"])
    with pytest.raises(ValueError, match="unknown"):
        m.select(["z"])
    with pytest.raises(TypeError):
        m + 1
