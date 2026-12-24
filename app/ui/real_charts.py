"""Figures about the real experiment, in the same look as `ui.charts`."""

from __future__ import annotations

import plotly.graph_objects as go

from ui.charts import BLUE, INK, MUTED, RUST, base_layout
from ui.format import num


def naive_vs_cace(naive: float, cace: float, low: float, high: float) -> go.Figure:
    """Two comparable effects on people who saw the ad (shares). The range is sensitivity."""
    names = [f"Ngây thơ: {num(100 * naive, 2)}", f"CACE: {num(100 * cace, 2)}"]
    figure = go.Figure(
        go.Bar(
            x=[100 * naive, 100 * cace],
            y=names,
            orientation="h",
            width=0.55,
            marker={"color": [RUST, BLUE], "cornerradius": 4},
            hovertemplate="%{y} điểm %<extra></extra>",
        )
    )
    figure.add_scatter(
        x=[100 * low, 100 * high],
        y=[names[1], names[1]],
        mode="lines+markers",
        line={"color": INK, "width": 2},
        marker={"symbol": "line-ns-open", "size": 16, "color": INK, "line": {"width": 2}},
        hovertemplate="Độ nhạy của CACE: %{x:.2f} điểm %<extra></extra>",
    )
    base_layout(figure, 150)
    figure.update_xaxes(title_text="Điểm %", rangemode="tozero")
    figure.update_yaxes(autorange="reversed", showgrid=False)
    return figure


def scenario_dots(labels: list[str], values: list[float], chosen: int) -> go.Figure:
    """CACE under each scenario; the chosen one is larger, a diamond and marked in its label."""
    names = [f"▶ {label}" if i == chosen else label for i, label in enumerate(labels)]
    picked = [i == chosen for i in range(len(labels))]
    figure = go.Figure(
        go.Scatter(
            x=[100 * v for v in values],
            y=names,
            mode="markers+text",
            text=[num(100 * v, 2) for v in values],
            textposition="middle left",
            marker={
                "size": [16 if p else 10 for p in picked],
                "symbol": ["diamond" if p else "circle" for p in picked],
                "color": [RUST if p else BLUE for p in picked],
                "opacity": 1,
            },
            hovertemplate="%{y}: %{x:.2f} điểm %<extra></extra>",
        )
    )
    figure.add_vline(x=0, line={"color": INK, "width": 1.5})
    base_layout(figure, 300)
    figure.update_xaxes(title_text="CACE (điểm %)", range=[0, 100 * max(values) * 1.12])
    figure.update_yaxes(autorange="reversed")
    return figure


def balance_dots(segments: list[str], real: list[float], fake: list[float]) -> go.Figure:
    """Largest standardised difference per segment, against the largest of the fake splits."""
    figure = go.Figure()
    for name, values, symbol, color in (
        ("Thử so với chứng", real, "circle", RUST),
        ("Chia giả, mức cao nhất", fake, "diamond-open", MUTED),
    ):
        figure.add_scatter(
            x=values,
            y=segments,
            name=name,
            mode="markers",
            marker={"size": 11, "symbol": symbol, "color": color, "line": {"width": 2}},
            hovertemplate=f"Đoạn %{{y}}, {name.lower()}: %{{x:.4f}}<extra></extra>",
        )
    base_layout(figure, 340)
    figure.update_layout(
        showlegend=True, legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0}
    )
    figure.update_xaxes(title_text="SMD lớn nhất", rangemode="tozero")
    figure.update_yaxes(autorange="reversed", title_text="Đoạn")
    return figure


def pooling_bars(
    names: list[str], values: list[float], sensitivity: tuple[float, float]
) -> go.Figure:
    """Difference between the groups per segment and pooled; the first bar is segment A."""
    others = len(names) - 2
    figure = go.Figure(
        go.Bar(
            x=[100 * v for v in values],
            y=names,
            orientation="h",
            marker={
                "color": [BLUE] + [MUTED] * others + [INK],
                "pattern": {"shape": [""] + ["/"] * others + [""]},
                "cornerradius": 4,
            },
            text=[num(100 * v, 3) for v in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x:.3f} điểm %<extra></extra>",
        )
    )
    low, high = (100 * bound for bound in sensitivity)
    figure.add_scatter(
        x=[low, high],
        y=[names[0], names[0]],
        mode="lines+markers",
        line={"color": RUST, "width": 2},
        marker={"symbol": "line-ns-open", "size": 14, "color": RUST, "line": {"width": 2}},
        hovertemplate="Độ nhạy của đoạn A: %{x:.3f} điểm %<extra></extra>",
    )
    base_layout(figure, 360)
    figure.update_xaxes(
        title_text="Nhóm thử trừ nhóm chứng, visit (điểm %)", range=[0, 100 * max(values) * 1.22]
    )
    figure.update_yaxes(autorange="reversed", showgrid=False)
    return figure


def z_path(share: list[float], z: list[float], bound: list[float]) -> go.Figure:
    """One real comparison over time: its z, the fixed 1.96 lines and the sequential bounds."""
    percent = [100 * v for v in share]
    limit = max(3.0, max(abs(v) for v in z)) * 1.25
    figure = go.Figure()
    figure.add_scatter(
        x=percent,
        y=z,
        name="z của cặp này",
        mode="lines+markers",
        line={"color": BLUE, "width": 2},
        marker={"size": 5},
        hovertemplate="%{x:.0f}% số người: z = %{y:.2f}<extra></extra>",
    )
    lines = (
        ("±1,96", [1.96] * len(z), RUST, "dash"),
        ("Biên O'Brien-Fleming", bound, INK, "dot"),
    )
    for name, values, color, dash in lines:
        for sign in (1, -1):
            figure.add_scatter(
                x=percent,
                y=[sign * v for v in values],
                name=name,
                legendgroup=name,
                showlegend=sign == 1,
                mode="lines",
                line={"color": color, "width": 2, "dash": dash},
                hoverinfo="skip",
            )
    base_layout(figure, 340)
    figure.update_layout(
        showlegend=True, legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0}
    )
    figure.update_xaxes(title_text="Phần số người cuối cùng đã có (%)", range=[0, 102])
    figure.update_yaxes(title_text="z", range=[-limit, limit])
    return figure
