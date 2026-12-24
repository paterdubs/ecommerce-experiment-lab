"""Part D: where the GA4 funnel loses sessions, and what an experiment there would need.

D1 funnel rates with person-level intervals and D2 the same by device and recorded traffic
source are here; D3 (baselines, traffic, sample sizes) is in `d_design`, D4 (A/A splits of
real users) in `d_aa`. Only the aggregate tables in `data/published/ga4/` are read, so no
network is needed. Writes `reports/results/d_*.csv`. Run with

    uv run --no-sync python analysis/d_funnel.py

Everything here is a description of what was recorded. No difference between steps,
devices or channels is a causal effect.

Step choice, written down in `notes_funnel.md`: among the transitions after a product view
(view_item -> add_to_cart -> begin_checkout -> purchase), the one that loses the most
SESSIONS in the main period of the closed funnel.

A person with sessions on several devices or channels is counted in each of those groups,
so two groups are not independent samples and their comparison is only approximate.
"""

from __future__ import annotations

import csv

import d_aa
import d_design
import d_plan
import pandas as pd
from d_common import (
    ADJACENT_PAIRS,
    CLOSED_PAIRS,
    ELIGIBLE_FROM,
    MAIN_FIRST,
    MAIN_LAST,
    PERIODS,
    STEP_NAMES,
    estimate,
    per_person,
    select,
    write_csv,
)

from explab import config
from explab.ga4 import extract
from explab.stats.ratio import compare_ratios

DIMENSIONS = {"device": "device_category", "channel": "traffic_source_channel"}
# Reference group of each comparison: the largest group whose value is known.
REFERENCES = {"device": "desktop", "channel": "google / organic"}
DATE_RANGES = {
    "before_main": ("20201101", "20201125"),
    "main": (MAIN_FIRST, MAIN_LAST),
    "full": ("20201101", "20210131"),
}
# People with more sessions than this at a step are dropped in one robustness check.
HEAVY_SESSIONS = 5


# --- D1: rates ---------------------------------------------------------------------------


def rate_row(table: pd.DataFrame, **key) -> dict:
    """One rate with its delta-method interval and what counting sessions would claim."""
    cell = select(table, **key)
    result = estimate(cell)
    start = key["step_from"]
    low, high = result.ci if result.ci else (None, None)
    return {
        "period": key["period"],
        "funnel": key.get("funnel", "closed"),
        "dimension": key.get("dimension", "all"),
        "value": key.get("value", "all"),
        "step_from": start,
        "step_from_name": STEP_NAMES.get(start, start),
        "step_to": key["step_to"],
        "step_to_name": STEP_NAMES[key["step_to"]],
        "sessions_from": result.total_sessions,
        "sessions_to": result.total_converting_sessions,
        "n_users": result.n_users,
        "rate": result.ratio,
        "ci_low": low,
        "ci_high": high,
        "se": result.standard_error,
        "session_se": result.session_level_standard_error,
        "design_effect": result.design_effect,
        # Width of the honest interval over the width of the session-level one.
        "ci_width_ratio": result.standard_error / result.session_level_standard_error,
        "reliable": result.reliable,
    }


def funnel_rate_rows(table: pd.DataFrame) -> list[dict]:
    rows = []
    for period in PERIODS:
        for start, end in CLOSED_PAIRS:
            rows.append(rate_row(table, period=period, step_from=start, step_to=end))
        for step in STEP_NAMES:
            rows.append(
                rate_row(
                    table, period=period, funnel="open", step_from="all_sessions", step_to=step
                )
            )
    return rows


def loss(cell: pd.DataFrame) -> dict:
    """Sessions and people that stop between the two steps of a cell."""
    sessions_from = int((cell["sessions_from"] * cell["users"]).sum())
    sessions_to = int((cell["sessions_to"] * cell["users"]).sum())
    return {
        "sessions_from": sessions_from,
        "sessions_to": sessions_to,
        "sessions_lost": sessions_from - sessions_to,
        "people_reached": int(cell["users"].sum()),
        # No session of theirs went on to the next step.
        "people_never_passed": int(cell.loc[cell["sessions_to"] == 0, "users"].sum()),
    }


def ranks(values: dict) -> dict:
    """1 for the largest value; ties are broken by the order of the steps."""
    ordered = sorted(values, key=lambda key: (-values[key], key))
    return {key: position for position, key in enumerate(ordered, start=1)}


def dropoff_rows(table: pd.DataFrame) -> list[dict]:
    rows = []
    for period in PERIODS:
        losses = {
            start: loss(select(table, period=period, step_from=start, step_to=end))
            for start, end in ADJACENT_PAIRS
        }
        eligible = {k: v for k, v in losses.items() if k >= ELIGIBLE_FROM}
        by_sessions = ranks({k: v["sessions_lost"] for k, v in eligible.items()})
        by_people = ranks({k: v["people_never_passed"] for k, v in eligible.items()})
        total = sum(v["sessions_lost"] for v in losses.values())
        for start, end in ADJACENT_PAIRS:
            numbers = losses[start]
            rows.append(
                {
                    "period": period,
                    "step_from": start,
                    "step_from_name": STEP_NAMES[start],
                    "step_to": end,
                    "step_to_name": STEP_NAMES[end],
                    **numbers,
                    "share_of_all_lost_sessions": numbers["sessions_lost"] / total,
                    "eligible": start >= ELIGIBLE_FROM,
                    "rank_by_sessions_lost": by_sessions.get(start),
                    "rank_by_people_lost": by_people.get(start),
                    "chosen": period == "main" and by_sessions.get(start) == 1,
                }
            )
    return rows


def chosen_pair(dropoff: list[dict]) -> tuple[int, int]:
    (row,) = [r for r in dropoff if r["chosen"]]
    return row["step_from"], row["step_to"]


# --- D2: devices and channels ------------------------------------------------------------


def group_values(table: pd.DataFrame, dimension: str) -> list[str]:
    return sorted(table.loc[table["dimension"] == dimension, "value"].unique())


def segment_rows(table: pd.DataFrame) -> list[dict]:
    """Two questions per group: how well does it pass a step, and how many does it lose."""
    rows = []
    for period in PERIODS:
        for dimension in DIMENSIONS:
            values = group_values(table, dimension)
            for start, end in CLOSED_PAIRS:
                key = {"period": period, "step_from": start, "step_to": end}
                total = loss(select(table, **key))
                groups = {
                    value: loss(select(table, **key, dimension=dimension, value=value))
                    for value in values
                }
                sessions = sum(g["sessions_from"] for g in groups.values())
                if sessions != total["sessions_from"]:
                    raise ValueError(f"{dimension} groups do not add up to the total sessions")
                memberships = sum(g["people_reached"] for g in groups.values())
                for value in values:
                    group = groups[value]
                    row = rate_row(table, **key, dimension=dimension, value=value)
                    row |= {
                        "sessions_lost": group["sessions_lost"],
                        "share_of_sessions_from": group["sessions_from"] / total["sessions_from"],
                        "share_of_sessions_lost": group["sessions_lost"] / total["sessions_lost"],
                        # People counted in more than one group, relative to all people.
                        "overlap_share": memberships / total["people_reached"] - 1,
                    }
                    rows.append(row)
    return rows


def comparison_rows(table: pd.DataFrame) -> list[dict]:
    """Each group against the reference group, main period. Approximate: groups overlap."""
    rows = []
    for dimension, reference in REFERENCES.items():
        for value in group_values(table, dimension):
            if value == reference:
                continue
            for start, end in CLOSED_PAIRS:
                key = {"period": "main", "step_from": start, "step_to": end}
                base = estimate(select(table, **key, dimension=dimension, value=reference))
                group = estimate(select(table, **key, dimension=dimension, value=value))
                result = compare_ratios(base, group)
                low, high = result.difference_ci
                rows.append(
                    {
                        "dimension": dimension,
                        "value": value,
                        "reference": reference,
                        "step_from_name": STEP_NAMES[start],
                        "step_to_name": STEP_NAMES[end],
                        "rate": group.ratio,
                        "n_users": group.n_users,
                        "reference_rate": base.ratio,
                        "reference_n_users": base.n_users,
                        "difference": result.difference,
                        "ci_low": low,
                        "ci_high": high,
                        "ci_excludes_zero": not low <= 0 <= high,
                    }
                )
    return rows


# --- periods, data quality and robustness ------------------------------------------------


def between(funnel: pd.DataFrame, first: str, last: str) -> pd.DataFrame:
    return funnel[(funnel["session_date"] >= first) & (funnel["session_date"] <= last)]


def period_rows(funnel: pd.DataFrame) -> list[dict]:
    """Session counts of every step before, inside and across the main period."""
    rows = []
    for period, (first, last) in DATE_RANGES.items():
        part = between(funnel, first, last)
        daily = part.groupby(["session_date", "step_number"])[
            ["sessions_closed", "sessions_open"]
        ].sum()
        for kind in ("closed", "open"):
            for step, name in STEP_NAMES.items():
                per_day = daily.xs(step, level="step_number")[f"sessions_{kind}"]
                rows.append(
                    {
                        "period": period,
                        "first_date": first,
                        "last_date": last,
                        "days": len(per_day),
                        "funnel": kind,
                        "step_number": step,
                        "step_name": name,
                        "sessions": int(per_day.sum()),
                        "all_sessions": int(part.loc[part["step_number"] == step, "n"].sum()),
                        "days_without_step": int((per_day == 0).sum()),
                    }
                )
    return rows


def weekly_rows(funnel: pd.DataFrame) -> list[dict]:
    """Step rates week by week of the main period: is one pooled baseline a fair summary?

    Sessions are the unit here, because the tables have no person counts per week, so the
    intervals are somewhat too narrow. The last week is shorter than seven days.
    """
    main = between(funnel, MAIN_FIRST, MAIN_LAST)
    days = pd.to_datetime(main["session_date"], format="%Y%m%d")
    week = (days - pd.Timestamp(MAIN_FIRST)).dt.days // 7
    rows = []
    for number, part in main.groupby(week):
        sessions = part.groupby("step_number")["sessions_closed"].sum()
        for start, end in ADJACENT_PAIRS:
            result = per_person(int(sessions[end]), int(sessions[start]))
            low, high = result.ci
            rows.append(
                {
                    "week": int(number) + 1,
                    "first_date": part["session_date"].min(),
                    "last_date": part["session_date"].max(),
                    "days": part["session_date"].nunique(),
                    "step_from_name": STEP_NAMES[start],
                    "step_to_name": STEP_NAMES[end],
                    "sessions_from": int(sessions[start]),
                    "sessions_to": int(sessions[end]),
                    "rate": result.ratio,
                    "ci_low_session_level": low,
                    "ci_high_session_level": high,
                }
            )
    return rows


def step_sessions(periods: list[dict]) -> dict[tuple[str, str, int], int]:
    return {(r["period"], r["funnel"], r["step_number"]): r["sessions"] for r in periods}


def read_results(name: str) -> list[dict]:
    with open(config.RESULTS_DIR / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def check_control_totals(periods: list[dict]) -> None:
    """The full-period funnel must be the one `explab ga4 check` measured."""
    totals = step_sessions(periods)
    control = {
        (r["metric"], r["dimension"]): int(r["n_first"]) for r in read_results("ga4_control.csv")
    }
    for kind in ("closed", "open"):
        for step, name in STEP_NAMES.items():
            found, expected = totals[("full", kind, step)], control[(f"{kind}_funnel", name)]
            if found != expected:
                raise ValueError(f"{kind} funnel, {name}: {found} != control {expected}")


def quality_rows(funnel: pd.DataFrame, periods: list[dict]) -> list[dict]:
    """How much of the data is unclear, with the source of each count."""
    rows = []

    def add(issue: str, period: str, count: int, of: int, source: str) -> None:
        rows.append(
            {
                "issue": issue,
                "period": period,
                "count": count,
                "of": of,
                "share": count / of,
                "source": source,
            }
        )

    totals = step_sessions(periods)
    for period in DATE_RANGES:
        part = between(funnel, *DATE_RANGES[period])
        cells = part[part["step_number"] == 1]
        sessions = int(cells["n"].sum())
        for dimension, column in DIMENSIONS.items():
            unknown = int(cells.loc[cells[column] == "unknown", "n"].sum())
            add(f"sessions_with_unknown_{dimension}", period, unknown, sessions, "funnel")
        add(
            "sessions_without_session_start",
            period,
            sessions - totals[(period, "closed", 1)],
            sessions,
            "funnel",
        )
        for step in (4, 5):
            events = totals[(period, "open", step)]
            add(
                f"{STEP_NAMES[step]}_sessions_outside_closed_funnel",
                period,
                events - totals[(period, "closed", step)],
                events,
                "funnel",
            )

    traps = {(r["trap"], r["metric"]): r["n"] for r in read_results("ga4_traps.csv")}
    control = {r["metric"]: r["n_first"] for r in read_results("ga4_control.csv")}
    add(
        "users_with_several_traffic_source_values",
        "full",
        int(traps[("K14", "users_with_several_first_acquisitions")]),
        int(control["users"]),
        "ga4_traps",
    )
    add(
        "purchase_events_without_transaction_id",
        "full",
        int(traps[("K18", "events_without_valid_transaction_id")]),
        int(traps[("K18", "purchase_events")]),
        "ga4_traps",
    )
    return rows


def robustness_rows(funnel: pd.DataFrame, table: pd.DataFrame, chosen: tuple) -> list[dict]:
    """Other explanations of the choice: would the same step still lose the most?"""
    start = chosen[0]
    others = [pair for pair in ADJACENT_PAIRS if pair[0] >= ELIGIBLE_FROM and pair != chosen]
    rows = []

    def add(check: str, chosen_value, other_value, holds: bool) -> None:
        rows.append(
            {
                "check": check,
                "step_from_name": STEP_NAMES[chosen[0]],
                "step_to_name": STEP_NAMES[chosen[1]],
                "chosen_step_value": chosen_value,
                "compared_value": other_value,
                "holds": bool(holds),
            }
        )

    main = between(funnel, MAIN_FIRST, MAIN_LAST)
    daily = main.groupby(["session_date", "step_number"])["sessions_closed"].sum().unstack()
    entries = [start, *(pair[0] for pair in others)]
    daily_loss = pd.DataFrame({k: daily[k] - daily[k + 1] for k in entries})
    wins = int((daily_loss.drop(columns=start).max(axis=1) < daily_loss[start]).sum())
    add("days_where_chosen_step_loses_most_of_eligible", wins, len(daily_loss), wins == len(daily))

    def lost(pair: tuple, **key) -> int:
        cell = select(table, period="main", step_from=pair[0], step_to=pair[1], **key)
        return loss(cell)["sessions_lost"]

    def light_users_lost(pair: tuple) -> int:
        cell = select(table, period="main", step_from=pair[0], step_to=pair[1])
        return loss(cell[cell["sessions_from"] <= HEAVY_SESSIONS])["sessions_lost"]

    value, rival = light_users_lost(chosen), max(map(light_users_lost, others))
    heavy = f"sessions_lost_without_people_above_{HEAVY_SESSIONS}_sessions"
    add(heavy, value, rival, value > rival)

    # Suppose add_to_cart was not recorded in every checkout or purchase session that the
    # closed funnel misses, and give all of them to the cart step and none to the next one.
    # A session can be in both groups and the published counts cannot tell how many are, so
    # adding the two gives the MOST sessions there can be: the hardest case for the choice.
    totals = main.groupby("step_number")[["sessions_closed", "sessions_open"]].sum()
    missed = totals["sessions_open"] - totals["sessions_closed"]
    at_most = int(missed[4] + missed[5])
    value = lost(chosen) - at_most
    rival = max(lost(pair) + (at_most if pair[0] == 3 else 0) for pair in others)
    add("sessions_lost_bound_if_unrecorded_carts_added", value, rival, value > rival)

    # Unrecorded carts needed before the next transition would lose as many sessions.
    needed = (lost(chosen) - lost((3, 4))) // 2 + 1
    recorded = int(totals.loc[3, "sessions_closed"])
    add("unrecorded_carts_needed_to_change_choice", needed, recorded, needed > at_most)

    groups = [
        (dimension, value) for dimension in DIMENSIONS for value in group_values(table, dimension)
    ]
    agree = sum(
        lost(chosen, dimension=d, value=v) > max(lost(p, dimension=d, value=v) for p in others)
        for d, v in groups
    )
    add("device_and_channel_groups_with_the_same_choice", agree, len(groups), agree == len(groups))
    return rows


# --- run ---------------------------------------------------------------------------------


def main() -> None:
    funnel = extract.load("funnel")
    table = extract.load("step_user_ratio")

    periods = period_rows(funnel)
    check_control_totals(periods)
    write_csv("d_period_totals.csv", periods)
    write_csv("d_weekly.csv", weekly_rows(funnel))
    write_csv("d_data_quality.csv", quality_rows(funnel, periods))

    write_csv("d_funnel_rates.csv", funnel_rate_rows(table))
    dropoff = dropoff_rows(table)
    write_csv("d_dropoff.csv", dropoff)
    chosen = chosen_pair(dropoff)
    write_csv("d_robustness.csv", robustness_rows(funnel, table, chosen))
    write_csv("d_segments.csv", segment_rows(table))
    write_csv("d_segment_compare.csv", comparison_rows(table))

    baselines, traffic, sizes = d_design.run(extract.load("daily_users"), table, funnel, chosen[0])
    write_csv("d_baseline.csv", baselines)
    write_csv("d_traffic.csv", traffic)
    write_csv("d_sample_size.csv", sizes)

    write_csv("d_aa.csv", d_aa.run(extract.load("user_ratio"), table))
    d_plan.main()  # reads the files written above
    print("Wrote reports/results/d_*.csv")


if __name__ == "__main__":
    main()
