"""The validation table, one card per threshold, read from the published results."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.data import load, one
from ui.format import interval, num, pct
from ui.real_common import DIAGNOSIS

PASSED, FAILED = "đạt", "không đạt"
# Plain names for the failed cases; any other code falls back to its published description.
CASES = {
    "L-lib_small_n": "Mẫu quá nhỏ, đáng lẽ phải trả “không phân biệt được”",
    "L-own_label_sampled": "Dữ liệu lấy mẫu theo nhãn, do bộ sinh viết riêng tạo ra",
}


def graded(checks: pd.DataFrame) -> pd.DataFrame:
    """Checks that have a threshold; the rest are only recorded."""
    return checks[checks.verdict.isin([PASSED, FAILED])]


def _range(values: pd.Series, decimals: int = 2) -> str:
    numbers = values.astype(float)
    return f"từ {pct(numbers.min(), decimals)} đến {pct(numbers.max(), decimals)}"


def _bounds(threshold: str, decimals: int) -> str:
    low, high = (float(part) for part in threshold.split(".."))
    return f"{num(100 * low, decimals)} đến {pct(high, decimals)}"


def _card(title: str, rows: pd.DataFrame, measured: str, reason: str = "") -> None:
    failed = int((rows.verdict == FAILED).sum())
    with st.container(border=True, key=f"check_{rows.group.iloc[0]}"):
        if failed:
            st.badge("KHÔNG ĐẠT", icon=":material/cancel:", color="red")
        else:
            st.badge("ĐẠT", icon=":material/check_circle:", color="green")
        st.markdown(f"**{title}**  \n{measured}")
        if reason:
            st.markdown(reason)


def _library_cards(checks: pd.DataFrame) -> None:
    by_group = {name: rows for name, rows in graded(checks).groupby("group")}
    reference = by_group["reference"]
    worst = reference.value.astype(float).max()
    _card(
        "Khớp statsmodels/scipy, sai lệch tương đối dưới 1e-8",
        reference,
        f"Lớn nhất {worst:.1e}".replace(".", ",") + f", {num(len(reference))} phép so.",
    )
    coverage = by_group["coverage"]
    _card(
        f"Khoảng tin cậy 95% phủ {_bounds(coverage.threshold.iloc[0], 1)}",
        coverage,
        f"Đo được {_range(coverage.value)}; {num(len(coverage))} cấu hình, mỗi cấu hình "
        f"{num(coverage.runs.iloc[0])} lượt mô phỏng.",
    )
    alarms = by_group["type_one"]
    _card(
        f"Sai lầm loại I của biên tuần tự {_bounds(alarms.threshold.iloc[0], 2)}",
        alarms,
        f"Đo được {_range(alarms.value)}; {num(len(alarms))} lịch, mỗi lịch "
        f"{num(alarms.runs.iloc[0])} lượt.",
    )
    boundary = by_group["boundary"]
    published = boundary[boundary.code == "B-PUB"]
    _card(
        "Biên so với nguồn đã công bố (gói R ldbounds), lệch dưới 0,002",
        published,
        f"Lệch {float(published.value.iloc[0]):.1e}".replace(".", ",") + ".",
    )


def _diagnosis_card(checks: pd.DataFrame) -> None:
    rows = graded(checks)
    rows = rows[rows.group == "diagnosis"]
    failed = rows[rows.verdict == FAILED]
    values = rows.value.astype(float)
    lines = [
        f"- {CASES.get(r.code, r.description)}: chỉ đúng {pct(float(r.value))} "
        f"trong {num(r.runs)} lượt."
        for r in failed.itertuples()
    ]
    limits = load("a_limits")
    missed = one(limits, code="L-own_label_sampled-cons")
    lines.append(
        f"- Khi dữ liệu bị lấy mẫu theo nhãn, {num(float(missed['value']))}/{num(missed.runs)} "
        f"lượt vẫn trả “{DIAGNOSIS['consistent_with_random_assignment']}”. Câu trả lời đó chỉ có "
        "nghĩa là chưa thấy dấu hiệu lệch, không phải bằng chứng là không lệch."
    )
    _card(
        "Chẩn đoán λ đúng ít nhất 95% lượt trên dữ liệu biết trước đáp án",
        rows,
        f"**{num(len(failed))}/{num(len(rows))} trường hợp không đạt.** Tỷ lệ đúng từ "
        f"{pct(values.min())} đến {pct(values.max())}.",
        "\n".join(lines),
    )


def _segment_card(checks: pd.DataFrame) -> None:
    rows = graded(checks)
    rows = rows[rows.group == "segment"]
    segment = one(load("validation_segments"), segment="A")
    lambda_row = one(load("a_lambda"), segment="A")
    _card(
        "Đoạn dùng để nói nhân quả: SMD lớn nhất dưới 0,01 và khoảng của λ chứa 1, không chứa 0",
        rows,
        f"Đoạn A: SMD {num(segment.max_smd_library, 4)} (đạt); λ {num(segment.lambda_library, 3)}, "
        f"khoảng 95% {interval(lambda_row.ci95_low, lambda_row.ci95_high, 3)}, khoảng 99% "
        f"{interval(lambda_row.ci99_low, lambda_row.ci99_high, 3)}.",
        f"Lý do: khoảng của λ không chứa 1 ({num((rows.verdict == FAILED).sum())} dòng không đạt "
        "là hai mức tin cậy, mỗi mức hai cách ước lượng). Lệch sát mép, nhưng ngưỡng đặt trước "
        "và không nới. Hiệu quả đoạn A vẫn được báo, luôn kèm độ nhạy.",
    )


def _other_checks(checks: pd.DataFrame) -> None:
    rows = graded(checks)
    names = {
        "decision": "Luật kết luận",
        "session": "Chỉ số tỷ lệ theo phiên",
        "power": "Công suất",
        "peeking": "Nhìn nhiều lần",
        "boundary": "Biên tuần tự",
        "coverage": "Độ phủ",
        "type_one": "Sai lầm loại I",
        "reference": "Đối chiếu thư viện",
        "diagnosis": "Chẩn đoán λ",
        "segment": "Đoạn dữ liệu",
    }
    with st.expander("Mọi nhóm phép kiểm"):
        groups = [rows[rows.group == g] for g in dict.fromkeys(rows.group)]
        st.table(
            {
                "Nhóm": [names.get(g.group.iloc[0], g.group.iloc[0]) for g in groups],
                "Đạt": [num((g.verdict == PASSED).sum()) for g in groups],
                "Không đạt": [num((g.verdict == FAILED).sum()) for g in groups],
            },
            hide_index=True,
        )


def checks_section() -> None:
    checks = load("validation_checks")
    st.subheader("Kiểm chứng: ngưỡng đặt trước, số đo được", anchor=False)
    _segment_card(checks)
    _diagnosis_card(checks)
    _library_cards(checks)
    _other_checks(checks)
