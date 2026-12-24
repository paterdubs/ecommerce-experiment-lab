"""Page 4: what a real, published experiment dataset says, and what it cannot say."""

from __future__ import annotations

import streamlit as st
from ui.data import DataUnavailable, load, one, show_missing
from ui.format import num, span
from ui.inputs import warn_bad_choices
from ui.real_common import lambda_flag
from ui.real_effects import scenarios_section, three_ways_section
from ui.real_peeking import peeking_section
from ui.real_segments import pooling_section, segments_section

SECTIONS = {
    "Ba cách đo": three_ways_section,
    "Nếu lệch là thật": scenarios_section,
    "Đoạn không dùng được": segments_section,
    "Gộp 8 đoạn": pooling_section,
    "Nhìn trộm": peeking_section,
}


def answer() -> None:
    effects = load("b_effects")
    visit = one(effects, segment="A", outcome="visit")
    conversion = one(effects, segment="A", outcome="conversion")
    with st.container(border=True, key="verdict_unclear"):
        st.header(
            "So người “đã thấy” với “chưa thấy” quảng cáo phóng đại hiệu quả "
            f"{num(visit.naive_over_cace, 1)} lần (vào trang) và "
            f"{num(conversion.naive_over_cace, 1)} lần (chuyển đổi).",
            anchor=False,
        )
        st.write(
            "Trong đoạn A, quảng cáo làm tăng cả hai ở mọi kịch bản đã thử, nhưng con số tuyệt "
            "đối không chắc. Đây là dữ liệu Criteo đã được lấy mẫu lại khi công bố, không phải "
            "một chiến dịch thật."
        )
        lambda_flag(
            "mức phóng đại "
            + " và ".join(
                span(r.naive_over_cace_sensitivity_low, r.naive_over_cace_sensitivity_high, 1)
                for r in (visit, conversion)
            )
            + " lần; mức tăng lượt vào trang tính trên mọi người "
            + f"{span(visit.itt_sensitivity_low, visit.itt_sensitivity_high, 3, 100)} điểm %."
        )


st.title("Thí nghiệm thật", anchor=False)
st.markdown(
    "Một thí nghiệm quảng cáo đã công bố: đo cách nào thì đúng, và phần nào của dữ liệu không "
    "tin được."
)
warn_bad_choices({"phan": tuple(SECTIONS)})
try:
    answer()
    chosen = st.segmented_control(
        "Xem phần",
        tuple(SECTIONS),
        default=next(iter(SECTIONS)),
        required=True,
        key="phan",
        bind="query-params",
    )
    # A link with an unknown or empty value can leave the control with nothing selected.
    SECTIONS.get(chosen, three_ways_section)()
except (DataUnavailable, KeyError, IndexError) as error:
    show_missing(error)
