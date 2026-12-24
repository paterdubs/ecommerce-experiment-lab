"""Shared helpers of part D: cells of the extracted funnel tables and the CSV writer."""

from __future__ import annotations

import csv

import pandas as pd

from explab import config
from explab.ga4 import check, extract, queries
from explab.stats.ratio import RatioEstimate, ratio_from_table

STEP_NAMES = dict(enumerate(check.STEPS, start=1))
# (step_from, step_to) of the closed funnel; the last pair is the whole funnel.
CLOSED_PAIRS = tuple((int(start), end) for start, end in extract.CLOSED_PAIRS)
ADJACENT_PAIRS = tuple(pair for pair in CLOSED_PAIRS if pair[1] == pair[0] + 1)
# The step choice only looks at transitions of people who already viewed a product.
ELIGIBLE_FROM = 2
# Main period first: it is the one every conclusion rests on.
PERIODS = ("main", "full")
MAIN_FIRST = queries.MAIN_START
MAIN_LAST = queries.MAIN_END


def write_csv(name: str, rows: list[dict]) -> None:
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RESULTS_DIR / name, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def select(
    table: pd.DataFrame,
    *,
    period: str,
    step_from: int | str,
    step_to: int,
    dimension: str = "all",
    value: str = "all",
    funnel: str = "closed",
) -> pd.DataFrame:
    """The distribution of one cell of `step_user_ratio`: one row per kind of person."""
    cell = table[
        (table["period"] == period)
        & (table["dimension"] == dimension)
        & (table["value"] == value)
        & (table["funnel"] == funnel)
        & (table["step_from"] == str(step_from))
        & (table["step_to"] == step_to)
    ]
    if cell.empty:
        raise ValueError(
            f"step_user_ratio has no row for {period}/{dimension}/{value}/{funnel} "
            f"{step_from} -> {step_to}"
        )
    return cell


def estimate(cell: pd.DataFrame) -> RatioEstimate:
    """Sessions reaching step_to per session reaching step_from, clustered by person."""
    return ratio_from_table(
        sessions=cell["sessions_from"].to_numpy(),
        converting_sessions=cell["sessions_to"].to_numpy(),
        users=cell["users"].to_numpy(),
    )


def per_person(successes: int, people: int) -> RatioEstimate:
    """A share of people, each counted once."""
    return ratio_from_table(
        sessions=[1, 1], converting_sessions=[0, 1], users=[people - successes, successes]
    )
