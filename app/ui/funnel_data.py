"""Rows picked from the published GA4 funnel tables. Selection only, no statistics."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ui.data import load, one
from ui.format import num

# The adjacent steps of the funnel, in order.
STEPS = (
    ("session_start", "view_item", "Vào trang → xem sản phẩm"),
    ("view_item", "add_to_cart", "Xem → thêm giỏ"),
    ("add_to_cart", "begin_checkout", "Thêm giỏ → thanh toán"),
    ("begin_checkout", "purchase", "Thanh toán → mua"),
)
STEP_LABELS = {(a, b): label for a, b, label in STEPS} | {
    ("session_start", "purchase"): "Vào trang → mua"
}
EVENT_NAMES = {
    "session_start": "Vào trang",
    "view_item": "Xem sản phẩm",
    "add_to_cart": "Thêm giỏ",
    "begin_checkout": "Bắt đầu thanh toán",
    "purchase": "Mua",
}
# The label a person picks (and the URL holds) -> the value in the tables.
DEVICES = {"Máy tính bàn": "desktop", "Điện thoại": "mobile", "Máy tính bảng": "tablet"}
UNKNOWN = "unknown"


@dataclass(frozen=True)
class Group:
    """One device or one channel; the published tables have no cross of the two."""

    dimension: str  # "device" or "channel"
    value: str

    @property
    def title(self) -> str:
        """Plain text: a long channel name in code font breaks a heading badly on a phone."""
        if self.dimension == "device":
            return next(label for label, value in DEVICES.items() if value == self.value)
        if self.value == UNKNOWN:
            return "Kênh không rõ (unknown)"
        return f"Kênh {self.value}"


@dataclass(frozen=True)
class Step:
    step_from: str
    step_to: str
    label: str
    rate: float
    low: float
    high: float
    people: int
    sessions_from: int
    lost: int
    eligible: bool
    chosen: bool
    reliable: bool


def main_period_rows(table: pd.DataFrame, **where) -> pd.DataFrame:
    for column, value in ({"period": "main"} | where).items():
        table = table[table[column] == value]
    return table


def steps(group: Group | None) -> list[Step]:
    """The four adjacent steps of the closed funnel, main period, everyone or one group.

    The step to test is the eligible one that loses the most sessions. For everyone the
    published table marks it; for a group the same published counts are compared.
    """
    dropoff = main_period_rows(load("d_dropoff"))
    if group is None:
        rates = main_period_rows(load("d_funnel_rates"), funnel="closed")
    else:
        rates = main_period_rows(
            load("d_segments"), funnel="closed", dimension=group.dimension, value=group.value
        )
    rows = []
    for step_from, step_to, label in STEPS:
        rate = one(rates, step_from_name=step_from, step_to_name=step_to)
        overall = one(dropoff, step_from_name=step_from, step_to_name=step_to)
        rows.append(
            Step(
                step_from=step_from,
                step_to=step_to,
                label=label,
                rate=float(rate.rate),
                low=float(rate.ci_low),
                high=float(rate.ci_high),
                people=int(rate.n_users),
                sessions_from=int(rate.sessions_from),
                lost=int(overall.sessions_lost if group is None else rate.sessions_lost),
                eligible=bool(overall.eligible),
                chosen=bool(overall.chosen),
                reliable=bool(rate.reliable),
            )
        )
    if group is None:
        return rows
    best = max((s for s in rows if s.eligible), key=lambda s: s.lost)
    return [Step(**(vars(s) | {"chosen": s is best})) for s in rows]


def date_text(yyyymmdd: str) -> str:
    return f"{yyyymmdd[6:8]}/{yyyymmdd[4:6]}/{yyyymmdd[:4]}"


def short_date(yyyymmdd: str) -> str:
    return f"{yyyymmdd[6:8]}/{yyyymmdd[4:6]}"


# --- the baseline that is carried to the sample size page ---------------------------------

ENTRY_STEP = "view_item"
ADD_TO_CART, PURCHASE, PURCHASE_JANUARY = "ga4-gio", "ga4-mua", "ga4-mua-t1"
# key in the URL of page 2 -> (choice on page 5, metric, scenario, what is measured)
BASELINES = {
    ADD_TO_CART: (
        "Thêm giỏ, cả kỳ",
        "next_step",
        "all",
        "người xem sản phẩm có thêm giỏ",
    ),
    PURCHASE: (
        "Mua trong 14 ngày, cả kỳ",
        "purchase_14d",
        "all",
        "người xem sản phẩm có mua trong 14 ngày",
    ),
    PURCHASE_JANUARY: (
        "Mua trong 14 ngày, tháng 1",
        "purchase_14d",
        "january",
        "người xem sản phẩm có mua trong 14 ngày",
    ),
}


@dataclass(frozen=True)
class Baseline:
    key: str
    measure: str
    metric: str
    rate: float
    low: float
    high: float
    people: int
    first_date: str
    last_date: str
    daily: float

    @property
    def period(self) -> str:
        return f"{date_text(self.first_date)}–{date_text(self.last_date)}"

    @property
    def short_period(self) -> str:
        return f"{short_date(self.first_date)}–{short_date(self.last_date)}"

    @property
    def season(self) -> str:
        """Which season the baseline comes from, in the words used next to any number of weeks."""
        return "nền tháng 1" if self.key == PURCHASE_JANUARY else "nền cả kỳ"

    @property
    def unit_words(self) -> str:
        """The metric and how it is counted, to go with the season."""
        name = "thêm giỏ" if self.metric == "next_step" else "mua trong 14 ngày"
        return f"{name}, tính theo người"

    @property
    def base_text(self) -> str:
        """As typed into the sample size page.

        Five decimals, so that page gives the same sample sizes as the published ones.
        """
        return num(100 * self.rate, 5)

    @property
    def daily_text(self) -> str:
        return num(self.daily)


def baseline(key: str) -> Baseline:
    _, metric, scenario, measure = BASELINES[key]
    where = {"metric": metric, "scenario": scenario, "step_name": ENTRY_STEP}
    row = one(load("d_baseline"), **where)
    traffic = one(load("d_traffic"), scenario=scenario, step_name=ENTRY_STEP)
    return Baseline(
        key=key,
        measure=measure,
        metric=metric,
        rate=float(row.rate),
        low=float(row.ci_low),
        high=float(row.ci_high),
        people=int(row.n),
        first_date=str(row.first_date),
        last_date=str(row.last_date),
        daily=float(traffic.new_users_per_day),
    )
