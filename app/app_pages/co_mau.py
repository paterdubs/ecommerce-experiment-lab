"""Page 2: how many people, and how many weeks."""

from __future__ import annotations

import numpy as np
import streamlit as st
from ui.charts import mde_chart, show
from ui.compute import cached_design, mde_curve
from ui.data import DataUnavailable
from ui.format import decimals_apart, num, pct, short
from ui.funnel_data import (
    ADD_TO_CART,
    BASELINES,
    PURCHASE,
    PURCHASE_JANUARY,
    Baseline,
    baseline,
)
from ui.inputs import MAX_COUNT, Form, parse_count, parse_percent, warn_bad_choices
from ui.style import small_print

from explab.stats.power import SampleSize, sample_size

RELATIVE, POINTS = "tương đối", "điểm %"
MAX_PLANNED_LOOKS = 28
CURVE_POINTS = 40
MAX_WEEKS = 520  # ten years: beyond this a plan is not a plan
FOLLOW_UP_WEEKS = 2  # "bought within 14 days" is only known two weeks after the last person
# Assumed numbers; while they are all untouched the result is labelled as an example.
EXAMPLE = {"base": "2,236", "lift": "10", "split": "50", "daily": "10.000"}


def is_example() -> bool:
    typed = all(st.session_state.get(key, value) == value for key, value in EXAMPLE.items())
    return (
        typed
        and not st.session_state.get("p_peek")
        and (st.session_state.get("p_unit", RELATIVE) == RELATIVE)
    )


def carried_baseline() -> Baseline | None:
    """The funnel baseline named in the link, while the field still holds its value."""
    key = st.query_params.get("nguon")
    if key not in BASELINES:
        return None
    try:
        found = baseline(key)
    except (DataUnavailable, KeyError, IndexError, ValueError):
        return None
    return found if st.session_state.get("base") == found.base_text else None


def needs_follow_up(found: Baseline | None) -> bool:
    return found is not None and found.key in (PURCHASE, PURCHASE_JANUARY)


def say_where_from(found: Baseline) -> None:
    traffic = (
        f" và {found.daily_text} người mới mỗi ngày"
        if st.session_state.get("daily") == found.daily_text
        else ""
    )
    text = (
        f"Tỷ lệ nền {pct(found.rate)}{traffic} lấy từ phễu GA4 mẫu của Google: "
        f"{found.measure}, đo {found.period} (n = {num(found.people)} người). Đây không phải số "
        "của bạn; mức tăng và tỷ lệ chia vẫn là số giả định."
    )
    text += (
        f"\n\nCách tính số tuần ở đây: {found.unit_words} (mỗi người một lần), {found.season}, "
        "công thức ở mục “Xem cách tính”. "
    )
    if found.key == PURCHASE_JANUARY:
        text += "Tháng 1 là mùa thấp hơn, nên cần lâu hơn nền cả kỳ."
    else:
        text += "Nền cả kỳ cho thời gian thử ngắn hơn nền tháng 1."
    if found.key == ADD_TO_CART:
        text += (
            " Bản thiết kế thí nghiệm của dự án (`reports/experiment_design.md`) tính thận trọng "
            "hơn: theo phiên, nền tháng 1, có nhân hệ số thiết kế vì phiên của cùng một người "
            "giống nhau, nên cần nhiều tuần hơn số ở đây."
        )
    if needs_follow_up(found):
        text += (
            f" Phải theo dõi thêm {FOLLOW_UP_WEEKS} tuần sau khi nhận người cuối; các ô “số tuần” "
            "và hình bên dưới chỉ tính thời gian nhận người."
        )
    st.info(text, icon=":material/filter_alt:")


def not_feasible(plan: SampleSize) -> None:
    """Say what to change instead of printing an astronomical number."""
    too_many = plan.total_users > MAX_COUNT
    reason = "cần hơn 10 tỷ người" if too_many else "phải chạy hơn 10 năm"
    decimals = decimals_apart(100 * plan.baseline_rate, 100 * plan.treatment_rate)
    with st.container(border=True, key="verdict_unclear"):
        st.badge("KHÔNG KHẢ THI", icon=":material/block:", color="orange")
        st.header(f"Không khả thi: {reason}.", anchor=False)
        st.write(
            f"Mức tăng từ {num(100 * plan.baseline_rate, decimals)}% lên "
            f"{num(100 * plan.treatment_rate, decimals)}% quá nhỏ so với lượng người bạn có. "
            "Hãy thử: chấp nhận phát hiện mức tăng lớn hơn; chọn chỉ số có tỷ lệ cao hơn "
            "(ví dụ thêm vào giỏ thay vì mua); hoặc đưa thêm người vào mỗi ngày."
        )


st.title("Cần bao nhiêu người", anchor=False)
st.markdown(
    "Cho biết thí nghiệm cần bao nhiêu người và chạy bao lâu. Nhập kế hoạch của bạn ở phía dưới."
)
warn_bad_choices(
    {
        "p_unit": (RELATIVE, POINTS),
        "p_peek": ("true", "false", "True", "False"),
        "nguon": tuple(BASELINES),
    }
)
top = st.container()
form = Form()

st.subheader("Kế hoạch của bạn", anchor=False)
small_print("Các số đang điền sẵn là số giả định hoặc số mẫu, hãy thay bằng số của bạn.")
left, right = st.columns(2)
with left:
    base = form.field(
        "Tỷ lệ chuyển đổi hiện tại (%)",
        "base",
        "2,236",
        parse_percent,
        label="tỷ lệ chuyển đổi hiện tại",
        low=0.001,
        high=99.9,
    )
    lift = form.field(
        "Mức tăng nhỏ nhất muốn phát hiện (%)",
        "lift",
        "10",
        parse_percent,
        label="mức tăng muốn phát hiện",
        low=0.001,
        high=1000,
    )
    unit = st.radio(
        "Mức tăng đó tính theo",
        (RELATIVE, POINTS),
        key="p_unit",
        bind="query-params",
        horizontal=True,
        help="Tương đối: 10% nghĩa là từ 2,00% lên 2,20%. Điểm %: 0,2 nghĩa là từ 2,00% lên 2,20%.",
    )
with right:
    split = form.field(
        "Tỷ lệ người vào nhóm thử (%)",
        "split",
        "50",
        parse_percent,
        label="tỷ lệ chia cho nhóm thử",
        low=1,
        high=99,
    )
    daily = form.field(
        "Số người đủ điều kiện mỗi ngày",
        "daily",
        "10.000",
        parse_count,
        label="số người mỗi ngày",
        minimum=1,
    )
peek = st.checkbox(
    "Tôi sẽ xem kết quả giữa chừng và có thể dừng sớm", key="p_peek", bind="query-params"
)
looks = 1
if peek:
    looks = form.field(
        "Số lần sẽ xem, tính cả lần cuối",
        "p_looks",
        "5",
        parse_count,
        label="số lần sẽ xem",
        minimum=1,
    )
    if looks is not None and looks > MAX_PLANNED_LOOKS:
        message = f"Số lần sẽ xem tối đa là {MAX_PLANNED_LOOKS} ở trang này."
        form.errors.append(message)
        st.markdown(f":red[:material/error: {message}]")

if not form.errors:
    absolute = lift / 100 if unit == POINTS else base / 100 * lift / 100
    if base / 100 + absolute >= 1:
        form.errors.append("Tỷ lệ hiện tại cộng mức tăng phải nhỏ hơn 100%.")

with top:
    source = carried_baseline()
    if form.errors:
        st.error(
            "\n".join(f"- {e}" for e in form.errors),
            title="Chưa tính được",
            icon=":material/error:",
        )
    else:
        design = cached_design(looks) if looks > 1 else None
        inflation = 1.0 if design is None else max(design.inflation_factor, 1.0)
        plan = sample_size(
            baseline_rate=base / 100,
            absolute_mde=absolute,
            treatment_share=split / 100,
            users_per_day=daily,
            sequential_inflation=inflation,
        )
        weeks = plan.duration_weeks
        if plan.total_users > MAX_COUNT or weeks > MAX_WEEKS:
            not_feasible(plan)
        else:
            if plan.control_users == plan.treatment_users:
                groups = f"{num(plan.control_users)} mỗi nhóm"
            else:
                groups = (
                    f"{num(plan.control_users)} nhóm chứng và {num(plan.treatment_users)} nhóm thử"
                )
            rates = 100 * plan.baseline_rate, 100 * plan.treatment_rate
            decimals = decimals_apart(*rates)
            with st.container(border=True, key="verdict_plain"):
                if is_example():
                    st.badge("Ví dụ với số giả định", icon=":material/edit:", color="blue")
                after = f", cộng {FOLLOW_UP_WEEKS} tuần theo dõi" if needs_follow_up(source) else ""
                if source is not None:
                    after += f" ({source.unit_words}, {source.season})"
                st.header(
                    f"Cần {num(plan.total_users)} người, chạy {num(weeks)} tuần{after}.",
                    anchor=False,
                )
                st.write(
                    f"Tức là {groups}. Đủ để có 80% khả năng phát hiện mức tăng từ "
                    f"{num(rates[0], decimals)}% lên {num(rates[1], decimals)}% "
                    "nếu nó có thật (ngưỡng 5%, hai phía)."
                )
            if source is not None:
                say_where_from(source)
            if weeks > 52:
                st.warning(
                    "Lâu hơn một năm. Hãy chấp nhận mức tăng lớn hơn hoặc chọn chỉ số có tỷ lệ "
                    "cao hơn.",
                    icon=":material/warning:",
                )
            if design is not None:
                st.info(
                    f"Đây là cỡ mẫu **tối đa** cho {looks} lần xem cách đều, với biên "
                    f"O'Brien-Fleming: nhiều hơn {num(100 * (inflation - 1), 1)}% so với chỉ xem "
                    "một lần. Nếu bản mới có đúng mức tăng trên, trung bình bạn dừng ở khoảng "
                    f"{num(100 * design.under_alternative.expected_information, 0)}% "
                    "cỡ tối đa này.",
                    icon=":material/visibility:",
                )
            with st.container(horizontal=True):
                st.metric("Tổng số người", num(plan.total_users), border=True)
                st.metric("Số tuần (làm tròn lên)", num(weeks), border=True)
                st.metric("Số ngày", num(plan.duration_days), border=True)

            if unit == RELATIVE:
                suffix, target, column = "% tương đối", lift, 3
            else:
                suffix, target, column = " điểm %", lift, 2
            last = max(8, min(2 * weeks, weeks + 104))
            grid = np.unique(np.linspace(1, last, CURVE_POINTS).round().astype(int))
            chosen = tuple(sorted({int(w) for w in grid} | {weeks}))
            points = mde_curve(plan.baseline_rate, split / 100, daily, inflation, chosen)
            if points:
                reached = next((100 * p[column] for p in points if p[0] == weeks), None)
                title = f"Chạy {num(weeks)} tuần thì thấy được mức tăng từ "
                title += (
                    f"{short(round(reached, 2))}{suffix}" if reached else f"{short(target)}{suffix}"
                )
                st.subheader(f"{title} (n = {num(daily * 7 * weeks)} người)", anchor=False)
                show(
                    mde_chart(
                        [p[0] for p in points],
                        [100 * p[column] for p in points],
                        suffix,
                        target,
                        weeks,
                    ),
                    alt=f"Chạy càng lâu càng thấy được mức tăng nhỏ hơn; cần {num(weeks)} tuần "
                    f"cho mức {short(target)}{suffix}.",
                )
            with st.expander("Xem cách tính"):
                # Short lines, so the formula fits a phone screen.
                st.latex(r"n_C = \frac{(z_{1-\alpha/2}+z_{1-\beta})^2}{\delta^2}\,V")
                st.latex(r"V = p_c(1-p_c) + \frac{p_t(1-p_t)}{k}")
                st.latex(r"n_T = k\,n_C")
                small_print("n_C là số người nhóm chứng, n_T là số người nhóm thử.")
                st.markdown(
                    f"- $p_c$ = {num(rates[0], decimals)}%, "
                    f"$p_t$ = {num(rates[1], decimals)}%, "
                    f"$\\delta$ = {num(100 * plan.absolute_mde, decimals)} điểm %\n"
                    f"- $k$ = nhóm thử / nhóm chứng = {num(split / (100 - split), 3)}; "
                    "α = 0,05; power = 80%\n"
                    f"- Hệ số nới cỡ mẫu do xem nhiều lần: {num(inflation, 3)}\n"
                    f"- Số tuần = {num(plan.total_users)} người ÷ {num(daily)} người mỗi ngày ÷ 7, "
                    "làm tròn lên tuần tròn để mỗi thứ trong tuần được tính như nhau."
                )
                small_print(
                    "Giả định: chia ngẫu nhiên, mỗi người tính một lần, tỷ lệ nền không đổi "
                    "trong lúc chạy."
                )
                if points:
                    st.table(
                        {
                            "Số tuần": [num(p[0]) for p in points],
                            "Số người": [num(p[1]) for p in points],
                            f"Thấy được từ ({suffix.strip()})": [
                                num(100 * p[column], 3) for p in points
                            ],
                        },
                        hide_index=True,
                    )
