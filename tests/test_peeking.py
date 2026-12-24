"""Tests for the peeking analysis. Only made-up data: no file under `data/` is needed."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import ttest_ind_from_stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))

import c_aa  # noqa: E402
import c_asos  # noqa: E402

from explab.stats.proportions import compare_proportions  # noqa: E402
from explab.stats.sequential import crossing_probabilities, sequential_boundaries  # noqa: E402

Z975 = c_aa.Z_SINGLE_LOOK


def shuffled_cells(n_people, n_successes, n_looks, n_runs, rng):
    """The long way: shuffle the people one by one, then cut the line into 2K pieces."""
    people = np.zeros(n_people, dtype=np.int64)
    people[:n_successes] = 1
    edges = np.concatenate(([0], np.cumsum(c_aa.cell_sizes(n_people, n_looks))))
    cells = np.empty((n_runs, 2 * n_looks), dtype=np.int64)
    for run in range(n_runs):
        line = rng.permutation(people)
        cells[run] = np.add.reduceat(line, edges[:-1])
    return cells


def sampled_cells(n_people, n_successes, n_looks, n_runs, rng):
    split = c_aa.random_split(n_people, n_successes, n_looks, n_runs, rng)
    return np.stack([split.successes_a, split.successes_b], axis=2).reshape(n_runs, -1)


@pytest.mark.parametrize(("n_people", "n_looks"), [(983_259, 28), (100, 7), (14, 7), (10, 1)])
def test_cells_cover_everyone_and_differ_by_at_most_one(n_people, n_looks):
    sizes = c_aa.cell_sizes(n_people, n_looks)

    assert sizes.shape == (2 * n_looks,)
    assert sizes.sum() == n_people
    assert sizes.max() - sizes.min() <= 1
    assert sizes.min() >= 1


def test_cells_reject_more_cells_than_people():
    with pytest.raises(ValueError):
        c_aa.cell_sizes(13, 7)


@pytest.mark.parametrize("n_successes", [0, 1, 37, 599, 600])
def test_every_run_keeps_the_number_of_successes(n_successes):
    cells = sampled_cells(600, n_successes, 3, 500, np.random.default_rng(1))

    assert np.all(cells.sum(axis=1) == n_successes)
    assert np.all((cells >= 0) & (cells <= c_aa.cell_sizes(600, 3)))


def test_hypergeometric_draws_match_shuffling_people_one_by_one():
    n_people, n_successes, n_looks, n_runs = 600, 90, 3, 20_000
    sizes = c_aa.cell_sizes(n_people, n_looks)
    share = sizes / n_people
    # Exact mean and covariance of the successes per cell under a random shuffle.
    mean = n_successes * share
    factor = n_successes * (n_people - n_successes) / (n_people - 1)
    covariance = factor * (np.diag(share) - np.outer(share, share))

    for cells in (
        shuffled_cells(n_people, n_successes, n_looks, n_runs, np.random.default_rng(2)),
        sampled_cells(n_people, n_successes, n_looks, n_runs, np.random.default_rng(3)),
    ):
        standard_error = np.sqrt(np.diag(covariance) / n_runs)
        assert np.all(np.abs(cells.mean(axis=0) - mean) < 4 * standard_error)
        assert np.abs(np.cov(cells.T) - covariance).max() < 0.05 * covariance.max()


def test_z_of_counts_matches_the_library_comparison():
    z = c_aa.proportion_z(np.array([30, 0, 50]), np.array([45, 0, 50]), 500, 500)
    expected = compare_proportions(
        control_conversions=30, control_users=500, treatment_conversions=45, treatment_users=500
    ).z

    assert z[0] == pytest.approx(expected, rel=1e-12)
    assert z[1] == 0  # no conversions at all: nothing can be significant
    assert z[2] == 0


def test_z_is_zero_when_everyone_converts():
    assert c_aa.proportion_z(np.array([20]), np.array([20]), 20, 20)[0] == 0


def test_z_of_means_matches_scipy_welch_statistic():
    z = c_asos.mean_difference_z(
        mean_c=2.0, mean_t=2.3, variance_c=4.0, variance_t=6.0, n_c=900, n_t=1100
    )
    welch = ttest_ind_from_stats(2.3, np.sqrt(6.0), 1100, 2.0, np.sqrt(4.0), 900, equal_var=False)

    assert z == pytest.approx(welch.statistic, rel=1e-12)


def test_counting_a_win_that_is_lost_again():
    z = np.array([0.5, 2.5, -0.1, 1.0])
    bounds = np.array([4.0, 3.0, 2.4, 2.0])

    naive = c_asos.peek_summary(z, np.full(4, Z975))
    sequential = c_asos.peek_summary(z, bounds)

    assert naive == {
        "ever": True,
        "significant_looks": 1,
        "final": False,
        "lost": True,
        "first_index": 1,
    }
    assert sequential["ever"] is False
    assert sequential["first_index"] is None


def test_significant_at_the_end_is_not_counted_as_lost():
    summary = c_asos.peek_summary(np.array([2.5, 0.2, -3.0]), np.full(3, Z975))

    assert summary["ever"] and summary["final"] and not summary["lost"]
    assert summary["significant_looks"] == 2


def test_one_look_can_never_be_lost():
    summary = c_asos.peek_summary(np.array([3.0]), np.array([Z975]))

    assert summary["ever"] and summary["final"] and not summary["lost"]


def test_schedule_skips_looks_without_new_information():
    # Totals: repeated, falling back, above the final count, then the final one.
    indices, fractions = c_asos.schedule(np.array([100, 100, 500, 499, 1001, 1000.01, 1000]))

    assert indices.tolist() == [0, 2, 6]
    assert fractions.tolist() == [0.1, 0.5, 1.0]


def asos_rows(metric_id, variances, means, counts):
    n = len(means)
    return pd.DataFrame(
        {
            "experiment_id": ["e1"] * n,
            "variant_id": [1] * n,
            "metric_id": [metric_id] * n,
            "time_since_start": np.arange(1.0, n + 1),
            "count_c": counts,
            "count_t": counts,
            "mean_c": [0.1] * n,
            "mean_t": means,
            "variance_c": variances,
            "variance_t": variances,
        }
    )


def test_rows_with_missing_or_zero_variance_are_left_out():
    frame = asos_rows(1, [np.nan, 0.0, 0.09, 0.09], [0.5, 0.5, 0.1, 0.1], [10, 20, 500, 1000])

    assert c_asos.bad_variance(frame).tolist() == [True, True, False, False]
    pairs, looks = c_asos.analyse(frame)

    assert pairs.loc[0, "rows"] == 4
    assert pairs.loc[0, "bad_rows"] == 2
    assert pairs.loc[0, "valid_rows"] == 2
    # The two rows with a large gap were the broken ones, so nothing is ever significant.
    assert not pairs.loc[0, "naive_ever"]
    assert len(looks) == 2


def test_pair_without_any_usable_row_is_reported_not_dropped():
    pairs, looks = c_asos.analyse(asos_rows(1, [0.0, 0.0], [0.1, 0.2], [10, 20]))

    assert pairs.loc[0, "valid_rows"] == 0
    assert pairs.loc[0, "schedule_looks"] == 0
    assert looks.empty


def test_only_the_variance_of_a_proportion_marks_a_metric_as_binary():
    means = [0.1, 0.2]
    binary = asos_rows(1, [0.09, 0.09], [0.1, 0.1], [100, 200])
    other = asos_rows(2, [3.0, 3.0], means, [100, 200])

    assert c_asos.binary_metrics(pd.concat([binary, other])) == [1]


def test_final_only_and_every_look_rules_on_a_single_look():
    rows = c_aa.false_alarm_rows(
        "visit", 10_000, 500, n_looks=1, n_runs=2_000, rng=np.random.default_rng(4)
    )
    rates = {row["rule"]: row["false_alarm_rate"] for row in rows[0]}

    assert rates["every_look_1_96"] == rates["final_look_only"]


@pytest.mark.slow
@pytest.mark.parametrize("n_looks", [7, 14, 28])
def test_random_splits_reproduce_the_exact_error_rates(n_looks):
    n_runs = 100_000
    rows, _ = c_aa.false_alarm_rows(
        "visit", 1_000_000, 50_000, n_looks=n_looks, n_runs=n_runs, rng=np.random.default_rng(5)
    )
    fractions = np.arange(1, n_looks + 1) / n_looks
    naive = crossing_probabilities(fractions, [Z975] * n_looks).total
    expected = {
        "every_look_1_96": naive,
        "final_look_only": 0.05,
        "obrien_fleming": sequential_boundaries(fractions).type_i_error,
        "pocock": sequential_boundaries(fractions, spending="pocock").type_i_error,
    }

    for row in rows:
        target = expected[row["rule"]]
        standard_error = np.sqrt(target * (1 - target) / n_runs)
        assert abs(row["false_alarm_rate"] - target) < 4 * standard_error, row["rule"]


@pytest.mark.slow
def test_shuffling_people_gives_the_same_false_alarm_rate():
    n_people, n_successes, n_looks, n_runs = 20_000, 1_000, 14, 8_000
    half = c_aa.cell_sizes(n_people, n_looks).reshape(n_looks, 2)
    totals = np.cumsum(half, axis=0)

    rates = []
    for make, seed in ((shuffled_cells, 6), (sampled_cells, 7)):
        cells = make(n_people, n_successes, n_looks, n_runs, np.random.default_rng(seed))
        wins = np.cumsum(cells.reshape(n_runs, n_looks, 2), axis=1)
        z = c_aa.proportion_z(wins[..., 0], wins[..., 1], totals[:, 0], totals[:, 1])
        rates.append(np.mean(np.any(np.abs(z) >= Z975, axis=1)))

    pooled = np.mean(rates)
    assert abs(rates[0] - rates[1]) < 4 * np.sqrt(2 * pooled * (1 - pooled) / n_runs)
