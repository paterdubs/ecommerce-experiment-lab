"""Words shared by the sections about the real experiment."""

from __future__ import annotations

import streamlit as st

# Wording for the four diagnosis codes of the library.
DIAGNOSIS = {
    "anomalous": "bất thường",
    "control_missing_exposed": "nhóm chứng thiếu người sẽ thấy quảng cáo",
    "consistent_with_random_assignment": "phù hợp với phân nhóm ngẫu nhiên",
    "not_distinguishable": "không phân biệt được",
}
OUTCOMES = (("visit", "Vào trang (visit)"), ("conversion", "Mua hàng (chuyển đổi)"))
NOT_MET = "Đoạn A không đạt tiêu chí λ"
NOT_A_CI = "Độ nhạy (không phải khoảng tin cậy)"


def lambda_flag(sensitivity: str) -> None:
    """Must sit with every effect of segment A: the failed criterion and the sensitivity range."""
    st.markdown(
        f":orange-badge[:material/warning: {NOT_MET}] :small[:gray[{NOT_A_CI}: {sensitivity}]]"
    )
