"""
rebar_diagrams.py
Plotly-based rebar detail figures for retaining/flood wall reports.

Generates:
  - Stem wall cross-section with bar layout
  - Base slab cross-section with top/bottom steel
  - Wall elevation with bar cutoffs and splices
  - Bar bending detail drawings
  - Rebar schedule table data
"""

import math
import plotly.graph_objects as go

from design_checks import REBAR_DB

# ══════════════════════════════════════════════════════════════════════════════
# COLORS & STYLE
# ══════════════════════════════════════════════════════════════════════════════

CONCRETE_FILL = "#D9D9D9"
CONCRETE_LINE = "#808080"
REBAR_COLOR = "#1B5E20"        # dark green for bars
REBAR_FILL = "#4CAF50"         # lighter green fill
DIMENSION_COLOR = "#333333"
COVER_COLOR = "#FF9800"        # orange for cover lines
SOIL_HATCH = "#8B6914"
WATER_COLOR = "#2196F3"

LIGHT_THEME = dict(
    plot_bgcolor="#FAFAFA",
    paper_bgcolor="#FFFFFF",
    font=dict(family="Arial", size=11, color="#333333"),
)


def _bar_radius_scaled(bar_size: int, scale: float = 1.0) -> float:
    """Return a visually scaled bar radius for drawing."""
    db, _ = REBAR_DB.get(bar_size, (0.75, 0.44))
    return db / 2.0 * scale


# ══════════════════════════════════════════════════════════════════════════════
# STEM CROSS-SECTION
# ══════════════════════════════════════════════════════════════════════════════

def draw_stem_rebar_section(thickness_in: float, bar_size: int = 6,
                             spacing_in: float = 9.0, cover_in: float = 3.0,
                             horiz_bar_size: int = 4,
                             horiz_spacing_in: float = 12.0,
                             width_in: float = 24.0) -> go.Figure:
    """
    Cross-section of stem wall showing vertical and horizontal rebar.

    Parameters
    ----------
    thickness_in : Stem thickness (inches)
    bar_size : Vertical (primary flexural) bar size
    spacing_in : Vertical bar spacing (inches)
    cover_in : Clear cover (inches)
    horiz_bar_size : Horizontal (temp/shrinkage) bar size
    horiz_spacing_in : Horizontal bar spacing (inches)
    width_in : Section width to show (inches, typically 24" for 2-ft strip)
    """
    fig = go.Figure()
    t = thickness_in
    w = width_in
    db_vert = REBAR_DB[bar_size][0]
    db_horiz = REBAR_DB[horiz_bar_size][0]

    # Concrete outline
    fig.add_shape(type="rect", x0=0, y0=0, x1=t, y1=w,
                  fillcolor=CONCRETE_FILL, line=dict(color=CONCRETE_LINE, width=2))

    # Cover lines (dashed)
    for cx in [cover_in, t - cover_in]:
        fig.add_shape(type="line", x0=cx, y0=0, x1=cx, y1=w,
                      line=dict(color=COVER_COLOR, width=1, dash="dash"))

    # Vertical bars — water face (left, tension)
    x_water = cover_in + db_horiz + db_vert / 2.0
    n_vert = max(1, int(w / spacing_in))
    bar_scale = max(3.0, t / 10.0)  # visual scale

    for i in range(n_vert + 1):
        y = i * spacing_in
        if y > w:
            break
        fig.add_trace(go.Scatter(
            x=[x_water], y=[y], mode="markers",
            marker=dict(size=db_vert * bar_scale * 2, color=REBAR_FILL,
                        line=dict(width=1.5, color=REBAR_COLOR)),
            showlegend=False, hovertext=f"#{bar_size} vert @ {spacing_in}\" O.C.",
        ))

    # Vertical bars — earth face (right)
    x_earth = t - cover_in - db_horiz - db_vert / 2.0
    for i in range(n_vert + 1):
        y = i * spacing_in
        if y > w:
            break
        fig.add_trace(go.Scatter(
            x=[x_earth], y=[y], mode="markers",
            marker=dict(size=db_vert * bar_scale * 1.5, color=REBAR_FILL,
                        line=dict(width=1, color=REBAR_COLOR)),
            showlegend=False, hovertext=f"#{bar_size} vert (earth face)",
        ))

    # Horizontal bars (both faces)
    n_horiz = max(1, int(t / 6))  # show a few for illustration
    for face_x in [cover_in + db_horiz / 2.0, t - cover_in - db_horiz / 2.0]:
        for j in range(n_horiz):
            y_h = spacing_in / 2 + j * horiz_spacing_in
            if y_h > w:
                break
            fig.add_trace(go.Scatter(
                x=[face_x], y=[y_h], mode="markers",
                marker=dict(size=db_horiz * bar_scale * 1.5,
                            color="#81C784", symbol="x",
                            line=dict(width=1, color=REBAR_COLOR)),
                showlegend=False,
                hovertext=f"#{horiz_bar_size} horiz @ {horiz_spacing_in}\" O.C.",
            ))

    # Dimension annotations
    fig.add_annotation(x=t / 2, y=-2.5, text=f"{t}\"",
                       showarrow=False, font=dict(size=12, color=DIMENSION_COLOR))
    fig.add_annotation(x=-2.5, y=w / 2, text=f"{w}\"", textangle=-90,
                       showarrow=False, font=dict(size=12, color=DIMENSION_COLOR))
    # Cover dimension
    fig.add_annotation(x=cover_in / 2, y=w + 1.5, text=f"{cover_in}\" clr",
                       showarrow=False, font=dict(size=10, color=COVER_COLOR))

    # Labels
    fig.add_annotation(x=x_water, y=w + 3, text=f"#{bar_size} @ {spacing_in}\"",
                       showarrow=True, arrowhead=2, font=dict(size=10, color=REBAR_COLOR))
    fig.add_annotation(x=0, y=w / 2, text="WATER\nFACE", showarrow=False,
                       xshift=-18, font=dict(size=9, color=WATER_COLOR))
    fig.add_annotation(x=t, y=w / 2, text="EARTH\nFACE", showarrow=False,
                       xshift=18, font=dict(size=9, color=SOIL_HATCH))

    fig.update_layout(
        title="Stem Wall Cross-Section — Rebar Detail",
        xaxis=dict(title="Thickness (in)", scaleanchor="y", scaleratio=1,
                   range=[-5, t + 5]),
        yaxis=dict(title="Width (in)", range=[-5, w + 6]),
        height=500, width=600,
        **LIGHT_THEME,
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# BASE SLAB CROSS-SECTION
# ══════════════════════════════════════════════════════════════════════════════

def draw_base_rebar_section(base_width_ft: float, base_thick_in: float,
                             toe_length_ft: float, stem_thick_ft: float,
                             bot_bar_size: int = 6, bot_spacing_in: float = 9.0,
                             top_bar_size: int = 5, top_spacing_in: float = 12.0,
                             cover_in: float = 3.0) -> go.Figure:
    """
    Cross-section of base slab showing top and bottom reinforcement.
    Shows the full base width with toe, stem location, and heel zones.
    """
    fig = go.Figure()
    B = base_width_ft * 12.0  # convert to inches
    t = base_thick_in
    toe = toe_length_ft * 12.0
    stem_w = stem_thick_ft * 12.0

    # Concrete outline
    fig.add_shape(type="rect", x0=0, y0=0, x1=B, y1=t,
                  fillcolor=CONCRETE_FILL, line=dict(color=CONCRETE_LINE, width=2))

    # Stem outline (above base)
    fig.add_shape(type="rect", x0=toe, y0=t, x1=toe + stem_w, y1=t + stem_w * 2,
                  fillcolor="#BDBDBD", line=dict(color=CONCRETE_LINE, width=1.5, dash="dash"))

    # Cover lines
    for cy in [cover_in, t - cover_in]:
        fig.add_shape(type="line", x0=0, y0=cy, x1=B, y1=cy,
                      line=dict(color=COVER_COLOR, width=1, dash="dash"))

    bar_scale = max(3.0, B / 40.0)
    db_bot = REBAR_DB[bot_bar_size][0]
    db_top = REBAR_DB[top_bar_size][0]

    # Bottom bars (primary — heel region, full length)
    y_bot = cover_in + db_bot / 2.0
    n_bot = max(1, int(B / bot_spacing_in))
    for i in range(n_bot + 1):
        x = i * bot_spacing_in
        if x > B:
            break
        fig.add_trace(go.Scatter(
            x=[x], y=[y_bot], mode="markers",
            marker=dict(size=db_bot * bar_scale, color=REBAR_FILL,
                        line=dict(width=1.5, color=REBAR_COLOR)),
            showlegend=False, hovertext=f"#{bot_bar_size} bot @ {bot_spacing_in}\"",
        ))

    # Top bars (negative moment — toe region)
    y_top = t - cover_in - db_top / 2.0
    n_top = max(1, int(B / top_spacing_in))
    for i in range(n_top + 1):
        x = i * top_spacing_in
        if x > B:
            break
        fig.add_trace(go.Scatter(
            x=[x], y=[y_top], mode="markers",
            marker=dict(size=db_top * bar_scale * 0.9, color="#66BB6A",
                        line=dict(width=1, color=REBAR_COLOR)),
            showlegend=False, hovertext=f"#{top_bar_size} top @ {top_spacing_in}\"",
        ))

    # Zone labels
    fig.add_annotation(x=toe / 2, y=-4, text="TOE", showarrow=False,
                       font=dict(size=11, color=DIMENSION_COLOR, weight="bold"))
    fig.add_annotation(x=toe + stem_w / 2, y=t + stem_w * 2 + 3,
                       text="STEM", showarrow=False,
                       font=dict(size=10, color=CONCRETE_LINE))
    fig.add_annotation(x=toe + stem_w + (B - toe - stem_w) / 2, y=-4,
                       text="HEEL", showarrow=False,
                       font=dict(size=11, color=DIMENSION_COLOR, weight="bold"))

    # Dimensions
    fig.add_annotation(x=B / 2, y=-8, text=f"B = {base_width_ft:.1f} ft ({B:.0f}\")",
                       showarrow=False, font=dict(size=12, color=DIMENSION_COLOR))
    fig.add_annotation(x=B + 5, y=t / 2, text=f"{base_thick_in}\"",
                       showarrow=False, font=dict(size=11, color=DIMENSION_COLOR))

    # Rebar labels
    fig.add_annotation(x=B * 0.75, y=y_bot - 4,
                       text=f"#{bot_bar_size} @ {bot_spacing_in}\" O.C. (BOT)",
                       showarrow=False, font=dict(size=10, color=REBAR_COLOR))
    fig.add_annotation(x=B * 0.25, y=y_top + 4,
                       text=f"#{top_bar_size} @ {top_spacing_in}\" O.C. (TOP)",
                       showarrow=False, font=dict(size=10, color=REBAR_COLOR))

    fig.update_layout(
        title="Base Slab Cross-Section — Rebar Detail",
        xaxis=dict(title="Width (in)", scaleanchor="y", scaleratio=1,
                   range=[-10, B + 10]),
        yaxis=dict(title="Thickness (in)", range=[-12, t + stem_w * 2 + 8]),
        height=450, width=800,
        **LIGHT_THEME,
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# WALL ELEVATION — REBAR LAYOUT
# ══════════════════════════════════════════════════════════════════════════════

def draw_wall_rebar_elevation(wall_height_ft: float, base_width_ft: float,
                               base_thick_ft: float, stem_thick_ft: float,
                               toe_length_ft: float,
                               bar_size: int = 6, spacing_in: float = 9.0,
                               cover_in: float = 3.0,
                               fy_ksi: float = 60.0) -> go.Figure:
    """
    Elevation view of wall showing vertical bar cutoffs, splice locations,
    development lengths, and dowels.
    """
    fig = go.Figure()
    H = wall_height_ft
    B = base_width_ft
    t_base = base_thick_ft
    t_stem = stem_thick_ft
    toe = toe_length_ft
    db = REBAR_DB[bar_size][0]

    # Development length: ld = (fy * db) / (20 * sqrt(f'c)) simplified
    ld_ft = round(fy_ksi * 1000.0 * db / (20.0 * math.sqrt(4000.0)) / 12.0, 1)
    splice_ft = round(1.3 * ld_ft, 1)  # Class B splice

    # Wall outline
    # Base slab
    fig.add_shape(type="rect", x0=0, y0=-t_base, x1=B, y1=0,
                  fillcolor=CONCRETE_FILL, line=dict(color=CONCRETE_LINE, width=2))
    # Stem
    fig.add_shape(type="rect", x0=toe, y0=0, x1=toe + t_stem, y1=H,
                  fillcolor=CONCRETE_FILL, line=dict(color=CONCRETE_LINE, width=2))

    # Ground line
    fig.add_shape(type="line", x0=0, y0=0, x1=toe, y1=0,
                  line=dict(color=SOIL_HATCH, width=2))
    fig.add_shape(type="line", x0=toe + t_stem, y0=0, x1=B, y1=0,
                  line=dict(color=SOIL_HATCH, width=2))

    # Vertical bar — water face (full height)
    x_bar = toe + cover_in / 12.0
    fig.add_trace(go.Scatter(
        x=[x_bar, x_bar], y=[-t_base + cover_in / 12.0, H - cover_in / 12.0],
        mode="lines", line=dict(color=REBAR_COLOR, width=3),
        name=f"#{bar_size} vert (water face)", showlegend=True,
    ))

    # Vertical bar — earth face (may be shorter)
    cutoff_h = H * 0.6  # typical cutoff at 60% height
    x_bar_e = toe + t_stem - cover_in / 12.0
    fig.add_trace(go.Scatter(
        x=[x_bar_e, x_bar_e], y=[-t_base + cover_in / 12.0, cutoff_h],
        mode="lines", line=dict(color="#66BB6A", width=2.5),
        name=f"#{bar_size} vert (earth face, cutoff)", showlegend=True,
    ))

    # Cutoff marker
    fig.add_annotation(x=x_bar_e + 0.3, y=cutoff_h,
                       text=f"CUTOFF @ {cutoff_h:.1f} ft",
                       showarrow=True, arrowhead=2, ax=40, ay=-20,
                       font=dict(size=9, color="#E65100"))

    # Splice location (at base, lap splice)
    splice_y = 0.0
    fig.add_shape(type="rect",
                  x0=x_bar - 0.1, y0=splice_y,
                  x1=x_bar + 0.1, y1=splice_y + splice_ft,
                  fillcolor="rgba(255,152,0,0.3)",
                  line=dict(color=COVER_COLOR, width=1))
    fig.add_annotation(x=x_bar - 0.5, y=splice_ft / 2,
                       text=f"Splice\n{splice_ft:.1f} ft",
                       showarrow=False, font=dict(size=9, color=COVER_COLOR))

    # Dowel bars (stem to base)
    dowel_embed = ld_ft
    for dx_offset in [0.3, 0.5]:
        x_d = toe + dx_offset
        fig.add_trace(go.Scatter(
            x=[x_d, x_d], y=[-t_base + cover_in / 12.0, dowel_embed],
            mode="lines", line=dict(color="#F44336", width=2, dash="dash"),
            showlegend=False,
        ))
    fig.add_annotation(x=toe + 0.8, y=-t_base / 2,
                       text=f"Dowels #{bar_size}\nld = {ld_ft:.1f} ft",
                       showarrow=False, font=dict(size=9, color="#F44336"))

    # Base bottom bars
    y_base_bar = -t_base + cover_in / 12.0
    fig.add_trace(go.Scatter(
        x=[cover_in / 12.0, B - cover_in / 12.0], y=[y_base_bar, y_base_bar],
        mode="lines", line=dict(color=REBAR_COLOR, width=3),
        name="Base bottom bar", showlegend=True,
    ))

    # Dimension: development length
    fig.add_annotation(x=toe + t_stem + 0.5, y=ld_ft / 2,
                       text=f"ld = {ld_ft:.1f} ft",
                       showarrow=True, arrowhead=1, ax=30, ay=0,
                       font=dict(size=9, color=DIMENSION_COLOR))

    # Height dimension
    fig.add_annotation(x=-0.8, y=H / 2, text=f"H = {H:.0f} ft",
                       textangle=-90, showarrow=False,
                       font=dict(size=12, color=DIMENSION_COLOR))

    fig.update_layout(
        title="Wall Elevation — Rebar Layout",
        xaxis=dict(title="Width (ft)", scaleanchor="y", scaleratio=1,
                   range=[-2, B + 2]),
        yaxis=dict(title="Height (ft)", range=[-t_base - 1, H + 1]),
        height=600, width=700,
        legend=dict(x=0.65, y=0.95, bgcolor="rgba(255,255,255,0.8)"),
        **LIGHT_THEME,
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# BAR BENDING DETAILS
# ══════════════════════════════════════════════════════════════════════════════

def draw_bar_bending_details(bar_size: int = 6) -> go.Figure:
    """
    Standard bar bending detail drawings per ACI 318 Table 25.3.1.
    Shows straight bar, 90-deg hook, 180-deg hook with dimensions.
    """
    fig = go.Figure()
    db = REBAR_DB[bar_size][0]

    # ACI 318 Table 25.3.1 — hook dimensions
    # 90-deg hook: extension = 12*db
    # 180-deg hook: extension = 4*db (min) or 2.5"
    ext_90 = max(12.0 * db, 6.0)  # inches
    ext_180 = max(4.0 * db, 2.5)
    bend_radius = max(3.0 * db, 1.5)  # min bend radius

    y_offset = 0
    bar_len = 24.0  # display length

    # 1. Straight bar
    fig.add_trace(go.Scatter(
        x=[0, bar_len], y=[y_offset, y_offset],
        mode="lines", line=dict(color=REBAR_COLOR, width=4),
        name="Straight", showlegend=True,
    ))
    fig.add_annotation(x=bar_len / 2, y=y_offset + 1.5,
                       text=f"STRAIGHT — #{bar_size} (db = {db}\")",
                       showarrow=False, font=dict(size=11))

    # 2. 90-degree hook
    y_offset = -8
    fig.add_trace(go.Scatter(
        x=[0, bar_len - ext_90, bar_len - ext_90],
        y=[y_offset, y_offset, y_offset - ext_90],
        mode="lines", line=dict(color=REBAR_COLOR, width=4),
        name="90\u00b0 Hook", showlegend=True,
    ))
    fig.add_annotation(x=bar_len - ext_90 + 2, y=y_offset - ext_90 / 2,
                       text=f"12db = {ext_90:.1f}\"",
                       showarrow=False, font=dict(size=10, color=COVER_COLOR))
    fig.add_annotation(x=bar_len / 2 - 4, y=y_offset + 1.5,
                       text=f"90\u00b0 STANDARD HOOK — #{bar_size}",
                       showarrow=False, font=dict(size=11))

    # 3. 180-degree hook
    y_offset = -20
    # Main bar + U-turn
    fig.add_trace(go.Scatter(
        x=[0, bar_len - 6, bar_len - 6 + bend_radius,
           bar_len - 6 + bend_radius, bar_len - 6],
        y=[y_offset, y_offset, y_offset - bend_radius,
           y_offset - 2 * bend_radius, y_offset - 2 * bend_radius],
        mode="lines", line=dict(color=REBAR_COLOR, width=4),
        name="180\u00b0 Hook", showlegend=True,
    ))
    # Extension
    ext_x = bar_len - 6 - ext_180
    fig.add_trace(go.Scatter(
        x=[bar_len - 6, ext_x],
        y=[y_offset - 2 * bend_radius, y_offset - 2 * bend_radius],
        mode="lines", line=dict(color=REBAR_COLOR, width=4),
        showlegend=False,
    ))
    fig.add_annotation(x=ext_x - 1, y=y_offset - 2 * bend_radius - 1.5,
                       text=f"4db = {ext_180:.1f}\"",
                       showarrow=False, font=dict(size=10, color=COVER_COLOR))
    fig.add_annotation(x=bar_len / 2 - 4, y=y_offset + 1.5,
                       text=f"180\u00b0 STANDARD HOOK — #{bar_size}",
                       showarrow=False, font=dict(size=11))

    fig.update_layout(
        title=f"Bar Bending Details — #{bar_size} (ACI 318 Table 25.3.1)",
        xaxis=dict(title="inches", range=[-3, bar_len + 3],
                   showgrid=False),
        yaxis=dict(scaleanchor="x", scaleratio=1,
                   range=[-28, 5], showgrid=False),
        height=500, width=700,
        **LIGHT_THEME,
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# REBAR SCHEDULE TABLE
# ══════════════════════════════════════════════════════════════════════════════

def generate_rebar_schedule(wall_height_ft: float, base_width_ft: float,
                             stem_thick_ft: float, base_thick_ft: float,
                             run_length_ft: float = 1.0,
                             stem_bar: int = 6, stem_spacing: float = 9.0,
                             base_bot_bar: int = 6, base_bot_spacing: float = 9.0,
                             base_top_bar: int = 5, base_top_spacing: float = 12.0,
                             horiz_bar: int = 4, horiz_spacing: float = 12.0,
                             cover_in: float = 3.0,
                             fy_ksi: float = 60.0) -> list[dict]:
    """
    Generate rebar schedule as a list of bar mark dicts.

    Returns list of:
        {"mark": "S1", "size": "#6", "length_ft": 12.5, "qty": 14,
         "shape": "Straight", "location": "Stem vertical (water face)",
         "weight_lb": 92.8}
    """
    H = wall_height_ft
    B = base_width_ft
    rl = run_length_ft

    def bar_weight_plf(size: int) -> float:
        """Weight per linear foot of bar."""
        db = REBAR_DB[size][0]
        return 3.4 * db ** 2  # approximate lb/ft

    def n_bars(length_in: float, spacing_in: float) -> int:
        return max(1, math.ceil(length_in / spacing_in) + 1)

    # Development length
    db_stem = REBAR_DB[stem_bar][0]
    ld_ft = round(fy_ksi * 1000.0 * db_stem / (20.0 * math.sqrt(4000.0)) / 12.0, 1)

    schedule = []

    # S1: Stem vertical — water face (full height + embedment)
    s1_len = H + base_thick_ft + ld_ft  # hook into base
    s1_qty = n_bars(rl * 12, stem_spacing)
    schedule.append({
        "mark": "S1", "size": f"#{stem_bar}",
        "length_ft": round(s1_len, 1), "qty": s1_qty,
        "shape": "L-hook", "location": "Stem vertical (water face)",
        "weight_lb": round(s1_qty * s1_len * bar_weight_plf(stem_bar), 1),
    })

    # S2: Stem vertical — earth face (cutoff at 60% height)
    s2_len = H * 0.6 + base_thick_ft + ld_ft
    s2_qty = s1_qty
    schedule.append({
        "mark": "S2", "size": f"#{stem_bar}",
        "length_ft": round(s2_len, 1), "qty": s2_qty,
        "shape": "L-hook", "location": "Stem vertical (earth face)",
        "weight_lb": round(s2_qty * s2_len * bar_weight_plf(stem_bar), 1),
    })

    # S3: Stem horizontal — both faces
    s3_len = rl + 1.0  # +1ft for hook/splice
    n_horiz_rows = n_bars(H * 12, horiz_spacing)
    s3_qty = n_horiz_rows * 2  # both faces
    schedule.append({
        "mark": "S3", "size": f"#{horiz_bar}",
        "length_ft": round(s3_len, 1), "qty": s3_qty,
        "shape": "Straight", "location": "Stem horizontal (both faces)",
        "weight_lb": round(s3_qty * s3_len * bar_weight_plf(horiz_bar), 1),
    })

    # B1: Base bottom (heel region — primary)
    b1_len = B + 1.0  # +1ft for hook
    b1_qty = n_bars(rl * 12, base_bot_spacing)
    schedule.append({
        "mark": "B1", "size": f"#{base_bot_bar}",
        "length_ft": round(b1_len, 1), "qty": b1_qty,
        "shape": "Straight", "location": "Base bottom (full width)",
        "weight_lb": round(b1_qty * b1_len * bar_weight_plf(base_bot_bar), 1),
    })

    # B2: Base top (toe region — negative moment)
    b2_len = base_width_ft * 0.5 + ld_ft  # toe + development
    b2_qty = n_bars(rl * 12, base_top_spacing)
    schedule.append({
        "mark": "B2", "size": f"#{base_top_bar}",
        "length_ft": round(b2_len, 1), "qty": b2_qty,
        "shape": "Straight", "location": "Base top (toe region)",
        "weight_lb": round(b2_qty * b2_len * bar_weight_plf(base_top_bar), 1),
    })

    # D1: Dowels (stem to base connection)
    d1_len = 2 * ld_ft + base_thick_ft  # embedment both directions
    d1_qty = s1_qty
    schedule.append({
        "mark": "D1", "size": f"#{stem_bar}",
        "length_ft": round(d1_len, 1), "qty": d1_qty,
        "shape": "L-hook", "location": "Stem-base dowels",
        "weight_lb": round(d1_qty * d1_len * bar_weight_plf(stem_bar), 1),
    })

    # Total weight
    total_wt = sum(item["weight_lb"] for item in schedule)
    for item in schedule:
        item["pct_of_total"] = round(item["weight_lb"] / total_wt * 100, 1) \
            if total_wt > 0 else 0.0

    return schedule
