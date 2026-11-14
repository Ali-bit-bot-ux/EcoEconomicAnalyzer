"""Shared presentation constants and tiny helpers for the dashboard."""

from config.settings import PSI_THRESHOLD_HIGH, PSI_THRESHOLD_LOW

TACTICAL_MAP_TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
TACTICAL_MAP_ATTR = "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ"

PLOTLY_THEME = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(10,15,29,0.25)",
    font=dict(color="#94A3B8", family="Inter, -apple-system, sans-serif", size=11),
    xaxis=dict(
        gridcolor="rgba(255,255,255,0.04)",
        zerolinecolor="rgba(255,255,255,0.08)",
        linecolor="rgba(255,255,255,0.08)",
        tickfont=dict(color="#64748B", size=10),
    ),
    yaxis=dict(
        gridcolor="rgba(255,255,255,0.04)",
        zerolinecolor="rgba(255,255,255,0.08)",
        linecolor="rgba(255,255,255,0.08)",
        tickfont=dict(color="#64748B", size=10),
    ),
    hoverlabel=dict(
        bgcolor="#0F172A",
        bordercolor="rgba(0,229,255,0.4)",
        font=dict(color="#F8FAFC", family="Inter, sans-serif"),
    ),
)


def psi_color(psi_val: float) -> str:
    if psi_val is None:
        return "#64748B"
    if psi_val < PSI_THRESHOLD_LOW:
        return "#FF3D71"
    if psi_val > PSI_THRESHOLD_HIGH:
        return "#FFB300"
    if psi_val < -1.0:
        return "#FF6B35"
    return "#00E676"
