"""Segment A: naive, CACE, ITT, and how they move under the two what-if scenarios."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.charts import show
from ui.data import load, one
from ui.format import interval, num, pct, points, span
from ui.inputs import warn_bad_choices
from ui.real_charts import naive_vs_cace, scenario_dots
from ui.real_common import NOT_A_CI, OUTCOMES, lambda_flag
from ui.style import small_print


def _people(row: pd.Series) -> str:
    return num(row.n_treatment + row.n_control)


def _cace_chart(row: pd.Series, outcome: str, title: str) -> None:
    low, high = row.cace_sensitivity_low, row.cace_sensitivity_high
    with st.container(key=f"a_chart_{outcome}"):
        st.markdown(
            f"**{title}: so ngây thơ ra gấp {num(row.naive_over_cace, 1)} lần CACE** "
            f"(đoạn A, n = {_people(row)} người)"
        )
        show(
            naive_vs_cace(row.naive, row.diff_over_exposed_share, low, high),
            alt=f"{title}: ngây thơ {points(row.naive, 2)} điểm %, CACE "
            f"{points(row.diff_over_exposed_share, 2)} điểm %. Đoạn A không đạt tiêu chí λ, độ "
            f"nhạy của CACE {span(low, high, 2, 100)}.",
        )
        lambda_flag(f"CACE {span(low, high, 2, 100)} điểm % (vạch đen trên hình).")


def _cells(row: pd.Series) -> list[str]:
    """One column of the table of numbers."""
    return [
        f"{points(row.diff_t_minus_c)} {interval(row.diff_ci95_low, row.diff_ci95_high, 3, 100)}",
        span(row.itt_sensitivity_low, row.itt_sensitivity_high, 3, 100),
        f"{points(row.diff_over_exposed_share, 2)} "
        + interval(
            row.diff_over_exposed_share_ci95_low, row.diff_over_exposed_share_ci95_high, 2, 100
        ),
        span(row.cace_sensitivity_low, row.cace_sensitivity_high, 2, 100),
        f"{points(row.naive, 2)} {interval(row.naive_ci95_low, row.naive_ci95_high, 2, 100)}",
        f"{num(row.naive_over_cace, 1)} lần",
        f"{span(row.naive_over_cace_sensitivity_low, row.naive_over_cace_sensitivity_high, 1)} lần",
    ]


def three_ways_section() -> None:
    effects = load("b_effects")
    rows = {outcome: one(effects, segment="A", outcome=outcome) for outcome, _ in OUTCOMES}
    visit = rows["visit"]
    st.subheader("Ba cách đo, ba câu hỏi khác nhau", anchor=False)
    st.markdown(
        "- **So sánh ngây thơ:** người đã thấy quảng cáo trừ mọi người chưa thấy.\n"
        "- **CACE:** tác động của quảng cáo lên chính những người thật sự thấy nó "
        f"(ở đây {pct(visit.exposed_share_of_treatment, 2)} nhóm thử).\n"
        "- **ITT:** nhóm được bốc thăm xem trừ nhóm chứng, tính trên mọi người, thấy hay không.\n\n"
        "Ngây thơ và CACE cùng nói về người đã thấy nên so được với nhau. ITT trả lời câu khác."
    )
    for outcome, title in OUTCOMES:
        _cace_chart(rows[outcome], outcome, title)
    with st.container(key="a_why"):
        low = visit.would_see_rate_without_ad_sensitivity_low
        high = visit.would_see_rate_without_ad_sensitivity_high
        st.markdown(
            "**Vì sao ngây thơ phóng đại:** người thấy quảng cáo vốn đã hay vào trang. Ước tính "
            f"nếu không có quảng cáo, họ vẫn vào trang ở mức {pct(visit.would_see_rate_without_ad)}"
            f", còn cả nhóm chứng chỉ {pct(visit.control_rate, 2)}."
        )
        lambda_flag(f"mức ước tính đó {span(low, high, 1, 100)}%.")
    with st.container(key="a_table"):
        st.markdown(f"**Đủ số của đoạn A (n = {_people(visit)} người), điểm %**")
        lambda_flag("hai dòng “độ nhạy” và dòng cuối của bảng.")
        st.table(
            {
                "Đại lượng [khoảng tin cậy 95%]": [
                    "ITT",
                    "ITT, độ nhạy",
                    "CACE",
                    "CACE, độ nhạy",
                    "Ngây thơ",
                    "Ngây thơ gấp CACE",
                    "Gấp, độ nhạy",
                ],
                "Vào trang": _cells(rows["visit"]),
                "Chuyển đổi": _cells(rows["conversion"]),
            },
            hide_index=True,
        )
        small_print(
            "Khoảng tin cậy nói về sai số do may rủi. Độ nhạy nói kết quả đổi đến đâu nếu chỗ "
            "lệch λ là thật; đó không phải khoảng tin cậy."
        )


def _scenarios() -> list[tuple[str, str, str, float]]:
    """(label, short label, table, key value) read from the two sensitivity tables."""
    control = load("b_sensitivity_control")
    control = control[control.outcome == "visit"].sort_values("lambda", ascending=False)
    found = []
    for row in control.to_dict("records"):
        value = row["lambda"]
        if value == 1:
            found.insert(0, ("Như đã đo (λ coi là 1)", "đã đo", "control", value))
        else:
            short = f"λ = {num(value, 3)}"
            found.append((f"Nhóm chứng thiếu người, {short}", short, "control", value))
    sampling = load("b_sensitivity_sampling")
    for weight in sampling[sampling.outcome == "visit"].weight_visit0:
        if weight != 1:
            short = f"w = {num(weight, 2)}"
            found.append((f"Lấy mẫu theo visit, {short}", short, "sampling", weight))
    return found


def _scenario_row(table: str, value: float, outcome: str) -> pd.Series:
    if table == "control":
        rows = load("b_sensitivity_control")
        return one(rows[rows["lambda"] == value], outcome=outcome)
    return one(load("b_sensitivity_sampling"), outcome=outcome, weight_visit0=value)


def _scenario_table(table: str, value: float, measured: pd.Series) -> None:
    chosen = {o: _scenario_row(table, value, o) for o, _ in OUTCOMES}
    cells = {
        o: [
            f"{points(r.itt)}",
            f"{points(r.cace, 2)}",
            f"{num(r.naive_over_cace, 1)} lần",
        ]
        for o, r in chosen.items()
    }
    st.table(
        {
            "Kịch bản đang chọn": ["ITT (điểm %)", "CACE (điểm %)", "Ngây thơ gấp CACE"],
            "Vào trang": cells["visit"],
            "Chuyển đổi": cells["conversion"],
        },
        hide_index=True,
    )
    itt = span(measured.itt_sensitivity_low, measured.itt_sensitivity_high, 3, 100)
    cace = span(measured.cace_sensitivity_low, measured.cace_sensitivity_high, 2, 100)
    lambda_flag(f"vào trang, ITT {itt}, CACE {cace}.")


def scenarios_section() -> None:
    scenarios = _scenarios()
    labels = [s[0] for s in scenarios]
    measured = one(load("b_effects"), segment="A", outcome="visit")
    st.subheader("Đổi giả thuyết, xem con số nào đứng vững", anchor=False)
    st.markdown(
        "λ đo xem nhóm chứng có đủ những người “sẽ thấy quảng cáo” như nhóm thử không (1 là đủ). "
        "Hai kịch bản dưới đây đều là **giả thuyết** về chỗ lệch: nhóm chứng thiếu một phần người "
        "đó (λ), hoặc khi công bố, người không vào trang bị bớt nhiều hơn nên ta tính mỗi người "
        "đó w lần."
    )
    warn_bad_choices({"kichban": tuple(labels)})
    label = st.radio("Chọn kịch bản", labels, key="kichban", bind="query-params")
    index = labels.index(label)
    with st.container(key="a_scenario"):
        _scenario_table(scenarios[index][2], scenarios[index][3], measured)
    values = [_scenario_row(t, v, "visit").cace for _, _, t, v in scenarios]
    with st.container(key="a_scenario_chart"):
        st.markdown(
            f"**Vào trang: CACE đổi từ {num(100 * min(values), 2)} đến {num(100 * max(values), 2)} "
            f"điểm % theo kịch bản, vẫn trên 0** (đoạn A, n = {_people(measured)} người)"
        )
        show(
            scenario_dots([s[1] for s in scenarios], values, index),
            alt=f"CACE của lượt vào trang ở {len(scenarios)} kịch bản, từ "
            f"{num(100 * min(values), 2)} đến {num(100 * max(values), 2)} điểm %.",
        )
        lambda_flag("mỗi chấm là một ước lượng điểm của một kịch bản.")
    zero = load("b_sensitivity_control")
    visit_zero, conversion_zero = (one(zero, outcome=o).lambda_at_zero_effect for o, _ in OUTCOMES)
    small_print(
        f"{NOT_A_CI}: chưa thử hai kịch bản cùng lúc. Theo kịch bản thiếu người, hiệu quả chỉ "
        f"mất khi λ xuống {num(visit_zero, 2)} (vào trang) hoặc {num(conversion_zero, 2)} "
        f"(chuyển đổi), thấp hơn nhiều so với λ đo được "
        f"{num(measured.segment_lambda, 3)}, khoảng 99% "
        f"{interval(measured.segment_lambda_ci99_low, measured.segment_lambda_ci99_high, 3)}."
    )
