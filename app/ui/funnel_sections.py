"""The parts of the funnel page. Every number comes from a published table."""

from __future__ import annotations

import streamlit as st

from ui.charts import drop_chart, show
from ui.data import load, one
from ui.format import interval, num, pct, points
from ui.funnel_data import (
    ADD_TO_CART,
    BASELINES,
    DEVICES,
    EVENT_NAMES,
    PURCHASE_JANUARY,
    STEP_LABELS,
    UNKNOWN,
    Baseline,
    Group,
    Step,
    baseline,
    date_text,
    main_period_rows,
    steps,
)
from ui.style import small_print

SAMPLE_SIZE_PAGE = "app_pages/co_mau.py"
MODES = ("Tất cả", "Thiết bị", "Kênh")
NOT_CHOSEN_WHY = (
    "không chọn vì nhiều lượt ghé không có ý định mua (đó là giả định, dữ liệu không đo được "
    "ý định)"
)


def period() -> tuple[str, str]:
    row = main_period_rows(load("d_period_totals")).iloc[0]
    return date_text(row.first_date), date_text(row.last_date)


def channels() -> tuple[str, ...]:
    rows = main_period_rows(load("d_segments"), dimension="channel")
    return tuple(dict.fromkeys(rows.value))


def choose_group() -> Group | None:
    """The filter: everyone, one device, or one channel. Never both."""
    mode = st.segmented_control(
        "Xem theo", MODES, default=MODES[0], required=True, key="theo", bind="query-params"
    )
    if mode == MODES[1]:
        label = st.segmented_control(
            "Thiết bị",
            tuple(DEVICES),
            default="Điện thoại",
            required=True,
            key="tb",
            bind="query-params",
        )
        group = Group("device", DEVICES.get(label, DEVICES["Điện thoại"]))
    elif mode == MODES[2]:
        options = channels()
        value = st.selectbox(
            "Kênh ghi ở `traffic_source`", options, key="kenh", bind="query-params"
        )
        group = Group("channel", value if value in options else options[0])
    else:
        group = None
    small_print(
        "Chọn theo thiết bị hoặc theo kênh, không cùng lúc: ô ghép thiết bị × kênh có số phiên "
        "nhưng không có phân phối theo người, nên không tính được khoảng tin cậy."
    )
    return group


def _chosen(rows: list[Step]) -> Step:
    return next(step for step in rows if step.chosen)


def _step_words(step: Step) -> str:
    return STEP_LABELS[step.step_from, step.step_to].lower()


def _comparison(group: Group, step: Step) -> str:
    table = load("d_segment_compare")
    table = table[table.dimension == group.dimension]
    where = {"step_from_name": step.step_from, "step_to_name": step.step_to}
    reference = Group(group.dimension, table.reference.iloc[0])
    if group.value == reference.value:
        return f"{group.title} là nhóm mốc để so các nhóm khác."
    row = one(table, value=group.value, **where)
    base = reference.title[0].lower() + reference.title[1:]
    name = group.title[0].lower() + group.title[1:]
    bounds = f"khoảng 95% {interval(row.ci_low, row.ci_high, 1, 100)}"
    if not row.ci_excludes_zero:
        return (
            f"Chưa đủ bằng chứng là {name} khác {base} ở bước này (chênh "
            f"{points(row.difference, 1, signed=True)} điểm %, {bounds})."
        )
    direction = "cao hơn" if row.difference > 0 else "thấp hơn"
    return (
        f"Tỷ lệ đi tiếp của {name} {direction} {base} {points(abs(row.difference), 1)} điểm % "
        f"({bounds}). Chỉ là mô tả, không cho biết vì sao."
    )


def conclusion(group: Group | None) -> None:
    rows = steps(group)
    step, first = _chosen(rows), rows[0]
    start, end = period()
    with st.container(border=True, key="verdict_plain"):
        if group is None:
            st.header(
                f"Nên thử ở bước {_step_words(step)}: chỉ {pct(step.rate)} phiên đi tiếp, "
                f"mất {num(step.lost)} phiên.",
                anchor=False,
            )
        else:
            st.header(
                f"{group.title}: sau khi xem sản phẩm, mất nhiều phiên nhất ở bước "
                f"{_step_words(step)}, {pct(step.rate)} phiên đi tiếp.",
                anchor=False,
            )
            share = one(
                main_period_rows(load("d_segments"), dimension=group.dimension, value=group.value),
                step_from_name=step.step_from,
                step_to_name=step.step_to,
            )
            st.write(
                f"{_comparison(group, step)} Nhóm này chiếm "
                f"{pct(share.share_of_sessions_from)} số phiên tới bước xuất phát và "
                f"{pct(share.share_of_sessions_lost)} số phiên mất."
            )
        st.write(
            f"n = {num(step.people)} người, khoảng 95% của tỷ lệ "
            f"{interval(step.low, step.high, 1, 100)}%. Tính cả bước đầu thì "
            f"{_step_words(first)} mất nhiều hơn ({num(first.lost)} phiên), nhưng "
            f"{NOT_CHOSEN_WHY}."
        )
    totals = load("d_period_totals")
    early = one(totals, period="before_main", funnel="closed", step_name="add_to_cart")
    small_print(
        f"Phễu dùng kỳ {start}–{end}, vì từ {date_text(early.first_date)} đến "
        f"{date_text(early.last_date)} hành động thêm giỏ gần như không được ghi "
        f"({num(early.days_without_step)} trên {num(early.days)} ngày không có phiên nào; chưa rõ "
        "vì sao). Kỳ này có Black Friday và Giáng sinh nên không đại diện cho cả năm. Đây là số "
        "mô tả, không phải quan hệ nhân quả."
    )
    if group is not None and group.dimension == "channel":
        channel_caveat(group)


def channel_caveat(group: Group) -> None:
    quality = load("d_data_quality")
    unknown = one(quality, issue="sessions_with_unknown_channel", period="main")
    several = one(quality, issue="users_with_several_traffic_source_values", period="full")
    opening = (
        "`unknown` là phiên không biết kênh. "
        if group.value == UNKNOWN
        else "Đây không phải nguồn của riêng phiên đó. "
    )
    st.info(
        f"{opening}“Kênh ghi ở `traffic_source`” không cố định theo người "
        f"({pct(several.share)} số người có hơn một giá trị), và {pct(unknown.share)} số phiên "
        "không rõ kênh. So sánh giữa các kênh chỉ xấp xỉ và chỉ để mô tả.",
        icon=":material/info:",
    )


def chart_section(group: Group | None) -> None:
    rows = steps(group)
    step = _chosen(rows)
    visitors = rows[0].people
    title = f"Sau khi xem sản phẩm, {_step_words(step)} mất nhiều phiên nhất"
    if group is not None:
        title = f"{group.title}: {title[0].lower()}{title[1:]}"
    st.subheader(f"{title} (n = {num(visitors)} người vào trang)", anchor=False)
    show(
        drop_chart(
            [s.label for s in rows],
            [s.lost for s in rows],
            [s.rate for s in rows],
            [s.eligible for s in rows],
            [s.chosen for s in rows],
        ),
        alt="Số phiên mất ở từng bước: "
        + "; ".join(f"{s.label} {num(s.lost)}" for s in rows)
        + f". Bước được chọn: {step.label}.",
    )
    _rate_table(group, rows)


def _rate_table(group: Group | None, rows: list[Step]) -> None:
    st.markdown("**Tỷ lệ đi tiếp ở từng bước** (phiên; khoảng 95% tính theo người)")
    names = [s.label for s in rows]
    rates = [f"{pct(s.rate)} {interval(s.low, s.high, 1, 100)}" for s in rows]
    people = [num(s.people) for s in rows]
    if group is None:
        overall = one(
            main_period_rows(load("d_funnel_rates"), funnel="closed"),
            step_from_name="session_start",
            step_to_name="purchase",
        )
        names.append(STEP_LABELS["session_start", "purchase"])
        rates.append(f"{pct(overall.rate, 2)} {interval(overall.ci_low, overall.ci_high, 2, 100)}")
        people.append(num(overall.n_users))
    st.table(
        {"Bước": names, "Đi tiếp [95%]": rates, "n (người)": people},
        hide_index=True,
        alt="Tỷ lệ phiên đi tiếp ở từng bước, kèm khoảng tin cậy và số người",
    )
    if any(not s.reliable for s in rows):
        st.warning(
            "Một số bước có quá ít dữ liệu, khoảng tin cậy không đáng dùng.",
            icon=":material/warning:",
        )


def group_list(group: Group) -> None:
    """Every group of the same kind side by side: passes worse, or just bigger?

    A list, not a table: channel names are too long for four columns on a phone.
    """
    step = _chosen(steps(group))
    rows = main_period_rows(
        load("d_segments"),
        dimension=group.dimension,
        step_from_name=step.step_from,
        step_to_name=step.step_to,
    )
    kind = "thiết bị" if group.dimension == "device" else "kênh"
    st.markdown(f"**Các {kind} ở bước {_step_words(step)}**")
    lines = []
    for row in rows.itertuples():
        name = Group(group.dimension, row.value).title
        if row.value == group.value:
            name = f"**{name} (đang xem)**"
        lines.append(
            f"- {name}: {pct(row.rate)} đi tiếp; chiếm {pct(row.share_of_sessions_from)} phiên "
            f"tới bước và {pct(row.share_of_sessions_lost)} phiên mất"
        )
    st.markdown("\n".join(lines))
    small_print(
        "Tỷ lệ đi tiếp cho biết nhóm nào qua bước kém hơn; phần phiên mất còn phụ thuộc nhóm đó "
        "đông hay vắng. Một người có thể ở nhiều nhóm và đã làm nhiều phép so, nên vài khác biệt "
        "nhỏ có thể do ngẫu nhiên."
    )


def baseline_section() -> None:
    st.subheader("Tính cỡ mẫu với tỷ lệ nền này", anchor=False)
    labels = {choice[0]: key for key, choice in BASELINES.items()}
    label = st.segmented_control(
        "Chỉ số chính (tính theo người) và giai đoạn",
        tuple(labels),
        default=BASELINES[ADD_TO_CART][0],
        required=True,
        key="nen",
        bind="query-params",
    )
    picked = baseline(labels.get(label, ADD_TO_CART))
    st.markdown(
        f"**{pct(picked.rate)}** {picked.measure} (khoảng 95% "
        f"{interval(picked.low, picked.high, 1, 100)}%, n = {num(picked.people)} người, đo "
        f"{picked.period}). Khoảng {picked.daily_text} người mới xem sản phẩm mỗi ngày."
    )
    _season_warning(picked)
    if st.button(
        f"Mang {pct(picked.rate)} ({picked.measure}, {picked.short_period}) sang trang "
        "“Cần bao nhiêu người”",
        type="primary",
        icon=":material/arrow_forward:",
    ):
        st.switch_page(
            SAMPLE_SIZE_PAGE,
            query_params={
                "base": picked.base_text,
                "daily": picked.daily_text,
                "nguon": picked.key,
            },
        )
    small_print(
        "Nút này luôn lấy số của mọi người, không theo bộ lọc thiết bị hay kênh ở trên. "
        "Mức tăng muốn phát hiện và tỷ lệ chia nhóm ở trang kia vẫn là số giả định."
    )


def _season_warning(picked: Baseline) -> None:
    """Said before the button: which way the chosen season bends the length of a test."""
    if picked.key == PURCHASE_JANUARY:
        st.info(
            "Đây là nền tháng 1, mùa thấp hơn: thời gian thử sẽ dài hơn so với nền cả kỳ.",
            icon=":material/calendar_month:",
        )
        return
    rates = load("d_baseline")
    where = {"metric": "next_step_per_session", "step_name": "view_item"}
    whole = one(rates, scenario="all", **where).rate
    january = one(rates, scenario="january", **where).rate
    weekly = load("d_weekly")
    weekly = weekly[(weekly.step_from_name == "view_item") & (weekly.step_to_name == "add_to_cart")]
    st.warning(
        "Nền cả kỳ cho thời gian thử ngắn hơn nền tháng 1, nên đừng dùng nó để hẹn lịch cho mùa "
        f"thường. Tính theo phiên, xem → thêm giỏ là {pct(january)} trong tháng 1, so với "
        f"{pct(whole)} cả kỳ; theo tuần đi từ {pct(weekly.rate.iloc[0])} (tuần đầu) xuống thấp "
        f"nhất {pct(weekly.rate.min())}.",
        icon=":material/calendar_month:",
    )


# --- details -----------------------------------------------------------------------------

_ROBUSTNESS = {
    "days_where_chosen_step_loses_most_of_eligible": "Do vài ngày đột biến? Bước này mất nhiều "
    "nhất (trong ba bước được xét) ở {value} trên {other} ngày.",
    "sessions_lost_without_people_above_5_sessions": "Do một số ít người ghé rất nhiều? Bỏ người "
    "có hơn 5 phiên: còn mất {value} phiên, bước đứng nhì {other}.",
    "sessions_lost_bound_if_unrecorded_carts_added": "Do thêm giỏ bị ghi thiếu? Coi mọi phiên "
    "thanh toán hoặc mua nằm ngoài phễu đóng là thêm giỏ bị mất: còn ít nhất {value}, bước đứng "
    "nhì nhiều nhất {other}. Đây là cận: phiên có cả hai bị đếm hai lần.",
    "unrecorded_carts_needed_to_change_choice": "Cần {value} phiên thêm giỏ bị mất mới đổi lựa "
    "chọn, trong khi cả kỳ chính chỉ ghi {other} phiên thêm giỏ.",
    "device_and_channel_groups_with_the_same_choice": "Do một thiết bị hay kênh? {value} trên "
    "{other} nhóm chọn cùng bước.",
}


def _aa_sentence() -> str:
    table = load("d_aa")
    ranges = {}
    for method in ("delta_method", "sessions_as_independent"):
        rates = table[table.method == method].false_alarm_rate
        ranges[method] = f"{num(100 * rates.min(), 1)}–{num(100 * rates.max(), 1)}%"
    return (
        f"Đã kiểm trên người thật: chia giả {num(table.runs.iloc[0])} lần mỗi chỉ số, tính theo "
        f"người báo động giả {ranges['delta_method']} (mức mong muốn 5%), coi mỗi phiên như một "
        f"người độc lập thì {ranges['sessions_as_independent']}."
    )


def _funnel_table() -> None:
    totals = load("d_period_totals")
    columns = {
        "Kỳ chính, đóng": ("main", "closed"),
        "Kỳ chính, mở": ("main", "open"),
        "Cả kỳ, đóng": ("full", "closed"),
    }
    table = {"Bước (số phiên)": list(EVENT_NAMES.values())}
    for title, (when, kind) in columns.items():
        table[title] = [
            num(one(totals, period=when, funnel=kind, step_name=event).sessions)
            for event in EVENT_NAMES
        ]
    st.table(table, hide_index=True, alt="Số phiên tới từng bước, phễu đóng và mở, theo kỳ")
    full = one(totals, period="full", funnel="closed", step_name="session_start")
    small_print(
        f"Cả kỳ là {date_text(full.first_date)}–{date_text(full.last_date)}, chỉ để đối chiếu. "
        "Phễu đóng: phiên đi đủ các bước trước, đúng thứ tự thời gian. Phễu mở: phiên có hành "
        "động đó, không xét bước trước."
    )


def how_it_was_computed() -> None:
    with st.expander("Xem cách tính"):
        st.markdown(
            "- Một phiên là một cặp (mã trình duyệt, mã phiên). Phễu đóng tính trong một phiên.\n"
            "- Đi tiếp = số phiên tới bước sau ÷ số phiên tới bước trước.\n"
            "- Một người có nhiều phiên, nên khoảng 95% tính theo người (delta method)."
        )
        st.markdown(_aa_sentence())
        st.markdown(
            "**Tiêu chí chọn bước:** trong các bước mà người dùng đã xem sản phẩm, lấy bước mất "
            "nhiều phiên nhất ở kỳ chính theo phễu đóng. Tiêu chí được ghi sau khi đã thấy số "
            "tổng từng bước. Đếm số phiên mất vốn ưu tiên bước đứng trước."
        )
        st.markdown("**Lựa chọn có đổi theo cách giải thích khác không?**")
        st.markdown(
            "\n".join(
                "- "
                + _ROBUSTNESS[row.check].format(
                    value=num(row.chosen_step_value), other=num(row.compared_value)
                )
                for row in load("d_robustness").itertuples()
            )
        )
        small_print(
            "Phép kiểm ghi thiếu chỉ thấy được phiên còn dấu vết ở bước sau; phiên thêm giỏ bị "
            "mất mà không đi tiếp thì không đếm được."
        )
        _funnel_table()


def data_limits() -> None:
    quality = load("d_data_quality")

    def share(issue: str, when: str = "main") -> str:
        return pct(one(quality, issue=issue, period=when).share)

    with st.expander("Dữ liệu mờ và giới hạn"):
        st.markdown(
            f"- Kênh không rõ ở {share('sessions_with_unknown_channel')} số phiên kỳ chính; "
            f"thiết bị không rõ {share('sessions_with_unknown_device')}.\n"
            f"- {share('users_with_several_traffic_source_values', 'full')} số người có hơn một "
            "giá trị `traffic_source` (tính trên cả kỳ).\n"
            f"- Trong kỳ chính, {share('begin_checkout_sessions_outside_closed_funnel')} số phiên "
            f"bắt đầu thanh toán và {share('purchase_sessions_outside_closed_funnel')} số phiên "
            "mua nằm ngoài phễu đóng. Một phần do ghi thiếu, không phải tất cả.\n"
            f"- {share('sessions_without_session_start')} số phiên không có sự kiện vào trang nên "
            "không vào phễu đóng.\n"
            "- Một người dùng hai thiết bị được đếm là hai người. Thêm giỏ hôm nay, mua hôm sau "
            "thì không tính là đi đủ phễu.\n"
            "- Phễu cho biết người dùng dừng ở đâu, không cho biết vì sao, cũng không cho biết "
            "sửa bước đó có làm tăng doanh thu không."
        )
        small_print(
            "Nguồn: [bộ dữ liệu GA4 mẫu công khai của Google]"
            "(https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset), đã "
            "bị làm mờ. Giấy phép dữ liệu chưa xác minh; ở đây chỉ có số tổng hợp. Đừng coi đây "
            "là số thật của một cửa hàng."
        )
