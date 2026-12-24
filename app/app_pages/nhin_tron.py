"""Page 3: what looking early does to the false alarm rate (simulation)."""

from __future__ import annotations

import math

import streamlit as st
from ui.charts import peeking_chart, show
from ui.compute import FIXED_THRESHOLD, N_PATHS, SEED, simulate_peeking
from ui.format import num
from ui.inputs import warn_bad_choices
from ui.style import small_print

LOOK_CHOICES = (1, 2, 3, 5, 7, 10, 14, 20, 28)

st.title("Nhìn trộm", anchor=False)
st.markdown("Cho biết xem kết quả giữa chừng làm bạn dễ tưởng nhầm có khác biệt đến mức nào.")
warn_bad_choices({"k": tuple(str(k) for k in LOOK_CHOICES)})
top = st.container()
looks = st.select_slider(
    "Bạn xem kết quả bao nhiêu lần?", LOOK_CHOICES, value=14, key="k", bind="query-params"
)

result = simulate_peeking(looks)
fixed, sequential = result["fixed"][-1], result["sequential"][-1]
# Largest standard error of the two simulated shares, in percentage points.
error = 100 * math.sqrt(fixed * (1 - fixed) / N_PATHS)

with top:
    with st.container(border=True, key="verdict_plain" if looks == 1 else "verdict_unclear"):
        if looks == 1:
            st.header(
                f"Xem đúng một lần ở cuối: báo động giả {num(100 * fixed, 1)}%, gần "
                "đúng mức 5% đã định.",
                anchor=False,
            )
        else:
            st.header(
                f"Xem {looks} lần với ngưỡng 1,96: báo động giả {num(100 * fixed, 1)}% thay vì 5%.",
                anchor=False,
            )
            st.write(
                f"Dùng biên O'Brien-Fleming thì còn {num(100 * sequential, 1)}%. Báo động giả "
                "nghĩa là thấy “có khác biệt” trong khi hai bản giống hệt nhau."
            )
    with st.container(horizontal=True):
        st.metric("Ngưỡng 1,96 mỗi lần", f"{num(100 * fixed, 1)}%", border=True)
        st.metric("Biên O'Brien-Fleming", f"{num(100 * sequential, 1)}%", border=True)

st.subheader(
    f"Càng xem nhiều với ngưỡng cố định càng dễ mừng hụt (mô phỏng n = {num(N_PATHS)} thí nghiệm)",
    anchor=False,
)
show(
    peeking_chart(result["fixed"], result["sequential"]),
    alt=f"Sau {looks} lần xem, ngưỡng 1,96 báo động giả {num(100 * fixed, 1)}%, biên "
    f"O'Brien-Fleming {num(100 * sequential, 1)}%.",
)
small_print(
    f"Mô phỏng, không phải số đo trên người dùng thật: {num(N_PATHS)} thí nghiệm không có khác "
    f"biệt, seed cố định {SEED}, sai số mô phỏng khoảng ±{num(2 * error, 2)} điểm % (95%)."
)
with st.expander("Xem cách tính"):
    st.markdown(
        "- Mỗi thí nghiệm là một dãy thống kê z ở các lần xem cách đều nhau, khi không có "
        "khác biệt thật (xấp xỉ chuẩn).\n"
        f"- Cách 1: dừng và báo “có khác biệt” ngay khi |z| ≥ {num(FIXED_THRESHOLD, 2)}.\n"
        "- Cách 2: dừng khi |z| vượt biên của lần đó. Biên O'Brien-Fleming (Lan-DeMets) rất "
        "cao lúc đầu rồi hạ dần về gần 2."
    )
    st.table(
        {
            "Lần xem": [str(i) for i in range(1, looks + 1)],
            "Biên |z|": [num(c, 3) for c in result["bounds"]],
            "1,96: đã báo động giả": [f"{num(100 * v, 1)}%" for v in result["fixed"]],
            "O'Brien-Fleming: đã báo động giả": [
                f"{num(100 * v, 1)}%" for v in result["sequential"]
            ],
        },
        hide_index=True,
    )
    small_print(
        "Biên tuần tự đòi bạn định trước cỡ mẫu tối đa. Trang “Cần bao nhiêu người” tính cỡ mẫu đó."
    )
