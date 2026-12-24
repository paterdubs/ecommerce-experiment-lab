"""Why most segments cannot be used, and what pooling them would do."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.charts import show
from ui.data import load, one
from ui.format import interval, num, p_value, pct, points, span
from ui.real_charts import balance_dots, pooling_bars
from ui.real_common import DIAGNOSIS, OUTCOMES, lambda_flag
from ui.style import small_print

# The reading of a row, as the published tables spell it.
USABLE, UNCLEAR = "hiệu quả, không đạt tiêu chí λ", "không phân biệt được"


def _readings(effects: pd.DataFrame) -> dict[str, str]:
    rows = effects[effects.outcome == "visit"]
    return dict(zip(rows.segment, rows.reading, strict=True))


def _groups(readings: dict[str, str]) -> tuple[list[str], list[str]]:
    """(segments whose groups differ, segments too small to tell)."""
    others = {s: r for s, r in readings.items() if s not in ("A", "ALL")}
    unclear = [s for s, r in others.items() if r == UNCLEAR]
    return [s for s in others if s not in unclear], unclear


def _balance(balance: pd.DataFrame, differ: list[str]) -> None:
    fake = load("a_placebo")
    rows = balance[balance.segment != "ALL"]
    segments = list(rows.segment)
    people = num(rows.n_treatment.sum() + rows.n_control.sum())
    st.markdown(
        f"**Ở đoạn {', '.join(differ)}, hai nhóm khác nhau hơn hẳn mọi phép chia giả** "
        f"(n = {people} người)"
    )
    show(
        balance_dots(
            segments,
            [float(v) for v in rows.max_smd],
            [float(one(fake, segment=s).largest_max_smd) for s in segments],
        ),
        alt="SMD lớn nhất của mỗi đoạn so với phép chia giả: "
        + "; ".join(f"{r.segment} {num(r.max_smd, 4)}" for r in rows.itertuples()),
    )
    splits = num(one(fake, segment="A").splits)
    small_print(
        "SMD: chênh trung bình của một đặc trưng giữa hai nhóm, theo độ lệch chuẩn; hình lấy đặc "
        f"trưng lệch nhất trong 12. Chia giả: chia riêng nhóm thử thành hai phần, {splits} lần, "
        "để thấy ngẫu nhiên thật trông thế nào. Số người mỗi nhóm đúng tỷ lệ ở mọi đoạn, nhưng "
        "điều đó không đủ."
    )


def _lambda_table(readings: dict[str, str]) -> None:
    rows = load("a_lambda")
    rows = rows[rows.segment != "ALL"]
    st.markdown("**λ: nhóm chứng có đủ người “sẽ thấy quảng cáo” không?** (1 là đủ, 0 là thiếu)")
    st.table(
        {
            "Đoạn": list(rows.segment),
            "λ [khoảng 99%]": [
                f"{num(r['lambda'], 3)} {interval(r.ci99_low, r.ci99_high, 3)}"
                for _, r in rows.iterrows()
            ],
            "Chẩn đoán": [DIAGNOSIS.get(d, d) for d in rows.diagnosis],
        },
        hide_index=True,
    )
    small_print("“Bất thường”: khoảng của λ không chứa 0 lẫn 1.")
    labels = {
        reading: [s for s, found in readings.items() if found == reading and s != "ALL"]
        for reading in dict.fromkeys(readings.values())
    }
    st.markdown("\n".join(f"- Đoạn {', '.join(s)}: {r}." for r, s in labels.items() if s))


def _differences(effects: pd.DataFrame, segments: list[str]) -> None:
    st.markdown("**Chênh lệch giữa hai nhóm (điểm %, khoảng 95%)**")
    table = {"Đoạn": segments}
    for outcome, title in OUTCOMES:
        rows = [one(effects, segment=s, outcome=outcome) for s in segments]
        table[title] = [
            f"{points(r.diff_t_minus_c)} {interval(r.diff_ci95_low, r.diff_ci95_high, 3, 100)}"
            for r in rows
        ]
    st.table(table, hide_index=True)
    small_print(
        "Các số này không được đọc là do quảng cáo gây ra: hai nhóm khác nhau, hoặc quá ít người "
        "thấy quảng cáo để biết."
    )


def _label_sampling(differ: list[str]) -> None:
    rows = load("a_label_sampling")
    with st.expander("Giả thuyết khác đã thử: lấy mẫu theo lượt vào trang"):
        st.markdown(
            "Thử “trả lại” những người bị bớt bằng cách cho người không vào trang một trọng số. "
            "Nếu giả thuyết đúng, phải có trọng số làm đặc trưng f3 (lệch nhất) cân bằng."
        )
        picked = [one(rows, segment=s) for s in differ]
        st.table(
            {
                "Đoạn": differ,
                "SMD của f3 lúc đầu": [num(abs(r.f3_smd_unweighted), 3) for r in picked],
                "Nhỏ nhất đạt được": [num(r.f3_smd_smallest_abs, 3) for r in picked],
            },
            hide_index=True,
        )
        small_print(
            f"Đã thử {num(picked[0].weights_tried)} trọng số; không trọng số nào cân bằng được "
            "các đoạn này."
        )


def segments_section() -> None:
    effects, balance = load("b_effects"), load("a_balance")
    readings = _readings(effects)
    differ, unclear = _groups(readings)
    st.subheader(f"Vì sao không dùng đoạn {', '.join(differ)}", anchor=False)
    st.markdown(
        "Bộ dữ liệu gộp nhiều thí nghiệm; việc tách thành 8 đoạn A đến H là suy luận của dự án "
        f"này. Đoạn {', '.join(unclear)} quá ít người thấy quảng cáo, không phân biệt được theo "
        "hướng nào."
    )
    _balance(balance, differ)
    _lambda_table(readings)
    st.info(
        "Nguyên nhân là **giả thuyết**, chưa chứng minh: nhóm chứng trong dữ liệu công bố có thể "
        "thiếu những người sẽ thấy quảng cáo, do cách ghi nhận hoặc cách lấy mẫu khi công bố. Số "
        "đo mô tả bộ dữ liệu này, không nói gì về hệ thống quảng cáo của Criteo. Chúng tôi chưa "
        "tìm thấy tài liệu nào nhắc tới.",
        icon=":material/science:",
    )
    _differences(effects, differ + unclear)
    _label_sampling(differ)


def _lin_note(measured: pd.Series) -> None:
    rows = load("b_adjustment")
    rows = rows[rows.outcome == "visit"]
    before, after = (one(rows, segment="ALL", method=m).estimate for m in ("unadjusted", "lin"))
    a_before, a_after = (one(rows, segment="A", method=m).estimate for m in ("unadjusted", "lin"))
    st.markdown(
        "**Một dấu hiệu nữa:** hiệu chỉnh theo thông tin có từ trước (hồi quy Lin) kéo số gộp từ "
        f"{points(before)} xuống {points(after)} điểm %, còn ở đoạn A chỉ từ {points(a_before)} "
        f"xuống {points(a_after)}. Số nhảy mạnh khi hiệu chỉnh nghĩa là hai nhóm không cân bằng."
    )
    itt = span(measured.itt_sensitivity_low, measured.itt_sensitivity_high, 3, 100)
    lambda_flag(f"mức tăng ở đoạn A {itt} điểm %.")


def pooling_section() -> None:
    rows = load("b_pooling")
    rows = rows[rows.outcome == "visit"]
    single = rows[rows.segment.str.len() == 1]
    a, mixed = one(rows, segment="A"), one(rows, segment="B+C+D+H")
    sensitivity = (a.itt_sensitivity_low, a.itt_sensitivity_high)
    people = num(single.n.sum())
    st.subheader("Gộp 8 đoạn thì con số phình ra", anchor=False)
    with st.container(key="a_pool_chart"):
        st.markdown(
            f"**Gộp lại, chênh lệch vào trang là {points(a.pooled_diff)} điểm %, còn đoạn A chỉ "
            f"{points(a.diff_t_minus_c)}** (n = {people} người)"
        )
        names = [f"{s} (không đạt λ)" if s == "A" else s for s in single.segment] + ["Gộp"]
        values = [float(v) for v in single.diff_t_minus_c] + [float(a.pooled_diff)]
        show(
            pooling_bars(names, values, sensitivity),
            alt=f"Chênh lệch gộp {points(a.pooled_diff)} điểm %, đoạn A "
            f"{points(a.diff_t_minus_c)}, độ nhạy {span(*sensitivity, 3, 100)}.",
        )
        lambda_flag(
            f"đoạn A {span(*sensitivity, 3, 100)} điểm % (vạch màu cam). Cột gạch chéo và cột gộp "
            "là chênh lệch, không phải tác động của quảng cáo."
        )
    st.markdown(
        f"Đoạn B, C, D, H chiếm {pct(mixed.share_of_people, 0)} số người nhưng góp "
        f"{points(mixed.weighted_contribution)} trong {points(a.pooled_diff)} điểm %. Phần lớn số "
        "gộp đến từ những đoạn mà hai nhóm không giống nhau."
    )
    with st.container(key="a_pool_lin"):
        _lin_note(a)
    with st.expander("Xem cách tính"):
        with st.container(key="a_pool_table"):
            st.markdown("Số gộp là trung bình chênh lệch các đoạn, theo số người.")
            st.table(
                {
                    "Đoạn": list(single.segment),
                    "Số người": [pct(v) for v in single.share_of_people],
                    "Chênh (điểm %)": [points(v) for v in single.diff_t_minus_c],
                    "Góp vào số gộp": [points(v) for v in single.weighted_contribution],
                },
                hide_index=True,
            )
            lambda_flag(f"đoạn A {span(*sensitivity, 3, 100)} điểm %.")
        small_print(f"Nhãn của từng đoạn: {', '.join(dict.fromkeys(rows.reading))}.")
        small_print(f"p của phép so 12 đặc trưng trên dữ liệu gộp: {p_value(_pooled_balance_p())}.")


def _pooled_balance_p() -> float:
    return float(one(load("a_balance"), segment="ALL").balance_p)
