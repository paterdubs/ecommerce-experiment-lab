"""Page 1: paste the counts of two groups, read the conclusion."""

from __future__ import annotations

import streamlit as st
from ui.charts import interval_chart, show
from ui.compute import cached_decide
from ui.format import num, p_value, short
from ui.inputs import Form, parse_count, parse_percent, warn_bad_choices
from ui.style import VERDICT_COLORS, small_print

from explab.decision import Decision, Verdict, equal_looks
from explab.stats.srm import SRM_THRESHOLD

RELATIVE, POINTS = "tương đối", "điểm %"
# A first computation must stay under 3 seconds. Its cost grows with the number of looks in the
# whole plan (made so far, continued to the maximum sample size); at 60 it stays under 2 s.
MAX_LOOKS_HERE = 60
MAX_PLANNED_LOOKS_HERE = 60
# Assumed numbers, shown so that a first visitor sees a result at once.
EXAMPLE = {
    "c_users": "80.000",
    "c_conv": "1.792",
    "t_users": "80.000",
    "t_conv": "2.096",
    "mde": "10",
    "share": "50",
}
# verdict -> (card kind, badge word, icon, badge color)
BADGES = {
    Verdict.SHIP: ("ship", "TUNG ĐƯỢC", "check_circle", "green"),
    Verdict.DO_NOT_SHIP_HARM: ("harm", "KHÔNG TUNG · gây hại", "cancel", "red"),
    Verdict.DO_NOT_SHIP_BELOW_MDE: ("below", "KHÔNG TUNG · lợi quá nhỏ", "block", "gray"),
    Verdict.INCONCLUSIVE: ("unclear", "CHƯA RÕ", "help", "orange"),
    Verdict.DO_NOT_USE: ("invalid", "KHÔNG DÙNG KẾT QUẢ", "report", "violet"),
}


def read_form() -> tuple[dict | None, list[str]]:
    """The inputs section. Returns arguments for `decide`, or the reasons it cannot run."""
    form = Form()
    st.subheader("Số liệu của bạn", anchor=False)
    small_print("Dán thẳng được: 80000, 80.000 hay 80 000 đều hiểu.")
    control, treatment = st.columns(2)
    with control:
        c_users = form.field(
            "Số người, nhóm chứng (bản cũ)",
            "c_users",
            EXAMPLE["c_users"],
            parse_count,
            label="số người nhóm chứng",
            minimum=1,
        )
        c_conv = form.field(
            "Số chuyển đổi, nhóm chứng",
            "c_conv",
            EXAMPLE["c_conv"],
            parse_count,
            label="số chuyển đổi nhóm chứng",
        )
    with treatment:
        t_users = form.field(
            "Số người, nhóm thử (bản mới)",
            "t_users",
            EXAMPLE["t_users"],
            parse_count,
            label="số người nhóm thử",
            minimum=1,
        )
        t_conv = form.field(
            "Số chuyển đổi, nhóm thử",
            "t_conv",
            EXAMPLE["t_conv"],
            parse_count,
            label="số chuyển đổi nhóm thử",
        )
    for name, conversions, users in (("chứng", c_conv, c_users), ("thử", t_conv, t_users)):
        if conversions is not None and users is not None and conversions > users:
            message = f"Số chuyển đổi nhóm {name} không được lớn hơn số người của nhóm đó."
            form.errors.append(message)
            st.markdown(f":red[:material/error: {message}]")

    left, right = st.columns(2)
    with left:
        mde = form.field(
            "Mức tăng nhỏ nhất đáng tung (%)",
            "mde",
            EXAMPLE["mde"],
            parse_percent,
            label="mức tăng đáng tung",
            low=0.001,
            high=1000,
        )
        share = form.field(
            "Tỷ lệ người dự định vào nhóm thử (%)",
            "share",
            EXAMPLE["share"],
            parse_percent,
            label="tỷ lệ chia cho nhóm thử",
            low=1,
            high=99,
        )
    with right:
        unit = st.radio(
            "Mức tăng đó tính theo",
            (RELATIVE, POINTS),
            key="unit",
            bind="query-params",
            horizontal=True,
            help="Tương đối: 10% nghĩa là từ 2,00% lên 2,20%. "
            "Điểm %: 0,2 nghĩa là từ 2,00% lên 2,20%.",
        )
    peeked = st.checkbox(
        "Tôi đã xem kết quả nhiều lần, không chỉ một lần ở cuối", key="peeked", bind="query-params"
    )
    looks = maximum = None
    if peeked:
        left, right = st.columns(2)
        with left:
            looks = form.field(
                "Số lần đã xem, tính cả lần này",
                "looks",
                "2",
                parse_count,
                label="số lần đã xem",
                minimum=1,
            )
        with right:
            maximum = form.field(
                "Cỡ mẫu tối đa đã định (cả hai nhóm)",
                "max_users",
                "320.000",
                parse_count,
                label="cỡ mẫu tối đa",
                minimum=1,
            )

    if form.errors:
        return None, form.errors
    arguments = {
        "control_conversions": c_conv,
        "control_users": c_users,
        "treatment_conversions": t_conv,
        "treatment_users": t_users,
        "treatment_share": share / 100,
        "relative_mde" if unit == RELATIVE else "absolute_mde": mde / 100,
    }
    if peeked:
        if looks > MAX_LOOKS_HERE:
            return None, [
                f"Số lần đã xem không được quá {MAX_LOOKS_HERE} ở trang này, để còn tính nhanh."
            ]
        try:
            arguments["information_fractions"] = equal_looks(
                looks, current_users=c_users + t_users, maximum_users=maximum
            )
        except ValueError as error:
            return None, [str(error)]
        if looks * maximum > MAX_PLANNED_LOOKS_HERE * (c_users + t_users):
            return None, [
                "Cỡ mẫu tối đa quá lớn so với số người hiện có: giữ nhịp xem này thì cả thí "
                f"nghiệm có hơn {MAX_PLANNED_LOOKS_HERE} lần xem, trang này không tính nhanh "
                "được. Hãy kiểm tra lại số lần đã xem và cỡ mẫu tối đa."
            ]
    return arguments, []


def is_example() -> bool:
    typed = all(st.session_state.get(key, value) == value for key, value in EXAMPLE.items())
    return (
        typed
        and not st.session_state.get("peeked")
        and (st.session_state.get("unit", RELATIVE) == RELATIVE)
    )


def verdict_card(decision: Decision) -> None:
    kind, word, icon, color = BADGES[decision.verdict]
    with st.container(border=True, key=f"verdict_{kind}"):
        with st.container(horizontal=True):
            st.badge(word, icon=f":material/{icon}:", color=color)
            if is_example():
                st.badge("Ví dụ với số giả định", icon=":material/edit:", color="blue")
        st.header(decision.headline, anchor=False)
        st.write(decision.reason)
    for note in decision.notes:
        if note.prominent:
            st.warning(note.text, icon=":material/warning:")


def key_numbers(decision: Decision) -> None:
    n = decision.numbers
    with st.container(horizontal=True):
        if decision.verdict is Verdict.DO_NOT_USE:
            total = n.control_users + n.treatment_users
            st.metric("Người nhóm chứng", num(n.control_users), border=True)
            st.metric("Người nhóm thử", num(n.treatment_users), border=True)
            st.metric(
                "Nhóm thử thực tế / dự định",
                f"{num(100 * n.treatment_users / total, 2)}% / {short(100 * n.treatment_share)}%",
                border=True,
            )
            return
        st.metric("Nhóm chứng", f"{num(100 * n.control_rate, 2)}%", border=True)
        st.metric("Nhóm thử", f"{num(100 * n.treatment_rate, 2)}%", border=True)
        st.metric("Chênh (điểm %)", num(100 * n.difference, 2, signed=True), border=True)
        if decision.additional_users:
            st.metric("Cần thêm (người)", num(decision.additional_users), border=True)
    if n.difference_ci is None:
        return
    low, high = n.difference_ci
    where = "nằm trên 0" if low > 0 else "nằm dưới 0" if high < 0 else "còn chứa 0"
    total = num(n.control_users + n.treatment_users)
    st.subheader(f"Khoảng tin cậy {where} (n = {total} người)", anchor=False)
    color = VERDICT_COLORS[BADGES[decision.verdict][0]][0]
    show(
        interval_chart(n.difference, n.difference_ci, n.absolute_mde, color),
        alt=f"Khoảng tin cậy của chênh lệch {where}: từ {num(100 * low, 3, signed=True)} đến "
        f"{num(100 * high, 3, signed=True)} điểm %.",
    )


def rule_steps(decision: Decision) -> None:
    n = decision.numbers
    rules = (
        f"Số người hai nhóm lệch tỷ lệ chia (p < {short(SRM_THRESHOLD)})? "
        "Nếu đúng: không dùng kết quả.",
        "Cả khoảng tin cậy dưới 0? Nếu đúng: không tung, đang gây hại.",
        "Cả khoảng tin cậy trên 0? Nếu đúng: tung được.",
        "Đầu trên của khoảng thấp hơn mức bạn cần? Nếu đúng: không tung, lợi quá nhỏ.",
        "Còn lại: chưa đủ bằng chứng.",
    )
    lines = []
    for number, text in enumerate(rules, start=1):
        if number < decision.rule:
            state = "**Không** →"
        elif number == decision.rule:
            state = "**Đúng, dừng ở đây** →"
        else:
            state = "Không cần xét:"
        lines.append(f"{number}. {state} {text}")
    st.markdown("\n".join(lines))
    if n.absolute_mde is None:
        small_print("Bước 4 được bỏ qua vì không đổi được mức tăng tương đối ra điểm %.")


def how_it_was_computed(decision: Decision) -> None:
    n = decision.numbers
    with st.expander("Xem cách tính"):
        rows = [("Kiểm tra chia nhóm (SRM), p", p_value(n.srm_p_value))]
        if n.difference_ci is not None and decision.verdict is not Verdict.DO_NOT_USE:
            low, high = (num(100 * bound, 3, signed=True) for bound in n.difference_ci)
            rows += [
                ("Khoảng tin cậy của chênh lệch (điểm %)", f"từ {low} đến {high}"),
                ("Hệ số nhân sai số chuẩn", num(n.critical_value, 3)),
            ]
            if n.relative_lift is not None:
                rows.append(
                    ("Mức tăng tương đối", f"{num(100 * n.relative_lift, 1, signed=True)}%")
                )
            if n.absolute_mde is not None:
                rows.append(("Mức tăng bạn cần (điểm %)", num(100 * n.absolute_mde, 3)))
            if n.p_value is not None:
                rows.append(("p của kiểm định chênh lệch", p_value(n.p_value)))
        if n.information_fractions is not None:
            rows.append(("Số lần xem", num(len(n.information_fractions))))
            rows.append(
                ("Phần cỡ mẫu tối đa đã có", f"{num(100 * n.information_fractions[-1], 1)}%")
            )
        st.table(
            {"Đại lượng": [r[0] for r in rows], "Giá trị": [r[1] for r in rows]},
            hide_index=True,
        )
        st.markdown("**Luật kết luận, xét lần lượt**")
        rule_steps(decision)
        for note in decision.notes:
            if not note.prominent:
                small_print(note.text)
        small_print(
            "Khoảng tin cậy = chênh lệch ± hệ số × sai số chuẩn (không gộp phương sai). "
            "Hệ số là 1,96 khi chỉ xem một lần; xem nhiều lần thì dùng biên O'Brien-Fleming, "
            "giả định các lần xem cách đều nhau."
        )


st.title("Kết luận thí nghiệm", anchor=False)
st.markdown(
    "Cho biết có nên tung bản mới không, từ số người và số chuyển đổi của hai nhóm. "
    "Nhập số của bạn ở mục “Số liệu của bạn” phía dưới."
)
warn_bad_choices({"unit": (RELATIVE, POINTS), "peeked": ("true", "false", "True", "False")})
top = st.container()
arguments, errors = read_form()
with top:
    decision = None
    if arguments is not None:
        try:
            decision = cached_decide(**arguments)
        except ValueError as error:
            errors = [str(error)]
    if decision is None:
        st.error(
            "\n".join(f"- {e}" for e in errors), title="Chưa kết luận được", icon=":material/error:"
        )
    else:
        verdict_card(decision)
        key_numbers(decision)
        how_it_was_computed(decision)
small_print("Địa chỉ trang giữ nguyên số bạn nhập, sao chép để gửi cho người khác.")
