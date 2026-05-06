"""
diagrams.py
Structural engineering diagram functions for the retaining wall design app.

Each function returns a plotly.graph_objects.Figure.  The caller is
responsible for rendering (st.plotly_chart) and passing
config={"displayModeBar": False} if desired.
"""

import math
import plotly.graph_objects as go

# ══════════════════════════════════════════════════════════════════════════════
# COLOR PALETTE
# ══════════════════════════════════════════════════════════════════════════════

ORANGE = "#E3610F"           # Arcadis primary
BG = "#1E1E1E"               # Dark background
TEXT = "#AAAAAA"             # Light axis / label text
GRID = "#333333"             # Gridline color
CONCRETE = "#888888"         # Wall outline
EARTH = "#8B6914"            # Earth pressure (brown)
HYDRO = "#3B82F6"            # Hydrostatic (blue)
GREEN = "#16A34A"            # Self-weight
RED = "#DC2626"              # Shear diagram
MOMENT = "#E3610F"           # Moment diagram (orange)
PURPLE = "#7C3AED"           # Bearing pressure

GAMMA_W = 0.0624             # Fresh-water unit weight (kcf)


# ══════════════════════════════════════════════════════════════════════════════
# SHARED HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _dark_layout(fig, title="", height=400):
    """Apply the standard dark-theme layout to *fig*."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=13, color=ORANGE),
                   x=0.5, xanchor="center"),
        height=height,
        margin=dict(l=60, r=20, t=40, b=40),
        plot_bgcolor=BG,
        paper_bgcolor=BG,
        font=dict(color=TEXT, size=11),
        xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, tickfont=dict(color=TEXT)),
        yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, tickfont=dict(color=TEXT)),
        showlegend=False,
    )


def _wall_outline(fig, toe, stem_w, base_w, base_t, wall_h,
                  color=CONCRETE, width=2, fill=True):
    """
    Add a closed wall cross-section (stem + base slab) to *fig*.
    Origin is at the left-bottom of the base slab.

    Returns nothing; mutates *fig* in-place.
    """
    # Base slab rectangle
    bx = [0, base_w, base_w, 0, 0]
    by = [0, 0, base_t, base_t, 0]

    # Stem rectangle (sits on top of slab)
    sx = [toe, toe + stem_w, toe + stem_w, toe, toe]
    sy = [base_t, base_t, base_t + wall_h, base_t + wall_h, base_t]

    if fill:
        fig.add_trace(go.Scatter(
            x=bx, y=by, mode="lines", fill="toself",
            fillcolor="rgba(136,136,136,0.15)",
            line=dict(color=color, width=width),
            hoverinfo="skip",
        ))
        fig.add_trace(go.Scatter(
            x=sx, y=sy, mode="lines", fill="toself",
            fillcolor="rgba(136,136,136,0.15)",
            line=dict(color=color, width=width),
            hoverinfo="skip",
        ))
    else:
        fig.add_trace(go.Scatter(
            x=bx + [None] + sx, y=by + [None] + sy,
            mode="lines", line=dict(color=color, width=width),
            hoverinfo="skip",
        ))


def _equal_axes(fig, base_w, base_t, wall_h, pad_frac=0.15):
    """Lock aspect ratio and set sensible axis ranges."""
    total_h = base_t + wall_h
    span = max(base_w, total_h)
    pad = span * pad_frac
    fig.update_xaxes(scaleanchor="y", range=[-pad, base_w + pad])
    fig.update_yaxes(range=[-pad, base_t + wall_h + pad])


def _force_arrow(fig, x0, y0, x1, y1, color, text, textpos="top center",
                 arrowsize=1.2, font_size=10):
    """Add a labelled arrow annotation to *fig*."""
    fig.add_annotation(
        x=x1, y=y1, ax=x0, ay=y0,
        xref="x", yref="y", axref="x", ayref="y",
        showarrow=True, arrowhead=3, arrowsize=arrowsize, arrowwidth=2,
        arrowcolor=color,
        text=text,
        font=dict(size=font_size, color=color),
        xanchor="center",
        yanchor="bottom" if "top" in textpos else "top",
    )


# ══════════════════════════════════════════════════════════════════════════════
# 1.  WALL SECTION
# ══════════════════════════════════════════════════════════════════════════════

def draw_wall_section(session_state):
    """2-D side-view cross-section of the retaining wall with dimensions."""
    s = session_state
    wh = s["wallHeight"]
    st_w = s["stemThick"]
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    heel = s["heelLength"]
    water = min(s["diffHead"], wh)

    fig = go.Figure()
    _wall_outline(fig, toe, st_w, bw, bt, wh)

    # Ground line on heel side (right of stem, at top of slab)
    ground_h = bt  # ground surface flush with top of slab
    fig.add_trace(go.Scatter(
        x=[toe + st_w, bw + bw * 0.08],
        y=[ground_h, ground_h],
        mode="lines",
        line=dict(color=EARTH, width=1.5, dash="dashdot"),
        hoverinfo="skip",
    ))
    fig.add_annotation(x=bw + bw * 0.05, y=ground_h, text="GL",
                       showarrow=False, font=dict(color=EARTH, size=9),
                       xanchor="left")

    # Water level line (heel side)
    if water > 0:
        wl_y = bt + water
        fig.add_trace(go.Scatter(
            x=[toe + st_w - st_w * 0.3, bw + bw * 0.08],
            y=[wl_y, wl_y],
            mode="lines",
            line=dict(color=HYDRO, width=1.5, dash="dash"),
            hoverinfo="skip",
        ))
        fig.add_annotation(x=bw + bw * 0.05, y=wl_y,
                           text=f"WL {water:.1f}'",
                           showarrow=False,
                           font=dict(color=HYDRO, size=9), xanchor="left")

    # ── Dimension annotations ──
    dim_y = -bt * 0.6
    # Base width
    fig.add_annotation(x=bw / 2, y=dim_y,
                       text=f"\u2190 {bw:.1f} ft \u2192",
                       showarrow=False, font=dict(size=10, color=TEXT))
    # Toe
    fig.add_annotation(x=toe / 2, y=-bt * 0.25,
                       text=f"{toe:.1f}'",
                       showarrow=False, font=dict(size=9, color=TEXT))
    # Heel
    heel_x = toe + st_w + heel / 2
    fig.add_annotation(x=heel_x, y=-bt * 0.25,
                       text=f"{heel:.1f}'",
                       showarrow=False, font=dict(size=9, color=TEXT))
    # Wall height (right side)
    fig.add_annotation(x=bw + bw * 0.12, y=bt + wh / 2,
                       text=f"{wh:.1f} ft",
                       showarrow=False, font=dict(size=10, color=TEXT),
                       textangle=-90)
    # Stem thickness
    fig.add_annotation(x=toe + st_w / 2, y=bt + wh + wh * 0.04,
                       text=f"{st_w:.1f}'",
                       showarrow=False, font=dict(size=9, color=TEXT))
    # Base thickness
    fig.add_annotation(x=-bw * 0.06, y=bt / 2,
                       text=f"{bt:.1f}'",
                       showarrow=False, font=dict(size=9, color=TEXT),
                       textangle=-90)

    _dark_layout(fig, title="Wall Cross-Section", height=400)
    _equal_axes(fig, bw, bt, wh)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 2.  EARTH PRESSURE DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_earth_pressure_diagram(session_state):
    """Triangular at-rest earth pressure on the heel side of the stem."""
    s = session_state
    wh = s["wallHeight"]
    st_w = s["stemThick"]
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    K0 = s["k0"]
    gamma_s = s["soilUnitWt"] / 1000.0  # pcf -> kcf

    H = wh  # stem height used for pressure calc
    p_base = K0 * gamma_s * H  # ksf at base of stem

    fig = go.Figure()
    _wall_outline(fig, toe, st_w, bw, bt, wh)

    # Pressure polygon: triangular, zero at top, p_base at bottom
    stem_face_x = toe + st_w  # heel-side face of stem
    top_y = bt + wh
    bot_y = bt

    # Scale pressure so the diagram is visually clear
    p_scale = max(bw * 0.35, 2.0) / max(p_base, 1e-6)

    poly_x = [stem_face_x, stem_face_x + p_base * p_scale, stem_face_x]
    poly_y = [top_y, bot_y, bot_y]

    fig.add_trace(go.Scatter(
        x=poly_x, y=poly_y, mode="lines",
        fill="toself",
        fillcolor="rgba(139,105,20,0.25)",
        line=dict(color=EARTH, width=2),
        hoverinfo="skip",
    ))

    # Horizontal arrows pointing LEFT toward wall
    n_arrows = 5
    for i in range(n_arrows + 1):
        frac = i / n_arrows
        y_i = top_y - frac * H
        p_i = K0 * gamma_s * frac * H
        if p_i > 0.001:
            fig.add_annotation(
                x=stem_face_x, y=y_i,
                ax=stem_face_x + p_i * p_scale, ay=y_i,
                xref="x", yref="y", axref="x", ayref="y",
                showarrow=True, arrowhead=3, arrowsize=1.0, arrowwidth=1.5,
                arrowcolor=EARTH, text="", standoff=0,
            )

    # Annotate pressure values
    fig.add_annotation(
        x=stem_face_x + p_base * p_scale + bw * 0.03, y=bot_y,
        text=f"{p_base:.3f} ksf",
        showarrow=False, font=dict(size=10, color=EARTH), xanchor="left",
    )
    fig.add_annotation(
        x=stem_face_x + bw * 0.03, y=top_y,
        text="0 ksf",
        showarrow=False, font=dict(size=10, color=EARTH), xanchor="left",
    )

    # Resultant force
    Pe = K0 * gamma_s * H ** 2 / 2.0  # kip/ft
    arm = H / 3.0  # from base of stem
    res_y = bt + arm
    res_x = stem_face_x + p_base * p_scale * 0.5

    fig.add_annotation(
        x=res_x + bw * 0.04, y=res_y,
        text=f"P_e = {Pe:.2f} k/ft @ H/3 = {arm:.1f}' from base",
        showarrow=True, arrowhead=2, arrowcolor=EARTH,
        ax=40, ay=-25,
        font=dict(size=10, color=EARTH),
    )

    _dark_layout(fig, title="At-Rest Earth Pressure (K\u2080)", height=400)
    _equal_axes(fig, bw, bt, wh, pad_frac=0.2)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 3.  HYDROSTATIC PRESSURE DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_hydrostatic_diagram(session_state):
    """Triangular hydrostatic pressure on LEFT (wet) side, arrows pointing RIGHT toward wall."""
    s = session_state
    wh = s["wallHeight"]
    st_w = s["stemThick"]
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    water = min(s["diffHead"], wh)

    fig = go.Figure()
    _wall_outline(fig, toe, st_w, bw, bt, wh)

    if water <= 0:
        _dark_layout(fig, title="Hydrostatic Pressure (No Water)", height=400)
        _equal_axes(fig, bw, bt, wh)
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        return fig

    p_max = GAMMA_W * water  # ksf at base of water column

    stem_face_x = toe  # LEFT face of stem (wet side)
    ws_y = bt + water
    bot_y = bt

    p_scale = max(bw * 0.35, 2.0) / max(p_max, 1e-6)

    # Pressure polygon — LEFT of stem, expanding leftward
    poly_x = [stem_face_x, stem_face_x - p_max * p_scale, stem_face_x]
    poly_y = [ws_y, bot_y, bot_y]

    fig.add_trace(go.Scatter(
        x=poly_x, y=poly_y, mode="lines",
        fill="toself",
        fillcolor="rgba(59,130,246,0.20)",
        line=dict(color=HYDRO, width=2),
        hoverinfo="skip",
    ))

    # Horizontal arrows pointing RIGHT (toward wall)
    n_arrows = 5
    for i in range(n_arrows + 1):
        frac = i / n_arrows
        y_i = ws_y - frac * water
        p_i = GAMMA_W * frac * water
        if p_i > 0.001:
            fig.add_annotation(
                x=stem_face_x, y=y_i,
                ax=stem_face_x - p_i * p_scale, ay=y_i,
                xref="x", yref="y", axref="x", ayref="y",
                showarrow=True, arrowhead=3, arrowsize=1.0, arrowwidth=1.5,
                arrowcolor=HYDRO, text="", standoff=0,
            )

    # Water surface line
    fig.add_trace(go.Scatter(
        x=[stem_face_x - p_max * p_scale - bw * 0.05, stem_face_x + st_w * 0.3],
        y=[ws_y, ws_y],
        mode="lines",
        line=dict(color=HYDRO, width=1.5, dash="dash"),
        hoverinfo="skip",
    ))
    fig.add_annotation(x=stem_face_x - p_max * p_scale - bw * 0.05, y=ws_y,
                       text=f"WL {water:.1f}'",
                       showarrow=False, font=dict(color=HYDRO, size=9),
                       xanchor="right")

    # Pressure annotation
    fig.add_annotation(
        x=stem_face_x - p_max * p_scale - bw * 0.03, y=bot_y,
        text=f"{p_max:.4f} ksf",
        showarrow=False, font=dict(size=10, color=HYDRO), xanchor="right",
    )

    # Resultant
    Pw = GAMMA_W * water ** 2 / 2.0
    arm = water / 3.0
    res_y = bt + arm

    fig.add_annotation(
        x=stem_face_x - p_max * p_scale * 0.5 - bw * 0.04, y=res_y,
        text=f"P_w = {Pw:.2f} k/ft @ {arm:.1f}' from base",
        showarrow=True, arrowhead=2, arrowcolor=HYDRO,
        ax=-40, ay=-25,
        font=dict(size=10, color=HYDRO),
    )

    _dark_layout(fig, title="Hydrostatic Pressure (Wet Side)", height=400)
    _equal_axes(fig, bw, bt, wh, pad_frac=0.3)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 4.  COMBINED LOAD DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_combined_load_diagram(session_state):
    """Wall cross-section with all lateral and gravity loads overlaid."""
    s = session_state
    wh = s["wallHeight"]
    st_w = s["stemThick"]
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    K0 = s["k0"]
    gamma_s = s["soilUnitWt"] / 1000.0
    water = min(s["diffHead"], wh)
    gamma_c = 0.150  # kcf

    H = wh
    p_earth_base = K0 * gamma_s * H
    p_water_base = GAMMA_W * water if water > 0 else 0.0

    stem_face_x = toe + st_w
    top_y = bt + wh
    bot_y = bt

    max_p = max(p_earth_base, p_water_base, 0.001)
    p_scale = max(bw * 0.30, 2.0) / max_p

    fig = go.Figure()
    _wall_outline(fig, toe, st_w, bw, bt, wh)

    # --- Earth pressure polygon (brown) ---
    poly_x = [stem_face_x, stem_face_x + p_earth_base * p_scale, stem_face_x]
    poly_y = [top_y, bot_y, bot_y]
    fig.add_trace(go.Scatter(
        x=poly_x, y=poly_y, mode="lines", fill="toself",
        fillcolor="rgba(139,105,20,0.20)",
        line=dict(color=EARTH, width=1.5),
        hoverinfo="skip", name="Earth",
    ))
    Pe = K0 * gamma_s * H ** 2 / 2.0
    fig.add_annotation(
        x=stem_face_x + p_earth_base * p_scale + bw * 0.02,
        y=bt + H / 3,
        text=f"P_e={Pe:.2f} k/ft",
        showarrow=False, font=dict(size=9, color=EARTH), xanchor="left",
    )

    # --- Hydrostatic polygon (blue, LEFT side of wall — wet side) ---
    wet_face_x = toe  # left face of stem
    if water > 0:
        ws_y = bt + water
        hw_x = [wet_face_x, wet_face_x - p_water_base * p_scale, wet_face_x]
        hw_y = [ws_y, bot_y, bot_y]
        fig.add_trace(go.Scatter(
            x=hw_x, y=hw_y, mode="lines", fill="toself",
            fillcolor="rgba(59,130,246,0.15)",
            line=dict(color=HYDRO, width=1.5),
            hoverinfo="skip", name="Hydro",
        ))
        Pw = GAMMA_W * water ** 2 / 2.0
        fig.add_annotation(
            x=wet_face_x - p_water_base * p_scale - bw * 0.02,
            y=bt + water / 3,
            text=f"P_w={Pw:.2f} k/ft",
            showarrow=False, font=dict(size=9, color=HYDRO), xanchor="right",
        )

    # --- Self-weight arrows (green, downward) ---
    W_stem = gamma_c * st_w * wh  # kip/ft
    W_slab = gamma_c * bw * bt

    # Stem self-weight arrow (at centroid of stem)
    stem_cx = toe + st_w / 2.0
    stem_cy = bt + wh / 2.0
    arrow_len = wh * 0.18
    _force_arrow(fig, stem_cx, stem_cy + arrow_len / 2,
                 stem_cx, stem_cy - arrow_len / 2,
                 GREEN, f"W_stem={W_stem:.2f} k/ft", font_size=9)

    # Slab self-weight arrow (at centroid of slab)
    slab_cx = bw / 2.0
    slab_cy = bt / 2.0
    _force_arrow(fig, slab_cx, slab_cy + arrow_len / 3,
                 slab_cx, slab_cy - arrow_len / 3,
                 GREEN, f"W_slab={W_slab:.2f} k/ft", font_size=9)

    _dark_layout(fig, title="Combined Loading", height=400)
    _equal_axes(fig, bw, bt, wh, pad_frac=0.22)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 5.  STEM SHEAR DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_stem_shear_diagram(session_state):
    """
    Shear V(y) along the stem height.
    V(y) = K0*gamma_s*(H-y)^2/2 + gamma_w*max(0, water-y)^2/2
    """
    s = session_state
    H = s["wallHeight"]
    K0 = s["k0"]
    gamma_s = s["soilUnitWt"] / 1000.0
    water = min(s["diffHead"], H)

    n = 200
    ys = [i * H / n for i in range(n + 1)]
    vs = []
    for y in ys:
        v_earth = K0 * gamma_s * (H - y) ** 2 / 2.0
        hw = max(0.0, water - y)
        v_water = GAMMA_W * hw ** 2 / 2.0
        vs.append(v_earth + v_water)

    V_max = vs[0]

    fig = go.Figure()

    # Filled shear area
    fig.add_trace(go.Scatter(
        x=vs + [0], y=ys + [0],
        mode="lines", fill="tozerox",
        fillcolor="rgba(220,38,38,0.25)",
        line=dict(color=RED, width=2),
        hoverinfo="skip",
    ))

    # Zero axis
    fig.add_trace(go.Scatter(
        x=[0, 0], y=[0, H],
        mode="lines", line=dict(color=TEXT, width=1, dash="dot"),
        hoverinfo="skip",
    ))

    # Annotate V_max
    fig.add_annotation(
        x=V_max, y=0,
        text=f"V_max = {V_max:.2f} kip/ft",
        showarrow=True, arrowhead=2, arrowcolor=RED,
        ax=50, ay=-30,
        font=dict(size=11, color=RED),
    )

    _dark_layout(fig, title="Stem Shear Diagram", height=400)
    fig.update_xaxes(title_text="Shear V (kip/ft)", title_font=dict(color=TEXT))
    fig.update_yaxes(title_text="Height from Base (ft)", title_font=dict(color=TEXT))
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 6.  STEM MOMENT DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_stem_moment_diagram(session_state):
    """
    Moment M(y) along the stem height.
    M(y) = K0*gamma_s*(H-y)^3/6 + gamma_w*max(0, water-y)^3/6
    """
    s = session_state
    H = s["wallHeight"]
    K0 = s["k0"]
    gamma_s = s["soilUnitWt"] / 1000.0
    water = min(s["diffHead"], H)

    n = 200
    ys = [i * H / n for i in range(n + 1)]
    ms = []
    for y in ys:
        m_earth = K0 * gamma_s * (H - y) ** 3 / 6.0
        hw = max(0.0, water - y)
        m_water = GAMMA_W * hw ** 3 / 6.0
        ms.append(m_earth + m_water)

    M_max = ms[0]

    fig = go.Figure()

    # Filled moment area
    fig.add_trace(go.Scatter(
        x=ms + [0], y=ys + [0],
        mode="lines", fill="tozerox",
        fillcolor="rgba(227,97,15,0.25)",
        line=dict(color=MOMENT, width=2),
        hoverinfo="skip",
    ))

    # Zero axis
    fig.add_trace(go.Scatter(
        x=[0, 0], y=[0, H],
        mode="lines", line=dict(color=TEXT, width=1, dash="dot"),
        hoverinfo="skip",
    ))

    # Annotate M_max
    fig.add_annotation(
        x=M_max, y=0,
        text=f"M_max = {M_max:.2f} kip-ft/ft",
        showarrow=True, arrowhead=2, arrowcolor=MOMENT,
        ax=50, ay=-30,
        font=dict(size=11, color=MOMENT),
    )

    _dark_layout(fig, title="Stem Moment Diagram", height=400)
    fig.update_xaxes(title_text="Moment M (kip-ft/ft)",
                     title_font=dict(color=TEXT))
    fig.update_yaxes(title_text="Height from Base (ft)",
                     title_font=dict(color=TEXT))
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 7.  BASE SHEAR DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_base_shear_diagram(session_state, checks):
    """
    Shear diagram along the base slab width (toe to heel).

    Uses linear bearing pressure from stability checks and subtracts slab
    self-weight to get the net upward pressure, then integrates to get V(x).
    Structural engineering convention: slab drawn at top, diagram hangs below.
    """
    s = session_state
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    st_w = s["stemThick"]
    gamma_c = 0.150  # kcf

    stab = checks["stability"]
    forces = stab["forces"]
    W = forces["W"]
    eccentricity = stab["eccentricity"]
    kern = stab["kern"]

    # Bearing pressure distribution (trapezoidal or triangular)
    q_max = stab["q_max"]
    if abs(eccentricity) <= kern:
        q_min = (W / bw) * (1.0 - 6.0 * eccentricity / bw)
    else:
        q_min = 0.0

    w_slab = gamma_c * bt  # self-weight per unit area (ksf)

    n = 300
    dx = bw / n
    xs = [i * dx for i in range(n + 1)]
    vs = []

    # Integrate net pressure from toe (x=0)
    v = 0.0
    for i, x in enumerate(xs):
        q_x = q_max + (q_min - q_max) * x / bw
        q_net = q_x - w_slab
        if i > 0:
            q_prev = q_max + (q_min - q_max) * xs[i - 1] / bw - w_slab
            v += (q_net + q_prev) / 2.0 * dx
        vs.append(v)

    # Critical section at d from stem face
    d_in = bt * 12.0 * 0.85
    d_ft = d_in / 12.0
    crit_toe = max(toe - d_ft, 0)
    crit_heel = min(toe + st_w + d_ft, bw)

    v_min = min(vs)
    v_max = max(vs)
    v_range = max(abs(v_min), abs(v_max), 0.01)

    # Slab thickness for visual representation at top
    slab_visual_h = v_range * 0.12

    fig = go.Figure()

    # --- Base slab rectangle at the top ---
    fig.add_trace(go.Scatter(
        x=[0, bw, bw, 0, 0],
        y=[0, 0, slab_visual_h, slab_visual_h, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(136,136,136,0.3)",
        line=dict(color=CONCRETE, width=2),
        hoverinfo="skip",
    ))

    # Stem location indicator on slab
    fig.add_trace(go.Scatter(
        x=[toe, toe + st_w, toe + st_w, toe, toe],
        y=[0, 0, slab_visual_h, slab_visual_h, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(136,136,136,0.5)",
        line=dict(color=CONCRETE, width=1.5),
        hoverinfo="skip",
    ))

    # --- Shear diagram below slab (positive up, negative down) ---
    # Split into positive and negative fills
    xs_pos = []
    vs_pos = []
    xs_neg = []
    vs_neg = []
    for i, x in enumerate(xs):
        xs_pos.append(x)
        vs_pos.append(max(vs[i], 0))
        xs_neg.append(x)
        vs_neg.append(min(vs[i], 0))

    # Negative shear fill (hangs below zero line)
    fig.add_trace(go.Scatter(
        x=xs_neg + [xs_neg[-1], xs_neg[0]],
        y=[-v for v in vs_neg] + [0, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(220,38,38,0.20)",
        line=dict(color="rgba(0,0,0,0)", width=0),
        hoverinfo="skip",
    ))

    # Positive shear fill (above zero line, but shown inverted below slab)
    fig.add_trace(go.Scatter(
        x=xs_pos + [xs_pos[-1], xs_pos[0]],
        y=[-v for v in vs_pos] + [0, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(220,38,38,0.15)",
        line=dict(color="rgba(0,0,0,0)", width=0),
        hoverinfo="skip",
    ))

    # Shear curve outline
    fig.add_trace(go.Scatter(
        x=xs, y=[-v for v in vs], mode="lines",
        line=dict(color=RED, width=2.5),
        hoverinfo="skip",
    ))

    # Zero / baseline
    fig.add_trace(go.Scatter(
        x=[0, bw], y=[0, 0],
        mode="lines", line=dict(color="#555555", width=1),
        hoverinfo="skip",
    ))

    # --- Stem face dashed lines ---
    y_lo = -v_range * 1.25
    fig.add_shape(type="line", x0=toe, y0=y_lo, x1=toe, y1=slab_visual_h,
                  line=dict(color=CONCRETE, width=1.2, dash="dash"))
    fig.add_shape(type="line", x0=toe + st_w, y0=y_lo,
                  x1=toe + st_w, y1=slab_visual_h,
                  line=dict(color=CONCRETE, width=1.2, dash="dash"))
    fig.add_annotation(x=toe + st_w / 2, y=slab_visual_h * 1.6,
                       text="stem", showarrow=False,
                       font=dict(size=8, color=CONCRETE))

    # --- Critical section lines ---
    fig.add_shape(type="line", x0=crit_toe, y0=y_lo,
                  x1=crit_toe, y1=slab_visual_h,
                  line=dict(color=RED, width=1, dash="dot"))
    fig.add_annotation(x=crit_toe, y=y_lo * 0.95,
                       text="d from<br>face",
                       showarrow=False, font=dict(size=7, color=RED),
                       yanchor="top")

    fig.add_shape(type="line", x0=crit_heel, y0=y_lo,
                  x1=crit_heel, y1=slab_visual_h,
                  line=dict(color=RED, width=1, dash="dot"))
    fig.add_annotation(x=crit_heel, y=y_lo * 0.95,
                       text="d from<br>face",
                       showarrow=False, font=dict(size=7, color=RED),
                       yanchor="top")

    # --- Annotate shear at stem faces ---
    idx_toe = min(int(toe / bw * n), n)
    v_toe = vs[idx_toe]
    fig.add_annotation(
        x=toe, y=-v_toe,
        text=f"V = {v_toe:.2f} k/ft",
        showarrow=True, arrowhead=2, arrowcolor=RED,
        ax=-55, ay=-20,
        font=dict(size=10, color=RED),
    )

    idx_heel = min(int((toe + st_w) / bw * n), n)
    v_heel = vs[idx_heel]
    fig.add_annotation(
        x=toe + st_w, y=-v_heel,
        text=f"V = {v_heel:.2f} k/ft",
        showarrow=True, arrowhead=2, arrowcolor=RED,
        ax=55, ay=-20,
        font=dict(size=10, color=RED),
    )

    # --- Annotate V at critical sections ---
    idx_crit_toe = min(int(crit_toe / bw * n), n)
    v_crit_toe = vs[idx_crit_toe]
    fig.add_annotation(
        x=crit_toe, y=-v_crit_toe,
        text=f"V_crit = {v_crit_toe:.2f}",
        showarrow=True, arrowhead=2, arrowcolor=RED,
        ax=-45, ay=20,
        font=dict(size=9, color=RED),
    )

    idx_crit_heel = min(int(crit_heel / bw * n), n)
    v_crit_heel = vs[idx_crit_heel]
    fig.add_annotation(
        x=crit_heel, y=-v_crit_heel,
        text=f"V_crit = {v_crit_heel:.2f}",
        showarrow=True, arrowhead=2, arrowcolor=RED,
        ax=45, ay=20,
        font=dict(size=9, color=RED),
    )

    # --- Light engineering layout ---
    fig.update_layout(
        title=dict(text="Base Slab Shear Diagram",
                   font=dict(size=13, color="#333333"),
                   x=0.5, xanchor="center"),
        height=350,
        margin=dict(l=65, r=20, t=40, b=45),
        plot_bgcolor="#FAFAFA",
        paper_bgcolor="#FAFAFA",
        font=dict(color="#333333", size=11),
        showlegend=False,
    )
    fig.update_xaxes(
        title_text="Distance from Toe (ft)",
        title_font=dict(color="#555555"),
        gridcolor="#E0E0E0", zerolinecolor="#AAAAAA",
        tickfont=dict(color="#555555"),
        range=[-bw * 0.05, bw * 1.05],
    )
    fig.update_yaxes(
        title_text="Shear V (kip/ft)",
        title_font=dict(color="#555555"),
        gridcolor="#E0E0E0", zerolinecolor="#AAAAAA",
        tickfont=dict(color="#555555"),
        range=[y_lo, slab_visual_h * 2.5],
        autorange="reversed",
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 8.  BASE MOMENT DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_base_moment_diagram(session_state, checks):
    """
    Moment diagram along the base slab width (toe to heel).

    Integrates the shear diagram to get M(x).
    Structural engineering convention: slab at top, positive moment (sagging)
    plotted below baseline, negative moment (hogging) above.
    """
    s = session_state
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    st_w = s["stemThick"]
    gamma_c = 0.150

    stab = checks["stability"]
    forces = stab["forces"]
    W = forces["W"]
    eccentricity = stab["eccentricity"]
    kern = stab["kern"]

    q_max = stab["q_max"]
    if abs(eccentricity) <= kern:
        q_min = (W / bw) * (1.0 - 6.0 * eccentricity / bw)
    else:
        q_min = 0.0

    w_slab = gamma_c * bt

    n = 300
    dx = bw / n
    xs = [i * dx for i in range(n + 1)]
    vs = []
    ms = []

    # Build shear first
    v = 0.0
    for i, x in enumerate(xs):
        q_x = q_max + (q_min - q_max) * x / bw
        q_net = q_x - w_slab
        if i > 0:
            q_prev = q_max + (q_min - q_max) * xs[i - 1] / bw - w_slab
            v += (q_net + q_prev) / 2.0 * dx
        vs.append(v)

    # Integrate shear to get moment
    m = 0.0
    for i, x in enumerate(xs):
        if i > 0:
            m += (vs[i] + vs[i - 1]) / 2.0 * dx
        ms.append(m)

    m_max = max(ms)
    m_min = min(ms)
    m_range = max(abs(m_max), abs(m_min), 0.01)

    # Slab visual thickness at top
    slab_visual_h = m_range * 0.10

    fig = go.Figure()

    # --- Base slab rectangle at the top ---
    fig.add_trace(go.Scatter(
        x=[0, bw, bw, 0, 0],
        y=[0, 0, slab_visual_h, slab_visual_h, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(136,136,136,0.3)",
        line=dict(color=CONCRETE, width=2),
        hoverinfo="skip",
    ))

    # Stem location indicator on slab
    fig.add_trace(go.Scatter(
        x=[toe, toe + st_w, toe + st_w, toe, toe],
        y=[0, 0, slab_visual_h, slab_visual_h, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(136,136,136,0.5)",
        line=dict(color=CONCRETE, width=1.5),
        hoverinfo="skip",
    ))

    # --- Moment diagram: positive (sagging) below baseline, negative above ---
    # Convention: plot M with sign inverted so sagging hangs below
    ms_plot = [m for m in ms]

    # Positive moment fill (sagging, hangs below)
    ms_pos_fill = [max(m, 0) for m in ms_plot]
    fig.add_trace(go.Scatter(
        x=xs + [xs[-1], xs[0]],
        y=ms_pos_fill + [0, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(227,97,15,0.20)",
        line=dict(color="rgba(0,0,0,0)", width=0),
        hoverinfo="skip",
    ))

    # Negative moment fill (hogging, rises above)
    ms_neg_fill = [min(m, 0) for m in ms_plot]
    fig.add_trace(go.Scatter(
        x=xs + [xs[-1], xs[0]],
        y=ms_neg_fill + [0, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(227,97,15,0.12)",
        line=dict(color="rgba(0,0,0,0)", width=0),
        hoverinfo="skip",
    ))

    # Moment curve outline
    fig.add_trace(go.Scatter(
        x=xs, y=ms_plot, mode="lines",
        line=dict(color=MOMENT, width=2.5),
        hoverinfo="skip",
    ))

    # Zero / baseline
    fig.add_trace(go.Scatter(
        x=[0, bw], y=[0, 0],
        mode="lines", line=dict(color="#555555", width=1),
        hoverinfo="skip",
    ))

    # --- Stem face dashed lines ---
    y_lo = m_range * 1.25
    y_hi = -m_range * 0.5 if m_min < 0 else -m_range * 0.15
    fig.add_shape(type="line", x0=toe, y0=y_hi, x1=toe, y1=y_lo,
                  line=dict(color=CONCRETE, width=1.2, dash="dash"))
    fig.add_shape(type="line", x0=toe + st_w, y0=y_hi,
                  x1=toe + st_w, y1=y_lo,
                  line=dict(color=CONCRETE, width=1.2, dash="dash"))
    fig.add_annotation(x=toe + st_w / 2, y=slab_visual_h * 1.6,
                       text="stem", showarrow=False,
                       font=dict(size=8, color=CONCRETE))

    # --- Annotate moment at stem faces ---
    idx_toe = min(int(toe / bw * n), n)
    m_toe = ms[idx_toe]
    fig.add_annotation(
        x=toe, y=m_toe,
        text=f"M = {m_toe:.2f} k-ft/ft",
        showarrow=True, arrowhead=2, arrowcolor=MOMENT,
        ax=-55, ay=-20,
        font=dict(size=10, color=MOMENT),
    )

    idx_heel = min(int((toe + st_w) / bw * n), n)
    m_heel = ms[idx_heel]
    fig.add_annotation(
        x=toe + st_w, y=m_heel,
        text=f"M = {m_heel:.2f} k-ft/ft",
        showarrow=True, arrowhead=2, arrowcolor=MOMENT,
        ax=55, ay=-20,
        font=dict(size=10, color=MOMENT),
    )

    # --- Max positive and negative moment annotations ---
    x_max = xs[ms.index(m_max)]
    x_min = xs[ms.index(m_min)]

    if abs(m_max) > 0.01 and abs(x_max - toe) > dx * 3 and abs(x_max - (toe + st_w)) > dx * 3:
        fig.add_annotation(
            x=x_max, y=m_max,
            text=f"M_max = +{m_max:.2f}",
            showarrow=True, arrowhead=2, arrowcolor=MOMENT,
            ax=0, ay=25,
            font=dict(size=9, color=MOMENT),
        )
        fig.add_trace(go.Scatter(
            x=[x_max], y=[m_max], mode="markers",
            marker=dict(symbol="circle", size=6, color=MOMENT),
            hoverinfo="skip",
        ))

    if m_min < -0.01 and abs(x_min - toe) > dx * 3 and abs(x_min - (toe + st_w)) > dx * 3:
        fig.add_annotation(
            x=x_min, y=m_min,
            text=f"M_min = {m_min:.2f}",
            showarrow=True, arrowhead=2, arrowcolor=MOMENT,
            ax=0, ay=-25,
            font=dict(size=9, color=MOMENT),
        )
        fig.add_trace(go.Scatter(
            x=[x_min], y=[m_min], mode="markers",
            marker=dict(symbol="circle", size=6, color=MOMENT),
            hoverinfo="skip",
        ))

    # --- Light engineering layout ---
    fig.update_layout(
        title=dict(text="Base Slab Moment Diagram",
                   font=dict(size=13, color="#333333"),
                   x=0.5, xanchor="center"),
        height=350,
        margin=dict(l=65, r=20, t=40, b=45),
        plot_bgcolor="#FAFAFA",
        paper_bgcolor="#FAFAFA",
        font=dict(color="#333333", size=11),
        showlegend=False,
    )
    fig.update_xaxes(
        title_text="Distance from Toe (ft)",
        title_font=dict(color="#555555"),
        gridcolor="#E0E0E0", zerolinecolor="#AAAAAA",
        tickfont=dict(color="#555555"),
        range=[-bw * 0.05, bw * 1.05],
    )
    fig.update_yaxes(
        title_text="Moment M (kip-ft/ft)",
        title_font=dict(color="#555555"),
        gridcolor="#E0E0E0", zerolinecolor="#AAAAAA",
        tickfont=dict(color="#555555"),
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 9.  BEARING PRESSURE DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_bearing_pressure_diagram(session_state, checks):
    """
    Cross-section view with trapezoidal / triangular bearing pressure below
    the base slab, with kern zone, resultant marker, eccentricity dimension,
    and summary text box.
    """
    s = session_state
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    st_w = s["stemThick"]
    wh = s["wallHeight"]

    stab = checks["stability"]
    forces = stab["forces"]
    W = forces["W"]
    q_max = stab["q_max"]
    eccentricity = stab["eccentricity"]
    kern = stab["kern"]
    res_dist = stab["resultant_distance"]
    res_loc_desc = stab["resultant_location"]

    # Compute q_min
    if abs(eccentricity) <= kern:
        q_min = (W / bw) * (1.0 - 6.0 * eccentricity / bw)
        q_min = max(q_min, 0.0)
    else:
        q_min = 0.0

    fig = go.Figure()

    slab_bot = 0.0  # bottom of slab is y=0

    # Scale factor for pressure display
    max_q_display = max(q_max, 0.001)
    q_scale = max(bt * 2.5, wh * 0.25) / max_q_display

    # --- Filled base slab rectangle ---
    fig.add_trace(go.Scatter(
        x=[0, bw, bw, 0, 0],
        y=[slab_bot, slab_bot, slab_bot + bt, slab_bot + bt, slab_bot],
        mode="lines", fill="toself",
        fillcolor="rgba(136,136,136,0.25)",
        line=dict(color=CONCRETE, width=2),
        hoverinfo="skip",
    ))

    # --- Simplified stem rectangle above slab (context) ---
    fig.add_trace(go.Scatter(
        x=[toe, toe + st_w, toe + st_w, toe, toe],
        y=[bt, bt, bt + wh, bt + wh, bt],
        mode="lines", fill="toself",
        fillcolor="rgba(136,136,136,0.12)",
        line=dict(color=CONCRETE, width=1.5),
        hoverinfo="skip",
    ))

    # --- Pressure polygon below slab ---
    if abs(eccentricity) <= kern:
        # Trapezoidal: q_max at toe (x=0), q_min at heel (x=bw)
        # Build gradient-like effect with multiple strips
        n_strips = 30
        for i in range(n_strips):
            x0 = i * bw / n_strips
            x1 = (i + 1) * bw / n_strips
            q_left = q_max + (q_min - q_max) * x0 / bw
            q_right = q_max + (q_min - q_max) * x1 / bw
            frac = i / n_strips
            # Gradient from deeper purple at q_max to lighter at q_min
            alpha = 0.30 - 0.15 * frac
            fig.add_trace(go.Scatter(
                x=[x0, x1, x1, x0, x0],
                y=[slab_bot, slab_bot,
                   slab_bot - q_right * q_scale,
                   slab_bot - q_left * q_scale,
                   slab_bot],
                mode="lines", fill="toself",
                fillcolor=f"rgba(124,58,237,{alpha:.2f})",
                line=dict(color="rgba(0,0,0,0)", width=0),
                hoverinfo="skip",
                showlegend=False,
            ))

        # Pressure outline
        poly_x = [0, bw, bw, 0, 0]
        poly_y = [slab_bot, slab_bot,
                  slab_bot - q_min * q_scale,
                  slab_bot - q_max * q_scale,
                  slab_bot]
        fig.add_trace(go.Scatter(
            x=poly_x, y=poly_y, mode="lines",
            line=dict(color=PURPLE, width=2),
            hoverinfo="skip",
        ))
    else:
        # Triangular (partial contact)
        contact_len = min(3.0 * res_dist, bw)
        n_strips = 20
        for i in range(n_strips):
            x0 = i * contact_len / n_strips
            x1 = (i + 1) * contact_len / n_strips
            q_left = q_max * (1.0 - x0 / contact_len)
            q_right = q_max * (1.0 - x1 / contact_len)
            frac = i / n_strips
            alpha = 0.30 - 0.18 * frac
            fig.add_trace(go.Scatter(
                x=[x0, x1, x1, x0, x0],
                y=[slab_bot, slab_bot,
                   slab_bot - q_right * q_scale,
                   slab_bot - q_left * q_scale,
                   slab_bot],
                mode="lines", fill="toself",
                fillcolor=f"rgba(124,58,237,{alpha:.2f})",
                line=dict(color="rgba(0,0,0,0)", width=0),
                hoverinfo="skip",
                showlegend=False,
            ))

        poly_x = [0, contact_len, 0, 0]
        poly_y = [slab_bot, slab_bot,
                  slab_bot - q_max * q_scale,
                  slab_bot]
        fig.add_trace(go.Scatter(
            x=poly_x, y=poly_y, mode="lines",
            line=dict(color=PURPLE, width=2),
            hoverinfo="skip",
        ))
        fig.add_annotation(
            x=contact_len, y=slab_bot,
            text=f"Contact = {contact_len:.1f} ft",
            showarrow=False, font=dict(size=9, color=PURPLE),
            yanchor="bottom",
        )

    # --- q_max vertical dimension line (toe side) ---
    q_max_y = slab_bot - q_max * q_scale
    fig.add_shape(type="line", x0=-bw * 0.08, y0=slab_bot,
                  x1=-bw * 0.08, y1=q_max_y,
                  line=dict(color=PURPLE, width=1.5))
    # Leader lines
    fig.add_shape(type="line", x0=-bw * 0.10, y0=slab_bot,
                  x1=-bw * 0.06, y1=slab_bot,
                  line=dict(color=PURPLE, width=1))
    fig.add_shape(type="line", x0=-bw * 0.10, y0=q_max_y,
                  x1=-bw * 0.06, y1=q_max_y,
                  line=dict(color=PURPLE, width=1))
    fig.add_annotation(
        x=-bw * 0.12, y=(slab_bot + q_max_y) / 2,
        text=f"q_max<br>{q_max:.3f}<br>ksf",
        showarrow=False, font=dict(size=9, color=PURPLE),
        xanchor="right", textangle=0,
    )

    # --- q_min vertical dimension line (heel side) ---
    if abs(eccentricity) <= kern:
        q_min_y = slab_bot - q_min * q_scale
        fig.add_shape(type="line", x0=bw + bw * 0.08, y0=slab_bot,
                      x1=bw + bw * 0.08, y1=q_min_y,
                      line=dict(color=PURPLE, width=1.5))
        fig.add_shape(type="line", x0=bw + bw * 0.06, y0=slab_bot,
                      x1=bw + bw * 0.10, y1=slab_bot,
                      line=dict(color=PURPLE, width=1))
        fig.add_shape(type="line", x0=bw + bw * 0.06, y0=q_min_y,
                      x1=bw + bw * 0.10, y1=q_min_y,
                      line=dict(color=PURPLE, width=1))
        fig.add_annotation(
            x=bw + bw * 0.12, y=(slab_bot + q_min_y) / 2,
            text=f"q_min<br>{q_min:.3f}<br>ksf",
            showarrow=False, font=dict(size=9, color=PURPLE),
            xanchor="left", textangle=0,
        )

    # --- Kern zone band (middle B/3) ---
    kern_left = kern
    kern_right = bw - kern
    kern_band_top = slab_bot
    kern_band_bot = slab_bot - max_q_display * q_scale * 0.05
    fig.add_trace(go.Scatter(
        x=[kern_left, kern_right, kern_right, kern_left, kern_left],
        y=[kern_band_top, kern_band_top,
           kern_band_bot, kern_band_bot, kern_band_top],
        mode="lines", fill="toself",
        fillcolor="rgba(22,163,74,0.15)",
        line=dict(color=GREEN, width=1, dash="dot"),
        hoverinfo="skip",
    ))
    fig.add_annotation(
        x=(kern_left + kern_right) / 2, y=kern_band_bot - max_q_display * q_scale * 0.04,
        text=f"Middle B/3 (kern zone)",
        showarrow=False, font=dict(size=8, color=GREEN),
    )

    # --- Kern limit dashed lines ---
    dim_bot = slab_bot - max_q_display * q_scale * 1.05
    fig.add_shape(type="line", x0=kern_left, y0=slab_bot + bt * 0.2,
                  x1=kern_left, y1=dim_bot,
                  line=dict(color=TEXT, width=0.8, dash="dash"))
    fig.add_shape(type="line", x0=kern_right, y0=slab_bot + bt * 0.2,
                  x1=kern_right, y1=dim_bot,
                  line=dict(color=TEXT, width=0.8, dash="dash"))

    # --- Center of base dashed line ---
    center_x = bw / 2.0
    fig.add_shape(type="line", x0=center_x, y0=slab_bot + bt * 0.3,
                  x1=center_x, y1=dim_bot,
                  line=dict(color=TEXT, width=1, dash="dashdot"))
    fig.add_annotation(
        x=center_x, y=slab_bot + bt * 0.4,
        text="B/2", showarrow=False,
        font=dict(size=8, color=TEXT), yanchor="bottom",
    )

    # --- Resultant marker and vertical dashed line ---
    res_marker_y = slab_bot - max_q_display * q_scale * 0.5
    fig.add_shape(type="line", x0=res_dist, y0=slab_bot,
                  x1=res_dist, y1=dim_bot,
                  line=dict(color=ORANGE, width=1.5, dash="dash"))
    fig.add_trace(go.Scatter(
        x=[res_dist], y=[res_marker_y],
        mode="markers",
        marker=dict(symbol="triangle-up", size=14, color=ORANGE,
                    line=dict(color=ORANGE, width=1.5)),
        hoverinfo="skip",
    ))
    fig.add_annotation(
        x=res_dist, y=res_marker_y - max_q_display * q_scale * 0.08,
        text=f"R @ {res_dist:.2f}'",
        showarrow=False, font=dict(size=9, color=ORANGE),
    )

    # --- Eccentricity horizontal dimension ---
    ecc_y = dim_bot - max_q_display * q_scale * 0.08
    fig.add_shape(type="line", x0=center_x, y0=ecc_y,
                  x1=res_dist, y1=ecc_y,
                  line=dict(color=ORANGE, width=1.5))
    # Tick marks
    fig.add_shape(type="line", x0=center_x, y0=ecc_y - max_q_display * q_scale * 0.03,
                  x1=center_x, y1=ecc_y + max_q_display * q_scale * 0.03,
                  line=dict(color=ORANGE, width=1))
    fig.add_shape(type="line", x0=res_dist, y0=ecc_y - max_q_display * q_scale * 0.03,
                  x1=res_dist, y1=ecc_y + max_q_display * q_scale * 0.03,
                  line=dict(color=ORANGE, width=1))
    fig.add_annotation(
        x=(center_x + res_dist) / 2, y=ecc_y - max_q_display * q_scale * 0.06,
        text=f"e = {eccentricity:.3f} ft",
        showarrow=False, font=dict(size=9, color=ORANGE),
    )

    # --- Summary text box ---
    summary_text = (
        f"q_max = {q_max:.3f} ksf<br>"
        f"q_min = {q_min:.3f} ksf<br>"
        f"e = {eccentricity:.3f} ft<br>"
        f"kern = B/6 = {kern:.2f} ft<br>"
        f"Resultant: {res_loc_desc[:30]}"
    )
    fig.add_annotation(
        x=bw * 0.98, y=bt + wh * 0.95,
        text=summary_text,
        showarrow=False,
        font=dict(size=9, color=TEXT),
        align="left",
        bordercolor=GRID,
        borderwidth=1,
        borderpad=6,
        bgcolor="rgba(30,30,30,0.85)",
        xanchor="right",
        yanchor="top",
    )

    _dark_layout(fig, title="Bearing Pressure Distribution", height=450)
    fig.update_xaxes(
        visible=False,
        scaleanchor="y",
        range=[-bw * 0.25, bw * 1.25],
    )
    fig.update_yaxes(
        visible=False,
        range=[ecc_y - max_q_display * q_scale * 0.15,
               bt + wh + (bt + wh) * 0.1],
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# 10.  STABILITY FORCE DIAGRAM
# ══════════════════════════════════════════════════════════════════════════════

def draw_stability_force_diagram(session_state, checks):
    """
    Full cross-section with filled concrete wall, earth and hydrostatic
    triangular pressure distributions, self-weight arrows at centroids,
    bearing reaction arrows, moment arm dimension lines, soil fill on
    the heel side, and a comprehensive summary info box.
    """
    s = session_state
    wh = s["wallHeight"]
    st_w = s["stemThick"]
    bw = s["baseWidth"]
    bt = s["baseThick"]
    toe = s["toeLength"]
    water = min(s["diffHead"], wh)
    K0 = s["k0"]
    gamma_s = s["soilUnitWt"] / 1000.0  # pcf -> kcf

    stab = checks["stability"]
    forces = stab["forces"]
    Pw = forces["Pw"]
    Pe = forces["Pe"]
    W = forces["W"]
    W_stem = forces["W_stem"]
    W_slab = forces["W_slab"]
    Mo = forces["Mo"]
    Mr = forces["Mr"]
    res_dist = stab["resultant_distance"]
    eccentricity = stab["eccentricity"]
    fos_sliding = stab["fos_sliding"]
    fos_overturning = stab["fos_overturning"]

    stem_face_x = toe + st_w
    heel_len = bw - toe - st_w
    top_y = bt + wh
    bot_y = bt

    fig = go.Figure()

    # --- Soil fill on heel side (hatched appearance via semi-transparent fill) ---
    fig.add_trace(go.Scatter(
        x=[stem_face_x, bw, bw, stem_face_x, stem_face_x],
        y=[bt, bt, bt + wh * 0.05, bt + wh * 0.05, bt],
        mode="lines", fill="toself",
        fillcolor="rgba(139,105,20,0.12)",
        line=dict(color="rgba(0,0,0,0)", width=0),
        hoverinfo="skip",
    ))
    # Soil hatch lines (diagonal pattern simulation)
    n_hatch = int(heel_len / (wh * 0.06)) + 1
    for i in range(n_hatch + 1):
        hx = stem_face_x + i * heel_len / max(n_hatch, 1)
        if hx <= bw:
            fig.add_shape(
                type="line",
                x0=hx, y0=bt,
                x1=min(hx + wh * 0.04, bw), y1=bt + wh * 0.04,
                line=dict(color="rgba(139,105,20,0.25)", width=0.8),
            )

    # --- Filled concrete wall cross-section ---
    # Base slab (filled light gray concrete)
    fig.add_trace(go.Scatter(
        x=[0, bw, bw, 0, 0],
        y=[0, 0, bt, bt, 0],
        mode="lines", fill="toself",
        fillcolor="rgba(180,180,180,0.25)",
        line=dict(color=CONCRETE, width=2),
        hoverinfo="skip",
    ))
    # Stem (filled light gray concrete)
    fig.add_trace(go.Scatter(
        x=[toe, toe + st_w, toe + st_w, toe, toe],
        y=[bt, bt, top_y, top_y, bt],
        mode="lines", fill="toself",
        fillcolor="rgba(180,180,180,0.25)",
        line=dict(color=CONCRETE, width=2),
        hoverinfo="skip",
    ))

    # --- Earth pressure: triangular distribution on RIGHT side of stem ---
    H = wh
    p_earth_base = K0 * gamma_s * H  # ksf at base of stem
    p_scale = max(bw * 0.30, 2.0) / max(p_earth_base, 0.001)

    # Filled triangular polygon
    ep_poly_x = [stem_face_x, stem_face_x + p_earth_base * p_scale, stem_face_x]
    ep_poly_y = [top_y, bot_y, bot_y]
    fig.add_trace(go.Scatter(
        x=ep_poly_x, y=ep_poly_y, mode="lines", fill="toself",
        fillcolor="rgba(139,105,20,0.18)",
        line=dict(color=EARTH, width=1.5),
        hoverinfo="skip",
    ))

    # Small horizontal arrows along the pressure diagram
    n_arrows = 5
    for i in range(1, n_arrows + 1):
        frac = i / n_arrows
        y_i = top_y - frac * H
        p_i = K0 * gamma_s * frac * H
        if p_i > 0.001:
            fig.add_annotation(
                x=stem_face_x, y=y_i,
                ax=stem_face_x + p_i * p_scale, ay=y_i,
                xref="x", yref="y", axref="x", ayref="y",
                showarrow=True, arrowhead=3, arrowsize=0.8, arrowwidth=1.2,
                arrowcolor=EARTH, text="", standoff=0,
            )

    # Resultant arrow at H/3
    pe_y = bot_y + H / 3.0
    pe_arrow_x = stem_face_x + p_earth_base * p_scale * 0.6
    fig.add_annotation(
        x=stem_face_x, y=pe_y,
        ax=pe_arrow_x, ay=pe_y,
        xref="x", yref="y", axref="x", ayref="y",
        showarrow=True, arrowhead=3, arrowsize=1.4, arrowwidth=2.5,
        arrowcolor=EARTH,
        text=f"P_e = {Pe:.2f} k/ft",
        font=dict(size=10, color=EARTH),
        xanchor="left",
    )

    # --- Hydrostatic pressure: triangular distribution on LEFT side of stem ---
    if Pw > 0.001 and water > 0:
        p_water_base = GAMMA_W * water
        pw_scale = max(bw * 0.30, 2.0) / max(p_water_base, 0.001)
        ws_y = bt + water

        # Filled triangular polygon (LEFT side, arrows point RIGHT)
        hw_poly_x = [toe, toe - p_water_base * pw_scale, toe]
        hw_poly_y = [ws_y, bot_y, bot_y]
        fig.add_trace(go.Scatter(
            x=hw_poly_x, y=hw_poly_y, mode="lines", fill="toself",
            fillcolor="rgba(59,130,246,0.15)",
            line=dict(color=HYDRO, width=1.5),
            hoverinfo="skip",
        ))

        # Small horizontal arrows pointing RIGHT
        for i in range(1, n_arrows + 1):
            frac = i / n_arrows
            y_i = ws_y - frac * water
            p_i = GAMMA_W * frac * water
            if p_i > 0.001:
                fig.add_annotation(
                    x=toe, y=y_i,
                    ax=toe - p_i * pw_scale, ay=y_i,
                    xref="x", yref="y", axref="x", ayref="y",
                    showarrow=True, arrowhead=3, arrowsize=0.8, arrowwidth=1.2,
                    arrowcolor=HYDRO, text="", standoff=0,
                )

        # Resultant arrow at H_water/3
        pw_y = bot_y + water / 3.0
        pw_arrow_x = toe - p_water_base * pw_scale * 0.6
        fig.add_annotation(
            x=toe, y=pw_y,
            ax=pw_arrow_x, ay=pw_y,
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=3, arrowsize=1.4, arrowwidth=2.5,
            arrowcolor=HYDRO,
            text=f"P_w = {Pw:.2f} k/ft",
            font=dict(size=10, color=HYDRO),
            xanchor="right",
        )

    # --- Self-weight arrows at centroids ---
    # Stem self-weight (downward at centroid of stem)
    stem_cx = toe + st_w / 2.0
    stem_cy = bt + wh / 2.0
    arrow_len = wh * 0.22
    fig.add_annotation(
        x=stem_cx, y=stem_cy - arrow_len / 2,
        ax=stem_cx, ay=stem_cy + arrow_len / 2,
        xref="x", yref="y", axref="x", ayref="y",
        showarrow=True, arrowhead=3, arrowsize=1.2, arrowwidth=2.5,
        arrowcolor=GREEN,
        text=f"W_stem = {W_stem:.2f} k/ft",
        font=dict(size=9, color=GREEN),
    )

    # Slab self-weight (downward at centroid of slab)
    slab_cx = bw / 2.0
    slab_cy = bt / 2.0
    slab_arrow_len = max(bt * 0.8, wh * 0.06)
    fig.add_annotation(
        x=slab_cx, y=slab_cy - slab_arrow_len / 2,
        ax=slab_cx, ay=slab_cy + slab_arrow_len / 2,
        xref="x", yref="y", axref="x", ayref="y",
        showarrow=True, arrowhead=3, arrowsize=1.2, arrowwidth=2.5,
        arrowcolor=GREEN,
        text=f"W_slab = {W_slab:.2f} k/ft",
        font=dict(size=9, color=GREEN),
    )

    # --- Bearing reaction: distributed upward arrows along the base ---
    n_react = max(int(bw / 0.8), 5)
    react_len = wh * 0.08
    for i in range(n_react + 1):
        rx = i * bw / n_react
        fig.add_annotation(
            x=rx, y=0,
            ax=rx, ay=-react_len,
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=3, arrowsize=0.7, arrowwidth=1.5,
            arrowcolor=PURPLE, text="", standoff=0,
        )
    # Label for total reaction
    fig.add_annotation(
        x=bw / 2, y=-react_len - wh * 0.02,
        text=f"R = {W:.2f} k/ft",
        showarrow=False, font=dict(size=10, color=PURPLE),
        yanchor="top",
    )

    # --- Moment arm dimension lines ---
    # Earth pressure arm: H/3 from base of slab
    arm_pe_y = wh / 3.0 + bt
    dim_x_left = -bw * 0.14
    fig.add_shape(type="line", x0=dim_x_left, y0=0,
                  x1=dim_x_left, y1=arm_pe_y,
                  line=dict(color=EARTH, width=1, dash="dot"))
    # Tick marks
    fig.add_shape(type="line", x0=dim_x_left - bw * 0.02, y0=0,
                  x1=dim_x_left + bw * 0.02, y1=0,
                  line=dict(color=EARTH, width=1))
    fig.add_shape(type="line", x0=dim_x_left - bw * 0.02, y0=arm_pe_y,
                  x1=dim_x_left + bw * 0.02, y1=arm_pe_y,
                  line=dict(color=EARTH, width=1))
    fig.add_annotation(
        x=dim_x_left - bw * 0.04, y=arm_pe_y / 2,
        text=f"{arm_pe_y:.1f}'",
        showarrow=False, font=dict(size=8, color=EARTH),
        textangle=-90,
    )

    # Hydrostatic arm (if water present)
    if Pw > 0.001 and water > 0:
        arm_pw_y = water / 3.0 + bt
        dim_x_left2 = -bw * 0.22
        fig.add_shape(type="line", x0=dim_x_left2, y0=0,
                      x1=dim_x_left2, y1=arm_pw_y,
                      line=dict(color=HYDRO, width=1, dash="dot"))
        fig.add_shape(type="line", x0=dim_x_left2 - bw * 0.02, y0=0,
                      x1=dim_x_left2 + bw * 0.02, y1=0,
                      line=dict(color=HYDRO, width=1))
        fig.add_shape(type="line", x0=dim_x_left2 - bw * 0.02, y0=arm_pw_y,
                      x1=dim_x_left2 + bw * 0.02, y1=arm_pw_y,
                      line=dict(color=HYDRO, width=1))
        fig.add_annotation(
            x=dim_x_left2 - bw * 0.04, y=arm_pw_y / 2,
            text=f"{arm_pw_y:.1f}'",
            showarrow=False, font=dict(size=8, color=HYDRO),
            textangle=-90,
        )

    # Stem weight arm from toe
    stem_arm_x = toe + st_w / 2.0
    dim_y_bot = -react_len - wh * 0.09
    fig.add_shape(type="line", x0=0, y0=dim_y_bot,
                  x1=stem_arm_x, y1=dim_y_bot,
                  line=dict(color=GREEN, width=1, dash="dot"))
    fig.add_shape(type="line", x0=0, y0=dim_y_bot - wh * 0.015,
                  x1=0, y1=dim_y_bot + wh * 0.015,
                  line=dict(color=GREEN, width=1))
    fig.add_shape(type="line", x0=stem_arm_x, y0=dim_y_bot - wh * 0.015,
                  x1=stem_arm_x, y1=dim_y_bot + wh * 0.015,
                  line=dict(color=GREEN, width=1))
    fig.add_annotation(
        x=stem_arm_x / 2, y=dim_y_bot - wh * 0.03,
        text=f"{stem_arm_x:.1f}'",
        showarrow=False, font=dict(size=8, color=GREEN),
    )

    # Resultant distance from toe
    dim_y_res = dim_y_bot - wh * 0.07
    fig.add_shape(type="line", x0=0, y0=dim_y_res,
                  x1=res_dist, y1=dim_y_res,
                  line=dict(color=PURPLE, width=1.5, dash="dot"))
    fig.add_shape(type="line", x0=0, y0=dim_y_res - wh * 0.015,
                  x1=0, y1=dim_y_res + wh * 0.015,
                  line=dict(color=PURPLE, width=1))
    fig.add_shape(type="line", x0=res_dist, y0=dim_y_res - wh * 0.015,
                  x1=res_dist, y1=dim_y_res + wh * 0.015,
                  line=dict(color=PURPLE, width=1))
    fig.add_annotation(
        x=res_dist / 2, y=dim_y_res - wh * 0.03,
        text=f"x_R = {res_dist:.2f}'",
        showarrow=False, font=dict(size=9, color=PURPLE),
    )

    # --- Summary info box ---
    fos_ot_text = f"{fos_overturning:.2f}" if fos_overturning < 1e6 else "INF"
    fos_sl_text = f"{fos_sliding:.2f}" if fos_sliding < 1e6 else "INF"
    summary_text = (
        f"FS_sliding = {fos_sl_text}<br>"
        f"FS_overturning = {fos_ot_text}<br>"
        f"M_r = {Mr:.2f} k-ft/ft<br>"
        f"M_o = {Mo:.2f} k-ft/ft<br>"
        f"e = {eccentricity:.3f} ft"
    )
    fig.add_annotation(
        x=bw * 1.15, y=top_y * 0.95,
        text=summary_text,
        showarrow=False,
        font=dict(size=9, color=TEXT),
        align="left",
        bordercolor=GRID,
        borderwidth=1,
        borderpad=6,
        bgcolor="rgba(30,30,30,0.85)",
        xanchor="left",
        yanchor="top",
    )

    _dark_layout(fig, title="Stability Force Diagram", height=450)
    # Wider padding to accommodate dimension lines and summary box
    total_h = bt + wh
    span = max(bw, total_h)
    pad = span * 0.30
    fig.update_xaxes(
        visible=False,
        scaleanchor="y",
        range=[-pad, bw + pad * 1.5],
    )
    fig.update_yaxes(
        visible=False,
        range=[dim_y_res - wh * 0.08, top_y + pad * 0.4],
    )
    return fig
