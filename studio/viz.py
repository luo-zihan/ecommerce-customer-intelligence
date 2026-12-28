"""Plotly helpers. Charts render with the plotly.js bundled in Streamlit (no CDN, no map tiles).

Hover text (WP09-UI-R01, IQA-UI-01 F01/F02):
- each point's tooltip shows the plotted measure's own CSV value via `fmt` (CSV precision kept:
  money already has 2 decimals, ratios 4, counts 0) and only that measure's own flags;
- plotted y/x stay the numeric CSV values (points unchanged).
"""
from __future__ import annotations

import plotly.graph_objects as go

from studio.olist_p0 import flags_text, fmt, num

HOVER = "%{customdata[0]}<br>%{customdata[1]}<extra></extra>"


def _custom(values, flags):
    return [[fmt(v), flags_text(f)] for v, f in zip(values, flags)]


def _layout(fig: go.Figure, title: str, y_title: str = "") -> go.Figure:
    fig.update_layout(title=title, yaxis_title=y_title, margin=dict(l=10, r=10, t=50, b=10),
                      height=380, hovermode="x unified", legend=dict(orientation="h"))
    return fig


def line(x, series: dict[str, tuple[list[str], list[str]]], title: str, y_title: str = "") -> go.Figure:
    """series: name -> (values, flags) of that measure only."""
    fig = go.Figure()
    for name, (values, flags) in series.items():
        fig.add_trace(go.Scatter(x=list(x), y=[num(v) for v in values], name=name,
                                 mode="lines+markers", connectgaps=False,
                                 customdata=_custom(values, flags),
                                 hovertemplate=f"{name}: " + HOVER))
    return _layout(fig, title, y_title)


def bar(x, values: list[str], flags: list[str], title: str, y_title: str = "",
        horizontal: bool = False) -> go.Figure:
    y = [num(v) for v in values]
    cd = _custom(values, flags)
    if horizontal:
        t = go.Bar(y=list(x), x=y, orientation="h", customdata=cd, hovertemplate="%{y}: " + HOVER)
    else:
        t = go.Bar(x=list(x), y=y, customdata=cd, hovertemplate="%{x}: " + HOVER)
    fig = _layout(go.Figure(t), title, y_title)
    fig.update_layout(hovermode="closest")
    if horizontal:
        fig.update_layout(height=max(380, 22 * len(y) + 80), yaxis=dict(autorange="reversed"))
    return fig
