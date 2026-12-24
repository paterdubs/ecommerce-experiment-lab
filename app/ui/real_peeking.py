"""Looking early, on real people: an A/A split of Criteo and the real time line of ASOS."""

from __future__ import annotations

import streamlit as st

from ui.charts import peeking_chart, show
from ui.data import load, one
from ui.format import num, pct
from ui.inputs import warn_bad_choices
from ui.real_charts import z_path
from ui.style import small_print

LOOKS_SHOWN = 14
RULES = {"every_look_1_96": "1,96 mỗi lần", "obrien_fleming": "Biên O'Brien-Fleming"}


def _criteo() -> None:
    rates = load("c_aa")
    fixed, safe = (
        [one(rates, looks=LOOKS_SHOWN, rule=rule, outcome=o) for o in ("visit", "conversion")]
        for rule in RULES
    )
    people = num(fixed[0].people)
    st.markdown("**1. Chia giả người dùng Criteo (A/A): hai nhóm chắc chắn giống nhau**")
    st.markdown(
        f"Xem {LOOKS_SHOWN} lần với ngưỡng 1,96, báo động giả {pct(fixed[0].false_alarm_rate)} "
        f"(vào trang) và {pct(fixed[1].false_alarm_rate)} (chuyển đổi). Với biên O'Brien-Fleming "
        f"còn {pct(safe[0].false_alarm_rate)} và {pct(safe[1].false_alarm_rate)}."
    )
    by_look = load("c_aa_by_look")
    by_look = by_look[(by_look.outcome == "visit") & (by_look.looks == LOOKS_SHOWN)]
    by_look = by_look.sort_values("look")
    series = [[float(v) for v in by_look[by_look.rule == r].false_alarm_rate_so_far] for r in RULES]
    st.markdown(
        f"**Lượt vào trang: nhìn càng nhiều, báo động giả càng dồn lên** "
        f"(n = {people} người, {num(fixed[0].runs)} lần chia)"
    )
    show(
        peeking_chart(*series),
        alt=f"Sau {LOOKS_SHOWN} lần xem: ngưỡng 1,96 báo động giả {pct(series[0][-1])}, biên "
        f"O'Brien-Fleming {pct(series[1][-1])}.",
    )
    small_print(
        "“Ngày” ở đây là giả: mỗi ngày chỉ là một phần người chọn ngẫu nhiên, vì dữ liệu Criteo "
        "không có cột thời gian."
    )
    _criteo_details(rates)


def _criteo_details(rates) -> None:
    design = one(load("c_design"), looks=LOOKS_SHOWN, rule="obrien_fleming")
    with st.expander("Xem cách tính và cái giá phải trả"):
        looks = sorted(rates.looks.unique())
        table = {"Số lần xem": [str(k) for k in looks]}
        for rule, title in RULES.items():
            table[f"{title} (vào trang / chuyển đổi)"] = [
                " / ".join(
                    pct(one(rates, looks=k, rule=rule, outcome=o).false_alarm_rate)
                    for o in ("visit", "conversion")
                )
                for k in looks
            ]
        st.table(table, hide_index=True)
        small_print(
            f"Muốn dùng biên O'Brien-Fleming phải chốt cỡ mẫu tối đa trước; với {LOOKS_SHOWN} lần "
            f"xem, cỡ tối đa lớn hơn {pct(design.inflation_factor - 1)} so với chỉ xem một lần. "
            "Số người được chia giả lại nhiều lần, không phải người mới mỗi lần."
        )


def _asos_pair() -> None:
    pairs = load("c_asos_pairs")
    lost = pairs[pairs.binary & pairs.naive_lost]
    choices = {f"{r.experiment_id}, biến thể {r.variant_id}": r for r in lost.itertuples()}
    warn_bad_choices({"cap": tuple(choices)})
    label = st.selectbox(
        f"Xem một trong {len(choices)} cặp từng có ý nghĩa rồi mất",
        list(choices),
        key="cap",
        bind="query-params",
    )
    pair = choices[label]
    path = load("c_asos_looks")
    path = path[
        (path.metric_id == pair.metric_id)
        & (path.experiment_id == pair.experiment_id)
        & (path.variant_id == pair.variant_id)
    ].sort_values("look")
    crossed = "có vượt" if pair.obf_ever else "không vượt"
    st.markdown(
        f"**Cặp {label}: từng vượt 1,96, đến cuối z = {num(pair.final_z, 2)}; {crossed} biên "
        f"O'Brien-Fleming** (n = {num(pair.final_people)} người, {num(len(path))} mốc)"
    )
    show(
        z_path(
            [float(v) for v in path.information_fraction],
            [float(v) for v in path.z],
            [float(v) for v in path.obf_bound],
        ),
        alt=f"Thống kê z của cặp {label} qua {len(path)} mốc, mốc cuối {num(pair.final_z, 2)}; "
        f"{crossed} biên O'Brien-Fleming.",
    )
    note = "Biên lúc đầu rất cao nên nằm ngoài khung hình."
    if not pair.new_data_lost:
        note += " Cặp này chỉ vượt ngưỡng ở một mốc mà số người không tăng."
    small_print(note)


def _asos() -> None:
    summary = one(load("c_asos_summary"), metric_id=1, subset="all")
    st.markdown("**2. Mốc thời gian thật của ASOS (nguồn khác, công ty khác, không phải Criteo)**")
    st.markdown(
        f"Trong {num(summary.comparisons)} cặp so sánh (một biến thể với nhóm chứng), "
        f"{num(summary.naive_ever)} cặp từng có ý nghĩa với 1,96, chỉ {num(summary.naive_final)} "
        f"cặp còn ý nghĩa ở mốc cuối: **{num(summary.naive_lost)} cặp từng có ý nghĩa rồi mất**. "
        "Không biết đáp án thật, nên không thể gọi đó là báo động giả."
    )
    st.markdown(
        f"Với biên O'Brien-Fleming, {num(summary.obf_ever)} cặp vượt biên. Đó không phải cùng tập "
        f"với {num(summary.naive_final)} cặp có ý nghĩa ở cuối: "
        f"{num(summary.obf_ever_but_final_not_1_96)} cặp vượt biên nhưng cuối không còn ý nghĩa, "
        f"{num(summary.final_1_96_but_obf_never)} cặp ngược lại."
    )
    _asos_pair()
    small_print(
        "Đây là dựng lại sau khi thí nghiệm đã xong: cỡ mẫu tối đa lấy bằng số người ở mốc cuối, "
        "điều lúc đang chạy không biết được."
    )


def peeking_section() -> None:
    st.subheader("Xem kết quả sớm, đo trên dữ liệu thật", anchor=False)
    _criteo()
    _asos()
