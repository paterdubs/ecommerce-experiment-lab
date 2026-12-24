"""Page 5: where the purchase funnel loses people, and the baseline to plan a test with."""

from __future__ import annotations

import streamlit as st
from ui.data import DataUnavailable
from ui.funnel_data import BASELINES, DEVICES
from ui.funnel_sections import (
    MODES,
    baseline_section,
    channels,
    chart_section,
    choose_group,
    conclusion,
    data_limits,
    group_list,
    how_it_was_computed,
)
from ui.inputs import warn_bad_choices

st.title("Phễu mua hàng", anchor=False)
st.markdown(
    "Cho biết người dùng rời đi ở bước nào, nên thử cải thiện bước nào và tỷ lệ nền của bước đó."
)
try:
    warn_bad_choices(
        {
            "theo": MODES,
            "tb": tuple(DEVICES),
            "kenh": channels(),
            "nen": tuple(choice[0] for choice in BASELINES.values()),
        }
    )
    top = st.container()
    group = choose_group()
    with top:
        conclusion(group)
    chart_section(group)
    if group is not None:
        group_list(group)
    baseline_section()
    how_it_was_computed()
    data_limits()
except (DataUnavailable, KeyError, IndexError, ValueError):
    st.error(
        "Các bảng phễu trong `data/published/` đang thiếu hoặc hỏng. Chạy `uv run explab export` "
        "để tạo lại. Các trang khác vẫn dùng được.",
        title="Chưa có dữ liệu phễu GA4",
        icon=":material/error:",
    )
