"""D3: baselines, daily traffic and sample sizes for an experiment at each entry step.

The unit of assignment is the person. An entry step is the step of the closed funnel at
which a person would be put into the experiment. A "new" person is one who reaches that
step for the FIRST time within the main period, not a first-time visitor of the site.

Two metrics, both a share of people:
    purchase_14d  made a closed-funnel purchase (all steps in one session) within 14 days of
                  first reaching the entry step, the first day included. Only days with the
                  full 14 days of follow-up count.
    next_step     passed from the entry step to the following one in at least one session.
                  Measured over the whole main period (67 days), not over a fixed window,
                  because the extracted tables hold no shorter window for it.
    next_step_per_session  a stand-in for `next_step` per season: the share of SESSIONS that
                pass the step. The extracted tables have no person counts per season. Its
                interval treats sessions as independent and is somewhat too narrow. Its
                sample sizes (`users_per_group`, `total_users`) are numbers of SESSIONS,
                without the design effect, and its weeks divide them by sessions per day.

Three scenarios, because the purchase rate changes a lot with the season:
    all       all of the main period
    holiday   26 November to 31 December
    january   January only
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from d_common import ADJACENT_PAIRS, MAIN_FIRST, MAIN_LAST, STEP_NAMES, per_person, select

from explab.stats.power import sample_size

RELATIVE_MDES = (0.05, 0.10)
FOLLOW_UP_DAYS = 14


@dataclass(frozen=True)
class Scenario:
    name: str
    first_date: str
    last_date: str


SCENARIOS = (
    Scenario("all", MAIN_FIRST, MAIN_LAST),
    Scenario("holiday", MAIN_FIRST, "20201231"),
    Scenario("january", "20210101", MAIN_LAST),
)


def scenario_days(daily: pd.DataFrame, scenario: Scenario, step: int) -> pd.DataFrame:
    part = daily[
        (daily["step_number"] == step)
        & (daily["session_date"] >= scenario.first_date)
        & (daily["session_date"] <= scenario.last_date)
    ]
    if part.empty:
        raise ValueError(f"daily_users has no day for step {step} in scenario {scenario.name}")
    return part


def baseline_row(metric: str, scenario: str, step: int, dates, days, successes, total) -> dict:
    result = per_person(successes, total)
    low, high = result.ci
    return {
        "metric": metric,
        "scenario": scenario,
        "entry_step": step,
        "step_name": STEP_NAMES[step],
        "first_date": dates[0],
        "last_date": dates[1],
        "days": days,
        "unit": "session" if metric == "next_step_per_session" else "person",
        "n": total,
        "n_success": successes,
        "rate": result.ratio,
        "ci_low": low,
        "ci_high": high,
        "variance_per_unit": result.standard_error**2 * total,
    }


def session_step_row(funnel: pd.DataFrame, scenario: Scenario, step: int, following: int) -> dict:
    part = funnel[
        (funnel["session_date"] >= scenario.first_date)
        & (funnel["session_date"] <= scenario.last_date)
    ]
    sessions = part.groupby("step_number")["sessions_closed"].sum()
    return baseline_row(
        "next_step_per_session",
        scenario.name,
        step,
        (scenario.first_date, scenario.last_date),
        part["session_date"].nunique(),
        int(sessions[following]),
        int(sessions[step]),
    )


def baseline_rows(daily: pd.DataFrame, table: pd.DataFrame, funnel: pd.DataFrame) -> list[dict]:
    rows = []
    for step, following in ADJACENT_PAIRS:
        for scenario in SCENARIOS:
            days = scenario_days(daily, scenario, step)
            complete = days[days["follow_up_complete"]]
            rows.append(
                baseline_row(
                    "purchase_14d",
                    scenario.name,
                    step,
                    (complete["session_date"].min(), complete["session_date"].max()),
                    len(complete),
                    int(complete["new_users_purchasing_14d"].sum()),
                    int(complete["new_users"].sum()),
                )
            )
        for scenario in SCENARIOS:
            rows.append(session_step_row(funnel, scenario, step, following))
        cell = select(table, period="main", step_from=step, step_to=following)
        rows.append(
            baseline_row(
                "next_step",
                "all",
                step,
                (MAIN_FIRST, MAIN_LAST),
                daily["session_date"].nunique(),
                int(cell.loc[cell["sessions_to"] > 0, "users"].sum()),
                int(cell["users"].sum()),
            )
        )
    return rows


def traffic_rows(daily: pd.DataFrame) -> list[dict]:
    rows = []
    for step, _ in ADJACENT_PAIRS:
        for scenario in SCENARIOS:
            days = scenario_days(daily, scenario, step)
            rows.append(
                {
                    "scenario": scenario.name,
                    "entry_step": step,
                    "step_name": STEP_NAMES[step],
                    "first_date": scenario.first_date,
                    "last_date": scenario.last_date,
                    "days": len(days),
                    "sessions": int(days["sessions"].sum()),
                    "new_users": int(days["new_users"].sum()),
                    "sessions_per_day": int(days["sessions"].sum()) / len(days),
                    "new_users_per_day": int(days["new_users"].sum()) / len(days),
                }
            )
    return rows


def size_rows(baselines: list[dict], traffic: list[dict], chosen_step: int) -> list[dict]:
    flow = {(r["scenario"], r["entry_step"]): r for r in traffic}
    rows = []
    for base in baselines:
        day = flow[(base["scenario"], base["entry_step"])]
        # A sample counted in sessions fills up with sessions, one counted in people with
        # people seen for the first time.
        units = day["sessions_per_day" if base["unit"] == "session" else "new_users_per_day"]
        follow_up = FOLLOW_UP_DAYS if base["metric"] == "purchase_14d" else 0
        for mde in RELATIVE_MDES:
            size = sample_size(baseline_rate=base["rate"], relative_mde=mde, users_per_day=units)
            rows.append(
                {
                    "metric": base["metric"],
                    "scenario": base["scenario"],
                    "entry_step": base["entry_step"],
                    "step_name": base["step_name"],
                    "chosen_step": base["entry_step"] == chosen_step,
                    "baseline_unit": base["unit"],
                    "baseline_rate": base["rate"],
                    "relative_mde": mde,
                    "absolute_mde": size.absolute_mde,
                    "alpha": size.alpha,
                    "power": size.power,
                    "users_per_group": size.control_users,
                    "total_users": size.total_users,
                    "new_users_per_day": day["new_users_per_day"],
                    # What `total_users` is divided by; sessions when the unit is a session.
                    "units_per_day": units,
                    "enrolment_weeks": size.duration_weeks,
                    "follow_up_days": follow_up,
                    "weeks_including_follow_up": size.duration_weeks + follow_up // 7,
                }
            )
    return rows


def run(
    daily: pd.DataFrame, table: pd.DataFrame, funnel: pd.DataFrame, chosen_step: int
) -> tuple[list[dict], list[dict], list[dict]]:
    """(baseline rows, traffic rows, sample size rows)."""
    baselines = baseline_rows(daily, table, funnel)
    traffic = traffic_rows(daily)
    return baselines, traffic, size_rows(baselines, traffic, chosen_step)
