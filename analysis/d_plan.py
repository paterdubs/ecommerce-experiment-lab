"""Numbers behind the experiment plan for view_item -> add_to_cart.

The plan itself, in words, is `reports/experiment_design.md`. It is a plan for a store that
is ASSUMED to have the traffic of the GA4 sample; nothing here has been run.

Primary metric: the share of product-view SESSIONS that go on to add to cart, people being
assigned 50/50. Unlike "share of people who ever added to cart", it does not depend on how
long the experiment lasts, and the extracted tables hold a baseline for it per season.
Sessions of one person are correlated, so the sample size of independent sessions is
multiplied by the design effect (delta-method variance over session-level variance)
measured in `d_funnel_rates.csv`. `sample_size` has one multiplier, so the design effect
and the cost of the interim looks are passed to it as their product.

Reads the `reports/results/d_*.csv` written by `d_funnel.py` and the committed funnel
table, writes `reports/results/d_plan*.csv`. No network. Run with

    uv run --no-sync python analysis/d_plan.py
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from d_common import MAIN_LAST, write_csv

from explab import config
from explab.ga4 import extract
from explab.stats.power import achieved_power, minimum_detectable_effect, sample_size
from explab.stats.sequential import SequentialDesign, sequential_design
from explab.stats.srm import srm_test

VIEW, CART, CHECKOUT = 2, 3, 4  # step numbers of the funnel
JANUARY_FIRST = "20210101"
# The scenario the plan is sized on, and the relative effect it is sized to detect.
PLANNING = "january"
PLANNED_MDE = 0.10
MDES = (0.05, 0.075, PLANNED_MDE)  # smaller effects show what the traffic cannot do
ENROLMENT_WEEKS = 4
# Effect looks at the end of these weeks; week 1 is only used to check the assignment.
LOOK_WEEKS = (2, 3, 4)
GUARDRAIL_DROPS = (0.05, 0.10, 0.20)


@dataclass(frozen=True)
class Scenario:
    name: str
    baseline_rate: float  # per product-view session
    baseline_sessions: int
    traffic_period: str
    sessions_per_day: float


@dataclass(frozen=True)
class Plan:
    design_effect: float
    looks: SequentialDesign
    max_sessions: int
    people: int  # expected to be assigned during enrolment

    @property
    def inflation(self) -> float:
        return self.design_effect * self.looks.inflation_factor


def results(name: str) -> pd.DataFrame:
    path = config.RESULTS_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing: run analysis/d_funnel.py first")
    return pd.read_csv(path)


def one(table: pd.DataFrame, **key) -> pd.Series:
    for column, value in key.items():
        table = table[table[column] == value]
    if len(table) != 1:
        raise ValueError(f"expected one row for {key}, found {len(table)}")
    return table.iloc[0]


def scenarios() -> list[Scenario]:
    """Three seasons of the main period, plus its worst week at January traffic."""
    baselines, traffic = results("d_baseline.csv"), results("d_traffic.csv")
    found = []
    for name in ("holiday", "all", PLANNING):
        base = one(baselines, metric="next_step_per_session", scenario=name, entry_step=VIEW)
        flow = one(traffic, scenario=name, entry_step=VIEW)
        found.append(
            Scenario(name, float(base.rate), int(base.n), name, float(flow.sessions_per_day))
        )
    weekly = results("d_weekly.csv")
    steps = weekly[(weekly["step_from_name"] == "view_item") & (weekly["days"] == 7)]
    worst = steps.loc[steps["rate"].idxmin()]
    found.append(
        Scenario(
            "lowest_week",
            float(worst.rate),
            int(worst.sessions_from),
            PLANNING,
            found[-1].sessions_per_day,
        )
    )
    return found


def make_plan(planning: Scenario) -> Plan:
    rates = results("d_funnel_rates.csv")
    cell = one(
        rates,
        period="main",
        funnel="closed",
        dimension="all",
        step_from=str(VIEW),
        step_to=CART,
    )
    flow = one(results("d_traffic.csv"), scenario=PLANNING, entry_step=VIEW)
    days = 7 * ENROLMENT_WEEKS
    return Plan(
        design_effect=float(cell.design_effect),
        looks=sequential_design([week / ENROLMENT_WEEKS for week in LOOK_WEEKS]),
        max_sessions=round(planning.sessions_per_day * days),
        people=round(float(flow.new_users_per_day) * days),
    )


def size_rows(found: list[Scenario], plan: Plan) -> list[dict]:
    rows = []
    for scenario in found:
        for mde in MDES:
            size = sample_size(
                baseline_rate=scenario.baseline_rate,
                relative_mde=mde,
                users_per_day=scenario.sessions_per_day,
                sequential_inflation=plan.inflation,
            )
            rows.append(
                {
                    "scenario": scenario.name,
                    "baseline_rate": scenario.baseline_rate,
                    "baseline_sessions": scenario.baseline_sessions,
                    "traffic_period": scenario.traffic_period,
                    "sessions_per_day": scenario.sessions_per_day,
                    "relative_mde": mde,
                    "absolute_mde": size.absolute_mde,
                    "design_effect": plan.design_effect,
                    "sequential_inflation": plan.looks.inflation_factor,
                    "total_sessions": size.total_users,
                    "weeks": size.duration_weeks,
                }
            )
    return rows


def power_rows(found: list[Scenario], plan: Plan) -> list[dict]:
    """What the planned maximum can detect if the baseline turns out to be another one."""
    per_group = plan.max_sessions // 2
    rows = []
    for scenario in found:
        groups = {
            "baseline_rate": scenario.baseline_rate,
            "control_users": per_group,
            "treatment_users": per_group,
            "sequential_inflation": plan.inflation,
        }
        reached = achieved_power(relative_mde=PLANNED_MDE, **groups)
        smallest = minimum_detectable_effect(**groups)
        rows.append(
            {
                "scenario": scenario.name,
                "baseline_rate": scenario.baseline_rate,
                "max_sessions": plan.max_sessions,
                "relative_mde": PLANNED_MDE,
                "power": reached.power,
                "relative_mde_at_80_power": smallest.relative_mde,
                "absolute_mde_at_80_power": smallest.absolute_mde,
            }
        )
    return rows


def look_rows(planning: Scenario, plan: Plan) -> list[dict]:
    bounds = plan.looks.boundaries
    return [
        {
            "look": number,
            "end_of_week": week,
            "information_fraction": bounds.information_fractions[number - 1],
            "expected_sessions": round(planning.sessions_per_day * 7 * week),
            "z_bound": bounds.z_bounds[number - 1],
            "alpha_spent": bounds.alpha_spent[number - 1],
        }
        for number, week in enumerate(LOOK_WEEKS, start=1)
    ]


def january_checkout() -> tuple[float, int]:
    """Product-view sessions that reach checkout (closed funnel), January."""
    funnel = extract.load("funnel")
    january = funnel[funnel["session_date"].between(JANUARY_FIRST, MAIN_LAST)]
    sessions = january.groupby("step_number")["sessions_closed"].sum()
    return float(sessions[CHECKOUT] / sessions[VIEW]), int(sessions[VIEW])


def guardrail_rows(plan: Plan) -> list[dict]:
    """The smallest fall each guardrail would see; both are read once, at the end."""
    purchase = one(
        results("d_baseline.csv"), metric="purchase_14d", scenario=PLANNING, entry_step=VIEW
    )
    checkout_rate, checkout_sessions = january_checkout()
    guardrails = (
        ("purchase_14d", "person", float(purchase.rate), int(purchase.n), plan.people, 1.0),
        (
            "checkout_per_view_session",
            "session",
            checkout_rate,
            checkout_sessions,
            plan.max_sessions,
            plan.design_effect,  # assumed equal to that of the primary metric
        ),
    )
    rows = []
    for metric, unit, rate, baseline_n, total, inflation in guardrails:
        groups = {
            "baseline_rate": rate,
            "control_users": total // 2,
            "treatment_users": total // 2,
            "sequential_inflation": inflation,
        }
        smallest = minimum_detectable_effect(direction="decrease", **groups)
        for drop in GUARDRAIL_DROPS:
            rows.append(
                {
                    "metric": metric,
                    "unit": unit,
                    "baseline_rate": rate,
                    "baseline_n": baseline_n,
                    "total_units": total,
                    "inflation": inflation,
                    "relative_drop": drop,
                    "power_to_detect": achieved_power(relative_mde=-drop, **groups).power,
                    "relative_drop_at_80_power": -smallest.relative_mde,
                }
            )
    return rows


def smallest_flagged_excess(people: int) -> int:
    """People above an even split at which the sample ratio check first fails."""
    half = people // 2
    for excess in range(people - half + 1):
        if srm_test([half + excess, people - half - excess], [0.5, 0.5]).mismatch:
            return excess
    raise ValueError(f"no split of {people} people can fail the check")


def srm_rows(plan: Plan) -> list[dict]:
    rows = []
    for week in (1, ENROLMENT_WEEKS):
        people = round(plan.people * week / ENROLMENT_WEEKS)
        excess = smallest_flagged_excess(people)
        larger = people // 2 + excess
        rows.append(
            {
                "end_of_week": week,
                "people": people,
                "larger_group_flagged_from": larger,
                "larger_group_share": larger / people,
            }
        )
    return rows


def summary_rows(planning: Scenario, plan: Plan, sizes: list[dict]) -> list[dict]:
    chosen = one(pd.DataFrame(sizes), scenario=PLANNING, relative_mde=PLANNED_MDE)
    absolute = float(chosen.absolute_mde)
    values = {
        "baseline_rate": planning.baseline_rate,
        "relative_mde": PLANNED_MDE,
        "absolute_mde": absolute,
        "design_effect": plan.design_effect,
        "sequential_inflation": plan.looks.inflation_factor,
        "required_sessions": int(chosen.total_sessions),
        "planned_max_sessions": plan.max_sessions,
        "enrolment_weeks": ENROLMENT_WEEKS,
        "people_expected": plan.people,
        "extra_cart_sessions_per_week_at_mde": planning.sessions_per_day * 7 * absolute,
    }
    return [{"item": item, "value": value} for item, value in values.items()]


def main() -> None:
    found = scenarios()
    (planning,) = [s for s in found if s.name == PLANNING]
    plan = make_plan(planning)
    sizes = size_rows(found, plan)
    write_csv("d_plan.csv", summary_rows(planning, plan, sizes))
    write_csv("d_plan_sizes.csv", sizes)
    write_csv("d_plan_power.csv", power_rows(found, plan))
    write_csv("d_plan_looks.csv", look_rows(planning, plan))
    write_csv("d_plan_guardrails.csv", guardrail_rows(plan))
    write_csv("d_plan_srm.csv", srm_rows(plan))
    print("Wrote reports/results/d_plan*.csv")


if __name__ == "__main__":
    main()
