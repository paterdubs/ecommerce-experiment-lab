"""Checks of the funnel and ASOS result tables: the code that builds them and what is committed.

Everything read here is committed to the repository, so no network and no raw file is needed.
"""

import csv
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from explab import config
from explab.ga4 import extract

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))

import c_asos  # noqa: E402
import d_design  # noqa: E402
import d_funnel  # noqa: E402

UNRECORDED_CARTS = "sessions_lost_bound_if_unrecorded_carts_added"


def results(name: str, directory: Path = config.RESULTS_DIR) -> pd.DataFrame:
    return pd.read_csv(directory / f"{name}.csv", dtype={"experiment_id": str})


def weeks(total: int, per_day: float) -> int:
    return math.ceil(total / per_day / 7)


# --- sample sizes: the weeks are counted in the unit of the sample -----------------------


def test_a_sample_of_sessions_fills_up_with_sessions_not_with_new_people():
    baselines = [
        {
            "metric": unit,
            "scenario": "all",
            "entry_step": 2,
            "step_name": "view_item",
            "unit": unit,
            "rate": 0.2,
        }
        for unit in ("person", "session")
    ]
    traffic = [
        {"scenario": "all", "entry_step": 2, "new_users_per_day": 100.0, "sessions_per_day": 900.0}
    ]

    rows = d_design.size_rows(baselines, traffic, chosen_step=2)

    for row in rows:
        per_day = 900.0 if row["baseline_unit"] == "session" else 100.0
        assert row["units_per_day"] == per_day
        assert row["enrolment_weeks"] == weeks(row["total_users"], per_day)
        assert row["new_users_per_day"] == 100.0


def test_committed_weeks_follow_from_the_committed_traffic():
    traffic = results("d_traffic").set_index(["scenario", "entry_step"])

    for row in results("d_sample_size").itertuples():
        day = traffic.loc[(row.scenario, row.entry_step)]
        per_day = day.sessions_per_day if row.baseline_unit == "session" else day.new_users_per_day
        key = (row.metric, row.scenario, row.entry_step, row.relative_mde)
        assert row.enrolment_weeks == weeks(row.total_users, per_day), key


# --- the unrecorded carts check is a bound, not a count of different sessions ------------


def test_unrecorded_carts_check_takes_the_side_that_is_hardest_on_the_choice():
    funnel, table = extract.load("funnel"), extract.load("step_user_ratio")
    main = funnel[funnel["session_date"] >= "20201126"]
    totals = main.groupby("step_number")[["sessions_closed", "sessions_open"]].sum()
    missed = totals["sessions_open"] - totals["sessions_closed"]
    lost = totals["sessions_closed"][2] - totals["sessions_closed"][3]

    rows = {r["check"]: r for r in d_funnel.robustness_rows(funnel, table, (2, 3))}

    # A session can have both a checkout and a purchase outside the closed funnel, and the
    # published counts cannot tell how many do: the sum is the most there can be.
    assert rows[UNRECORDED_CARTS]["chosen_step_value"] == lost - (missed[4] + missed[5])
    assert rows[UNRECORDED_CARTS]["chosen_step_value"] <= lost - max(missed[4], missed[5])


@pytest.mark.parametrize("directory", [config.RESULTS_DIR, config.PUBLISHED_DIR])
def test_committed_unrecorded_carts_check_is_named_as_a_bound(directory):
    checks = set(results("d_robustness", directory)["check"])

    assert UNRECORDED_CARTS in checks
    assert "sessions_lost_if_unrecorded_carts_added" not in checks


# --- ASOS: the data quality counts of a subset describe that subset ----------------------


def comparison(name: str, usable: int, broken: int = 0, broken_last: bool = False) -> pd.DataFrame:
    """One comparison with `usable` time points and `broken` ones with a zero variance."""
    variance = [0.0] * broken + [0.09] * usable
    if broken_last:
        variance = variance[::-1]
    n = len(variance)
    return pd.DataFrame(
        {
            "experiment_id": [name] * n,
            "variant_id": [1] * n,
            "metric_id": [1] * n,
            "time_since_start": np.arange(1.0, n + 1),
            "count_c": 100 * np.arange(1, n + 1),
            "count_t": 100 * np.arange(1, n + 1),
            "mean_c": [0.1] * n,
            "mean_t": [0.1] * n,
            "variance_c": variance,
            "variance_t": variance,
        }
    )


def test_subset_rows_of_the_asos_summary_count_only_their_own_comparisons():
    frame = pd.concat(
        [
            comparison("short", usable=3, broken=1, broken_last=True),
            comparison("long", usable=20, broken=2),
            comparison("empty", usable=0, broken=2),
        ]
    )
    pairs, _ = c_asos.analyse(frame)

    found = {row["subset"]: row for row in c_asos.summarise(pairs)}

    columns = (
        "comparisons",
        "comparisons_without_usable_rows",
        "rows",
        "bad_rows",
        "comparisons_last_row_left_out",
    )
    counts = {name: tuple(row[c] for c in columns) for name, row in found.items()}
    assert counts == {
        "all": (2, 1, 28, 5, 1),
        "fewer_than_5_looks": (1, 1, 6, 3, 1),
        "at_least_14_looks": (1, 0, 22, 2, 0),
    }


def test_committed_asos_summary_agrees_with_the_committed_comparisons():
    pairs = results("c_asos_pairs")
    with open(config.RESULTS_DIR / "c_asos_summary.csv", encoding="utf-8", newline="") as handle:
        summary = list(csv.DictReader(handle))

    for row in summary:
        part = pairs[pairs["metric_id"] == int(row["metric_id"])]
        if row["subset"] == "fewer_than_5_looks":
            part = part[part["schedule_looks"] < 5]
        elif row["subset"] == "at_least_14_looks":
            part = part[part["schedule_looks"] >= 14]
        used = part[part["valid_rows"] > 0]
        expected = {
            "comparisons": len(used),
            "comparisons_without_usable_rows": int((part["valid_rows"] == 0).sum()),
            "rows": int(part["rows"].sum()),
            "bad_rows": int(part["bad_rows"].sum()),
            "comparisons_last_row_left_out": int(used["last_row_left_out"].sum()),
        }
        found = {column: int(row[column]) for column in expected}
        assert found == expected, (row["metric_id"], row["subset"])
