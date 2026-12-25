"""Plotly figures sharing one look. Titles are page headings, so they wrap on phones."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from ui.format import num, short

INK = "#1C2430"
MUTED = "#4A5260"
GRID = "#E3DED1"
BLUE = "#0B6E99"
RUST = "#BC5215"
OTHER = "#8F897A"  # neutral: steps that are not the chosen one


def base_layout(figure: go.Figure, height: int) -> go.Figure:
    figure.update_layout(
        height=height,
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
        separators=",.",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": INK, "size": 13},
        showlegend=False,
        dragmode=False,
    )
    axis = {
        "gridcolor": GRID,
        "zeroline": False,
        "fixedrange": True,
        "automargin": True,
        "tickfont": {"color": INK},
        "title_font": {"color": INK, "weight": 600},
    }
    figure.update_xaxes(**axis)
    figure.update_yaxes(**axis)
    return figure


def show(figure: go.Figure, alt: str) -> None:
    st.plotly_chart(figure, alt=alt, config={"displayModeBar": False})


def interval_chart(
    difference: float, ci: tuple[float, float], mde: float | None, color: str
) -> go.Figure:
    """One difference and its interval against "no change" and the needed gain (points)."""
    estimate, low, high = 100 * difference, 100 * ci[0], 100 * ci[1]
    target = None if mde is None else 100 * mde
    marks = [low, high, 0.0] + ([] if target is None else [target])
    span = max(marks) - min(marks) or 1.0
    # "0" is written left of its line and the needed gain right of its own, so neither label is
    # ever crossed by the other line, however close they are. The range leaves room for both.
    start = min(min(marks) - 0.1 * span, -0.45 * span)
    end = max(max(marks) + 0.1 * span, 0.0 if target is None else target + 0.5 * span)

    figure = go.Figure(
        go.Scatter(
            x=[estimate],
            y=[0],
            mode="markers",
            marker={"size": 14, "color": color},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": [high - estimate],
                "arrayminus": [estimate - low],
                "color": color,
                "thickness": 4,
                "width": 10,
            },
            hovertemplate=(
                f"Chênh {num(estimate, 3, signed=True)} điểm %<br>"
                f"từ {num(low, 3, signed=True)} đến {num(high, 3, signed=True)}<extra></extra>"
            ),
        )
    )
    figure.add_vline(x=0, line={"color": INK, "width": 1.5})
    figure.add_annotation(
        x=0, y=0.85, text="0: không đổi", showarrow=False, xanchor="right", xshift=-4
    )
    if target is not None:
        figure.add_vline(x=target, line={"color": MUTED, "width": 1.5, "dash": "dash"})
        figure.add_annotation(
            x=target,
            y=-0.8,
            showarrow=False,
            xanchor="left",
            xshift=4,
            text=f"bạn cần {num(target, 2 if target >= 0.01 else 3, signed=True)}",
        )
    base_layout(figure, 190)
    figure.update_xaxes(
        range=[start, end],
        title_text="Nhóm thử trừ nhóm chứng (điểm %)",
    )
    figure.update_yaxes(visible=False, range=[-1.2, 1.2])
    return figure


def mde_chart(
    weeks: list[int], effects: list[float], suffix: str, target: float, needed_weeks: int
) -> go.Figure:
    """Smallest detectable increase against the length of the experiment."""
    figure = go.Figure(
        go.Scatter(
            x=weeks,
            y=effects,
            mode="lines+markers",
            line={"color": BLUE, "width": 2},
            marker={"size": [13 if w == needed_weeks else 4 for w in weeks], "color": BLUE},
            hovertemplate=f"%{{x}} tuần: thấy được từ %{{y:.3~f}}{suffix}<extra></extra>",
        )
    )
    figure.add_hline(y=target, line={"color": MUTED, "width": 1.5, "dash": "dash"})
    figure.add_annotation(
        xref="paper",
        x=1,
        y=target,
        yanchor="bottom",
        xanchor="right",
        showarrow=False,
        text=f"mức bạn muốn: {short(target)}{suffix}",
    )
    base_layout(figure, 320)
    figure.update_xaxes(title_text="Số tuần chạy")
    figure.update_yaxes(
        title_text=f"Mức tăng nhỏ nhất thấy được ({suffix.strip()})", rangemode="tozero"
    )
    return figure


def peeking_chart(fixed: list[float], sequential: list[float]) -> go.Figure:
    """Cumulative false alarm rate after each look, two stopping rules."""
    looks = list(range(1, len(fixed) + 1))
    # With a single look both rules give the same point, so it gets one label and the
    # name of the 5% line moves to the empty left side.
    single = len(looks) == 1
    series = (
        ("Ngưỡng 1,96 mỗi lần", fixed, RUST, "solid", "circle"),
        ("Biên O'Brien-Fleming", sequential, BLUE, "dot", "diamond"),
    )
    figure = go.Figure()
    for name, values, color, dash, symbol in series:
        percent = [100 * v for v in values]
        figure.add_scatter(
            x=looks,
            y=percent,
            name=name,
            mode="lines+markers",
            line={"color": color, "width": 2, "dash": dash},
            marker={"size": 8, "color": color, "symbol": symbol},
            hovertemplate=f"{name}<br>sau lần %{{x}}: %{{y:.1f}}%<extra></extra>",
        )
        if single and values is sequential:
            continue
        # Above the end point: both lines arrive from below, so a label underneath hides them.
        figure.add_annotation(
            x=looks[-1],
            y=percent[-1],
            text=f"{num(percent[-1], 1)}%",
            showarrow=False,
            yanchor="bottom",
            bgcolor="#FBFAF7",
            xanchor="right",
            yshift=6,
        )
    figure.add_hline(y=5, line={"color": MUTED, "width": 1.5, "dash": "dash"})
    figure.add_annotation(
        xref="paper",
        x=0 if single else 0.3,
        y=5,
        yanchor="top",
        xanchor="left",
        showarrow=False,
        text="mức đã định: 5%",
    )
    base_layout(figure, 340)
    figure.update_layout(
        showlegend=True,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )
    figure.update_xaxes(
        title_text="Lần nhìn",
        dtick=1 if len(looks) <= 10 else len(looks) // 7,
        range=[0.5, len(looks) + 0.5],
    )
    figure.update_yaxes(title_text="Đã báo động giả (%)", range=[0, max(100 * max(fixed) * 1.2, 9)])
    return figure


def drop_chart(
    labels: list[str],
    lost: list[int],
    rates: list[float],
    eligible: list[bool],
    chosen: list[bool],
) -> go.Figure:
    """Sessions lost at each funnel step, first step on top.

    The step's name and numbers sit above its bar, so nothing is cut off on a phone, and the
    words "được chọn" / "không xét" say what colour and hatching also show.
    """
    positions = list(range(len(labels)))
    colors = [BLUE if picked else OTHER for picked in chosen]
    figure = go.Figure(
        go.Bar(
            x=lost,
            y=positions,
            orientation="h",
            width=0.26,
            marker={
                "color": colors,
                "pattern": {"shape": ["" if ok else "/" for ok in eligible], "fgcolor": "#FBFAF7"},
            },
            customdata=[[label, 100 * rate] for label, rate in zip(labels, rates, strict=True)],
            hovertemplate=(
                "%{customdata[0]}<br>mất %{x:,.0f} phiên<br>"
                "%{customdata[1]:.1f}% đi tiếp<extra></extra>"
            ),
        )
    )
    for position, label, count, rate, ok, picked in zip(
        positions, labels, lost, rates, eligible, chosen, strict=True
    ):
        tag = " · được chọn" if picked else "" if ok else " · không xét"
        figure.add_annotation(
            x=0,
            y=position,
            yshift=14,  # the text stands on this line, clear of the bar below it
            yanchor="bottom",
            xanchor="left",
            align="left",
            showarrow=False,
            text=(f"<b>{label}</b>{tag}<br>mất {num(count)} phiên · {num(100 * rate, 1)}% đi tiếp"),
        )
    base_layout(figure, 90 + 78 * len(labels))
    figure.update_xaxes(
        title_text="Số phiên không đi tiếp",
        rangemode="tozero",
        tickformat=",d",
        nticks=5,
    )
    figure.update_yaxes(visible=False, range=[len(labels) - 0.7, -0.85])
    return figure
