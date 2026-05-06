"""
AutoFW — ANA Water Structures (Streamlit)
Run:  streamlit run app/streamlit_app.py
"""

import sys, os, math
import streamlit as st
import plotly.graph_objects as go
import numpy as np

# ── Make sibling modules importable when run from project root ──
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _APP_DIR)
_LOGO = os.path.join(_APP_DIR, "assets", "logo.png")

from generator import RetainingWallGenerator
from design_checks import run_all_checks, REBAR_DB, DEFAULT_REBAR
from report_generator import generate_report
from html_report_generator import generate_html_report, generate_pdf_report
from design_optimizer import optimize_wall, UnitCosts as OptUnitCosts
from quantity_takeoff import compute_full_boq, BOQUnitCosts
from rebar_diagrams import generate_rebar_schedule
from diagrams import (draw_wall_section, draw_earth_pressure_diagram,
                       draw_hydrostatic_diagram, draw_combined_load_diagram,
                       draw_stem_shear_diagram, draw_stem_moment_diagram,
                       draw_base_shear_diagram, draw_base_moment_diagram,
                       draw_bearing_pressure_diagram, draw_stability_force_diagram)

# ══════════════════════════════════════════════════════════════════
# PAGE CONFIG
# ══════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="AutoFW — ANA Water Structures",
    page_icon=_LOGO,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Arcadis branding + custom styling
st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; padding-bottom: 1rem; }
    [data-testid="stSidebar"] { min-width: 280px; max-width: 320px; }
    [data-testid="stMetricValue"] { font-size: 28px; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }

    /* Arcadis branding */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #FFF3E8 0%, #FFE8D0 100%);
    }
    [data-testid="stSidebar"] * {
        color: #1E1E1E !important;
    }
    [data-testid="stSidebar"] .stMarkdown h3 {
        color: #E3610F !important;
    }
    .stButton > button[kind="primary"] {
        background-color: #E3610F;
        border-color: #E3610F;
    }
    .stButton > button[kind="primary"]:hover {
        background-color: #C85310;
        border-color: #C85310;
    }
    .stProgress > div > div > div { background-color: #E3610F; }
    h1, h2, h3 { color: #E3610F !important; }
    [data-testid="stMetricDelta"] svg { display: none; }
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
# SESSION STATE DEFAULTS
# ══════════════════════════════════════════════════════════════════

DEFAULTS = {
    # Project
    "proj_name": "Retaining Wall Project",
    "proj_designed_by": "",
    "proj_checked_by": "",
    "proj_checked_date": "",
    "proj_reviewed_by": "",
    "proj_reviewed_date": "",
    "proj_client": "",
    "proj_location": "",
    # Structure type
    "struct_type": "Cantilever Wall",
    # Geometry
    "wallHeight": 15.0, "stemThick": 1.5, "baseWidth": 10.0,
    "baseThick": 2.0, "keyDepth": 1.0, "keyWidth": 1.5,
    "toeLength": 3.0, "heelLength": 5.5, "meshSize": 1.0, "runLength": 5.0,
    # Geotechnical
    "bearingCap": 3.0, "ka": 0.33, "k0": 0.5, "kp": 3.0,
    "soilUnitWt": 118.0, "gwLevel": 4.0, "frictionAngle": 30.0, "cohesion": 0.0,
    # Hydraulic
    "floodElev": 12.5, "tailwater": 1.6, "diffHead": 10.8,
    "waveHeight": 2.0, "wavePeriod": 4.0, "surgeDuration": 12.0,
    # Seismic (EM 1110-2-2100 Sec. 3-6)
    "pga": 0.20, "siteClass": "D",
    # Additional loads (EM 1110-2-2502 / ASCE 7)
    "siltDepth": 0.0, "siltUnitWt": 85.0, "k0Silt": 0.5,
    "surchargeLive": 0.0, "debrisImpact": 0.0,
    "windSpeed": 0.0, "windExposure": "C",
    "deltaT": 0.0,
    # ASCE 7 environmental loads
    "snowGround": 0.0, "snowCe": 1.0, "snowCt": 1.0, "snowIs": 1.0,
    "rainDepth": 0.0, "iceThickness": 0.0,
    # Code
    "designCode": "USACE EM 1110-2-2104", "loadCode": "ASCE 7-22",
    "concreteCode": "ACI 350-20", "fc": 4000.0, "fy": 60.0,
    "exposure": "Normal",
    # Support
    "support_type": "Fixed",
    "support_direction": "Y",
    "support_subgrade": 100.0,
    # STAAD file creation
    "staad_save_folder": "",
    "staad_file_name": "FloodWall",
    # Workflow
    "stage": 0,
    "generated": None,
    "analysis_done": False,
    "stress_results": None,
    "staad_connected": False,
    "staad_info": None,
    # Optimization & BOQ
    "optimization_result": None,
    "use_optimized": False,
    "boq_result": None,
}

for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ══════════════════════════════════════════════════════════════════
# HELPER: CLIENT-SIDE MESH (for preview — no STAAD needed)
# ══════════════════════════════════════════════════════════════════

def compute_preview_mesh():
    """Compute nodes/elements for the 3D mesh preview (client-side only)."""
    g = st.session_state
    ms = max(0.25, g["meshSize"])
    L = max(ms, g["runLength"])
    bw = g["baseWidth"]
    wh = g["wallHeight"]
    toe = g["toeLength"]

    nx = max(2, round(bw / ms) + 1)
    nz = max(2, round(L / ms) + 1)
    ny = max(2, round(wh / ms) + 1)
    dx = bw / (nx - 1)
    dz = L / (nz - 1)
    dy = wh / (ny - 1)
    stem_ix = min(round(toe / dx), nx - 1)

    nodes = []
    nid = 0
    base_map = {}
    for ix in range(nx):
        for iz in range(nz):
            nodes.append((round(ix * dx, 4), 0.0, round(iz * dz, 4), "base"))
            base_map[(ix, iz)] = nid
            nid += 1

    stem_map = {}
    for iz in range(nz):
        stem_map[(0, iz)] = base_map[(stem_ix, iz)]
    for iy in range(1, ny):
        for iz in range(nz):
            nodes.append((round(stem_ix * dx, 4), round(iy * dy, 4), round(iz * dz, 4), "stem"))
            stem_map[(iy, iz)] = nid
            nid += 1

    base_quads = []
    for ix in range(nx - 1):
        for iz in range(nz - 1):
            base_quads.append((base_map[(ix, iz)], base_map[(ix+1, iz)], base_map[(ix+1, iz+1)], base_map[(ix, iz+1)]))

    stem_quads = []
    for iy in range(ny - 1):
        for iz in range(nz - 1):
            stem_quads.append((stem_map[(iy, iz)], stem_map[(iy+1, iz)], stem_map[(iy+1, iz+1)], stem_map[(iy, iz+1)]))

    return nodes, base_quads, stem_quads, nx, ny, nz, L


# ══════════════════════════════════════════════════════════════════
# HELPER: PLOTLY CROSS-SECTION
# ══════════════════════════════════════════════════════════════════

def draw_cross_section():
    """Draw improved 2D cross-section with dimensions, soil, water, and annotations."""
    g = st.session_state
    wh = g["wallHeight"]
    bw = g["baseWidth"]
    bt = g["baseThick"]
    toe = g["toeLength"]
    st_thick = g["stemThick"]
    kd = g["keyDepth"]
    kw = g["keyWidth"]
    water = min(g["diffHead"], wh)

    fig = go.Figure()

    # ── Concrete fills (as traces for better rendering) ──
    # Base slab
    fig.add_trace(go.Scatter(
        x=[0, bw, bw, 0, 0], y=[-bt, -bt, 0, 0, -bt],
        fill="toself", fillcolor="rgba(227,97,15,0.2)",
        line=dict(color="#E3610F", width=2), mode="lines",
        name="Base Slab", hoverinfo="skip", showlegend=False,
    ))

    # Stem wall
    fig.add_trace(go.Scatter(
        x=[toe, toe+st_thick, toe+st_thick, toe, toe],
        y=[0, 0, wh, wh, 0],
        fill="toself", fillcolor="rgba(227,97,15,0.2)",
        line=dict(color="#E3610F", width=2), mode="lines",
        name="Stem", hoverinfo="skip", showlegend=False,
    ))

    # Key (if any)
    if kd > 0 and kw > 0:
        kx0 = toe + (st_thick - kw) / 2
        fig.add_trace(go.Scatter(
            x=[kx0, kx0+kw, kx0+kw, kx0, kx0],
            y=[-bt, -bt, -bt-kd, -bt-kd, -bt],
            fill="toself", fillcolor="rgba(227,97,15,0.2)",
            line=dict(color="#E3610F", width=1.5), mode="lines",
            hoverinfo="skip", showlegend=False,
        ))

    # ── Soil fill (heel side — behind wall) ──
    soil_top = wh * 0.7  # soil level on heel side
    fig.add_trace(go.Scatter(
        x=[toe+st_thick, bw+1, bw+1, toe+st_thick, toe+st_thick],
        y=[0, 0, soil_top, soil_top, 0],
        fill="toself", fillcolor="rgba(139,105,20,0.08)",
        line=dict(color="#8B6914", width=0), mode="lines",
        hoverinfo="skip", showlegend=False,
    ))
    # Soil hatch lines
    for yh in np.arange(0, soil_top, max(soil_top/8, 0.5)):
        fig.add_shape(type="line", x0=toe+st_thick, y0=yh, x1=bw+0.5, y1=yh,
                      line=dict(color="rgba(139,105,20,0.15)", width=0.5))

    # Ground line
    fig.add_shape(type="line", x0=-2, y0=0, x1=bw+2, y1=0,
                  line=dict(color="#8B6914", width=1.5, dash="dashdot"))
    fig.add_annotation(x=bw+1.5, y=0, text="GL", showarrow=False,
                       font=dict(size=9, color="#8B6914"), yshift=10)

    # ── Water (left/wet side) ──
    if water > 0:
        fig.add_trace(go.Scatter(
            x=[-1.5, toe, toe, -1.5, -1.5],
            y=[0, 0, water, water, 0],
            fill="toself", fillcolor="rgba(59,130,246,0.08)",
            line=dict(color="#3B82F6", width=0), mode="lines",
            hoverinfo="skip", showlegend=False,
        ))
        # Water surface line
        fig.add_shape(type="line", x0=-2, y0=water, x1=toe+0.5, y1=water,
                      line=dict(color="#3B82F6", width=1.5, dash="dash"))
        fig.add_annotation(x=-2, y=water, text=f"WL {water:.1f}'",
                           showarrow=False, font=dict(size=9, color="#3B82F6"),
                           xanchor="right", xshift=-5)

    # ── Dimension lines ──
    dim_y = -bt - kd - 1.5
    # Base width
    fig.add_shape(type="line", x0=0, y0=dim_y, x1=bw, y1=dim_y,
                  line=dict(color="#666", width=1))
    fig.add_shape(type="line", x0=0, y0=dim_y-0.3, x1=0, y1=dim_y+0.3,
                  line=dict(color="#666", width=1))
    fig.add_shape(type="line", x0=bw, y0=dim_y-0.3, x1=bw, y1=dim_y+0.3,
                  line=dict(color="#666", width=1))
    fig.add_annotation(x=bw/2, y=dim_y, text=f"{bw:.1f} ft", showarrow=False,
                       font=dict(size=10, color="#666"), yshift=-12)

    # Toe dimension
    fig.add_annotation(x=toe/2, y=-bt-0.5, text=f"Toe {toe:.1f}'",
                       showarrow=False, font=dict(size=8, color="#999"))
    # Heel dimension
    heel = bw - toe - st_thick
    if heel > 0:
        fig.add_annotation(x=toe+st_thick+heel/2, y=-bt-0.5, text=f"Heel {heel:.1f}'",
                           showarrow=False, font=dict(size=8, color="#999"))

    # Wall height (right side)
    dim_x = bw + 1.5
    fig.add_shape(type="line", x0=dim_x, y0=0, x1=dim_x, y1=wh,
                  line=dict(color="#666", width=1))
    fig.add_shape(type="line", x0=dim_x-0.3, y0=0, x1=dim_x+0.3, y1=0,
                  line=dict(color="#666", width=1))
    fig.add_shape(type="line", x0=dim_x-0.3, y0=wh, x1=dim_x+0.3, y1=wh,
                  line=dict(color="#666", width=1))
    fig.add_annotation(x=dim_x, y=wh/2, text=f"{wh:.1f} ft", showarrow=False,
                       font=dict(size=10, color="#666"), textangle=-90, xshift=12)

    # Stem thickness
    fig.add_annotation(x=toe+st_thick/2, y=wh+0.5, text=f"{st_thick:.2f}' thick",
                       showarrow=False, font=dict(size=8, color="#E3610F"))
    # Base thickness
    fig.add_annotation(x=bw/2, y=-bt/2, text=f"{bt:.2f}' thick",
                       showarrow=False, font=dict(size=8, color="#E3610F"))

    # ── Labels ──
    fig.add_annotation(x=toe+st_thick/2, y=wh/2, text="STEM\nWALL",
                       showarrow=False, font=dict(size=10, color="#E3610F", family="Arial Black"),
                       textangle=-90)
    fig.add_annotation(x=(toe+st_thick+bw)/2, y=soil_top*0.5, text="SOIL",
                       showarrow=False, font=dict(size=10, color="#8B6914"))
    if water > 0:
        fig.add_annotation(x=toe/2-0.5, y=water*0.4, text="WET\nSIDE",
                           showarrow=False, font=dict(size=9, color="#3B82F6"))

    pad = max(wh, bw) * 0.15
    fig.update_layout(
        xaxis=dict(visible=False, scaleanchor="y", range=[-3, bw + 3]),
        yaxis=dict(visible=False, range=[-bt - kd - 3, wh + 1.5]),
        height=450, margin=dict(l=5, r=5, t=5, b=5),
        plot_bgcolor="#FAFAFA", paper_bgcolor="#FAFAFA",
    )
    return fig


# ══════════════════════════════════════════════════════════════════
# HELPER: PLOTLY 3D MESH PREVIEW
# ══════════════════════════════════════════════════════════════════

def draw_3d_mesh():
    """Draw 3D isometric mesh with Plotly."""
    nodes, base_quads, stem_quads, nx, ny, nz, L = compute_preview_mesh()

    fig = go.Figure()

    def add_quads(quads, color, name):
        for q in quads:
            xs = [nodes[q[i]][0] for i in range(4)] + [nodes[q[0]][0]]
            ys = [nodes[q[i]][2] for i in range(4)] + [nodes[q[0]][2]]
            zs = [nodes[q[i]][1] for i in range(4)] + [nodes[q[0]][1]]
            fig.add_trace(go.Scatter3d(
                x=xs, y=ys, z=zs, mode="lines",
                line=dict(color=color, width=2),
                showlegend=False, hoverinfo="skip",
            ))

    add_quads(base_quads, "#E3610F", "Base")
    add_quads(stem_quads, "#EFAF86", "Stem")

    # Nodes
    base_nodes = [(n[0], n[2], n[1]) for n in nodes if n[3] == "base"]
    stem_only = [(n[0], n[2], n[1]) for n in nodes if n[3] == "stem"]

    if base_nodes:
        bx, by, bz = zip(*base_nodes)
        fig.add_trace(go.Scatter3d(x=bx, y=by, z=bz, mode="markers",
                                   marker=dict(size=2.5, color="#E3610F"),
                                   name="Base Nodes", hoverinfo="skip"))
    if stem_only:
        sx, sy, sz = zip(*stem_only)
        fig.add_trace(go.Scatter3d(x=sx, y=sy, z=sz, mode="markers",
                                   marker=dict(size=2.5, color="#EFAF86"),
                                   name="Stem Nodes", hoverinfo="skip"))

    # Water plane
    water = min(st.session_state["diffHead"], st.session_state["wallHeight"])
    if water > 0:
        fig.add_trace(go.Mesh3d(
            x=[0, 0, 0, 0], y=[0, L, L, 0], z=[0, 0, water, water],
            i=[0], j=[1], k=[2],
            color="rgba(59,130,246,0.1)", flatshading=True,
            showlegend=False, hoverinfo="skip",
        ))

    g = st.session_state
    fig.update_layout(
        scene=dict(
            xaxis_title="X (ft)", yaxis_title="Z (ft)", zaxis_title="Y (ft)",
            aspectmode="data",
            xaxis=dict(backgroundcolor="#1E1E1E", gridcolor="#333", color="#aaa"),
            yaxis=dict(backgroundcolor="#1E1E1E", gridcolor="#333", color="#aaa"),
            zaxis=dict(backgroundcolor="#1E1E1E", gridcolor="#333", color="#aaa"),
            bgcolor="#1E1E1E",
        ),
        height=450, margin=dict(l=0, r=0, t=30, b=0),
        paper_bgcolor="#1E1E1E",
        font=dict(color="#aaa"),
        legend=dict(font=dict(color="#aaa"), bgcolor="rgba(0,0,0,0)"),
        title=dict(
            text=f"{len(nodes)} Nodes | {len(base_quads)+len(stem_quads)} Plates | Mesh: {g['meshSize']} ft | Run: {L} ft",
            font=dict(size=11, color="#888"), x=0.01, y=0.98,
        ),
    )
    return fig




# ══════════════════════════════════════════════════════════════════
# HELPER: STAAD CONNECTION
# ══════════════════════════════════════════════════════════════════

@st.cache_resource
def get_generator():
    return RetainingWallGenerator()


def try_connect():
    gen = get_generator()
    info = gen.check_connection()
    st.session_state["staad_connected"] = info.get("connected", False)
    st.session_state["staad_info"] = info


# ══════════════════════════════════════════════════════════════════
# SIDEBAR
# ══════════════════════════════════════════════════════════════════

with st.sidebar:
    st.image(_LOGO, width=200)
    st.markdown("### AutoFW")
    st.caption("ANA Water Structures")
    st.caption("AUTOMATED FLOOD WALL DESIGN")
    st.divider()

    # Project info box
    st.markdown(f"""
    <div style="background:#FFFFFF; padding:10px 14px; border-radius:8px; border-left:3px solid #E3610F; margin-bottom:16px; box-shadow: 0 1px 3px rgba(0,0,0,0.1);">
        <div style="font-size:10px; color:#E3610F; letter-spacing:1px; font-weight:600;">PROJECT</div>
        <div style="font-size:13px; font-weight:600; color:#1E1E1E; margin-top:2px;">{st.session_state['proj_name'] or 'Untitled'}</div>
        <div style="font-size:10px; color:#666; margin-top:2px;">{st.session_state['proj_location'] or ''}</div>
    </div>
    """, unsafe_allow_html=True)

    # Stage navigation
    st.markdown("**Workflow**")
    stage_names = ["1 \u2014 Input", "2 \u2014 Generate", "3 \u2014 Extract", "4 \u2014 Results"]
    for i, name in enumerate(stage_names):
        if st.button(name, key=f"nav_{i}", width="stretch",
                     type="primary" if st.session_state["stage"] == i else "secondary"):
            st.session_state["stage"] = i
            st.rerun()

    st.divider()

    # STAAD Connection
    st.markdown("**STAAD.Pro Connection**")

    with st.expander("Open New STAAD File", expanded=not st.session_state["staad_connected"]):
        st.text_input(
            "Save Folder",
            placeholder="C:\\Projects\\MyWall",
            key="staad_save_folder",
        )
        st.text_input(
            "File Name",
            placeholder="FloodWall",
            key="staad_file_name",
        )

        if st.button("Open STAAD.Pro & New File", width="stretch", type="primary"):
            folder = st.session_state["staad_save_folder"].strip()
            fname = st.session_state["staad_file_name"].strip() or "FloodWall"
            if not folder:
                st.error("Enter a save folder path.")
            else:
                try:
                    gen = get_generator()
                    result = gen.create_and_open_new_file(folder, fname)
                    with st.spinner(f"Opening STAAD.Pro with `{fname}`..."):
                        info = gen.wait_and_connect(max_wait_sec=30)
                    st.session_state["staad_connected"] = info.get("connected", False)
                    st.session_state["staad_info"] = info
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")

    if st.button("Refresh Connection", width="stretch"):
        try_connect()

    if st.session_state["staad_connected"]:
        st.success("Connected", icon="\u2705")
        info = st.session_state["staad_info"]
        st.caption(f"{info.get('file', '')}")
        st.caption(f"{info.get('lengthUnit', '')}, {info.get('forceUnit', '')}")
    else:
        st.error("Disconnected", icon="\u274C")
        info = st.session_state.get("staad_info")
        if info and info.get("error"):
            st.caption(f"Error: {info['error']}")
        else:
            st.caption("Open a model in STAAD.Pro, then click Refresh.")

    st.divider()
    st.caption("AutoFW | ANA Water Structures | Arcadis")


# ══════════════════════════════════════════════════════════════════
# HELPER: BUILD SUPPORT CONFIG DICT
# ══════════════════════════════════════════════════════════════════

def _build_support_config():
    """Convert UI support selections into the dict expected by generator."""
    s = st.session_state
    sup_type_raw = s["support_type"]
    if sup_type_raw == "Fixed":
        return {"type": "fixed"}
    elif sup_type_raw == "Pinned":
        return {"type": "pinned"}
    elif sup_type_raw == "Foundation - Plate Mat":
        dir_map = {"X": 1, "Y": 2, "Z": 3}
        return {
            "type": "plate_mat",
            "direction": dir_map[s["support_direction"]],
            "subgrade": s["support_subgrade"],
        }
    return {"type": "fixed"}


# ══════════════════════════════════════════════════════════════════
# STAGE 0: INPUT
# ══════════════════════════════════════════════════════════════════

if st.session_state["stage"] == 0:
    col_title, col_btn = st.columns([3, 1])
    with col_title:
        st.header("Parametric Input")
        st.caption("Define wall geometry, geotechnical data, and loading parameters")
    with col_btn:
        st.write("")  # spacer
        generate_clicked = st.button(
            "Generate in STAAD \u2192",
            type="primary",
            disabled=not st.session_state["staad_connected"],
            width="stretch",
        )

    if not st.session_state["staad_connected"]:
        st.warning("STAAD.Pro is not connected. Open a model and click **Refresh Connection** in the sidebar.")

    # ── Project Info ──
    with st.expander("\U0001F4C4 Project Information", expanded=False):
        c1, c2 = st.columns(2)
        st.session_state["proj_name"] = c1.text_input("Project Name", st.session_state["proj_name"])
        st.session_state["proj_client"] = c2.text_input("Client", st.session_state["proj_client"])

        c3, c4 = st.columns(2)
        st.session_state["proj_location"] = c3.text_input("Location", st.session_state["proj_location"])

        st.markdown("---")
        r1, r2, r3 = st.columns(3)
        st.session_state["proj_designed_by"] = r1.text_input("Designed by", st.session_state["proj_designed_by"])
        st.session_state["proj_checked_by"] = r2.text_input("Checked by", st.session_state["proj_checked_by"])
        st.session_state["proj_checked_date"] = r2.text_input("Checked Date", st.session_state["proj_checked_date"], placeholder="MM-DD-YYYY")
        st.session_state["proj_reviewed_by"] = r3.text_input("Reviewed by", st.session_state["proj_reviewed_by"])
        st.session_state["proj_reviewed_date"] = r3.text_input("Reviewed Date", st.session_state["proj_reviewed_date"], placeholder="MM-DD-YYYY")

    # ── Structure Type ──
    struct_options = ["Cantilever Wall", "Gravity Wall", "Counterfort Wall", "L-Shaped Wall", "Monolith / Buttress"]
    st.session_state["struct_type"] = st.radio(
        "\u229E **Structure Type**", struct_options,
        index=struct_options.index(st.session_state["struct_type"]),
        horizontal=True,
    )

    # ── Main input grid ──
    left_col, right_col = st.columns(2)

    with left_col:
        # Geometric Profile — sliders for interactive parametric input
        st.subheader("\U0001F4D0 Geometric Profile")
        st.session_state["wallHeight"] = st.slider("Wall Height (ft)", 4.0, 30.0, st.session_state["wallHeight"], 0.5, key="sl_wh")
        c1, c2 = st.columns(2)
        st.session_state["stemThick"] = c1.slider("Stem Thick (ft)", 0.5, 5.0, st.session_state["stemThick"], 0.25, key="sl_st")
        st.session_state["baseThick"] = c2.slider("Base Thick (ft)", 0.5, 5.0, st.session_state["baseThick"], 0.25, key="sl_bt")
        st.session_state["baseWidth"] = st.slider("Base Width (ft)", 2.0, 30.0, st.session_state["baseWidth"], 0.5, key="sl_bw")
        c1, c2 = st.columns(2)
        st.session_state["toeLength"] = c1.slider("Toe Length (ft)", 0.5, 15.0, st.session_state["toeLength"], 0.5, key="sl_toe")
        st.session_state["heelLength"] = c2.slider("Heel Length (ft)", 0.5, 15.0, st.session_state["heelLength"], 0.5, key="sl_heel")
        c1, c2 = st.columns(2)
        st.session_state["keyDepth"] = c1.slider("Key Depth (ft)", 0.0, 5.0, st.session_state["keyDepth"], 0.25, key="sl_kd")
        st.session_state["keyWidth"] = c2.slider("Key Width (ft)", 0.0, 5.0, st.session_state["keyWidth"], 0.25, key="sl_kw")

        st.divider()
        c1, c2 = st.columns(2)
        st.session_state["meshSize"] = c1.slider("FE Mesh Size (ft)", 0.25, 3.0, st.session_state["meshSize"], 0.25, key="sl_ms")
        st.session_state["runLength"] = c2.slider("Run Length Z (ft)", 0.5, 20.0, st.session_state["runLength"], 0.5, key="sl_rl")

        # Geotechnical
        st.subheader("\U0001F30D Geotechnical Data")
        c1, c2 = st.columns(2)
        st.session_state["bearingCap"] = c1.number_input("Bearing Capacity (ksf)", value=st.session_state["bearingCap"], step=0.1, min_value=0.1)
        st.session_state["frictionAngle"] = c2.number_input("Friction Angle (\u00b0)", value=st.session_state["frictionAngle"], step=1.0, min_value=0.0)
        st.session_state["ka"] = c1.number_input("Ka (Active)", value=st.session_state["ka"], step=0.01, format="%.2f")
        st.session_state["k0"] = c2.number_input("K0 (At-Rest)", value=st.session_state["k0"], step=0.01, format="%.2f")
        st.session_state["kp"] = c1.number_input("Kp (Passive)", value=st.session_state["kp"], step=0.1, format="%.2f",
                                                  help="Passive earth pressure coefficient (typically 1/Ka)")
        st.session_state["cohesion"] = c2.number_input("Cohesion (psf)", value=st.session_state["cohesion"], step=50.0, min_value=0.0,
                                                       help="Soil cohesion for cohesive soils (0 for granular)")
        st.session_state["soilUnitWt"] = c1.number_input("Soil Unit Weight (pcf)", value=st.session_state["soilUnitWt"], step=1.0)
        st.session_state["gwLevel"] = c2.number_input("GW Level (ft)", value=st.session_state["gwLevel"], step=0.5)

    with right_col:
        # Cross-section preview
        st.subheader("\U0001F441 Cross-Section Preview")
        st.plotly_chart(draw_cross_section(), width="stretch", key="xsec_preview")

        # Hydraulic
        st.subheader("\U0001F30A Hydraulic Loading")
        c1, c2 = st.columns(2)
        st.session_state["floodElev"] = c1.number_input("Flood Elevation (ft)", value=st.session_state["floodElev"], step=0.5)
        st.session_state["tailwater"] = c2.number_input("Tailwater (ft)", value=st.session_state["tailwater"], step=0.1)
        st.session_state["diffHead"] = c1.number_input("Differential Head (ft)", value=st.session_state["diffHead"], step=0.5)
        st.session_state["waveHeight"] = c2.number_input("Wave Height (ft)", value=st.session_state["waveHeight"], step=0.1)
        st.session_state["wavePeriod"] = c1.number_input("Wave Period (s)", value=st.session_state["wavePeriod"], step=0.5)
        st.session_state["surgeDuration"] = c2.number_input("Surge Duration (hr)", value=st.session_state["surgeDuration"], step=1.0)

        # Seismic — EM 1110-2-2100 Sec. 3-6
        st.subheader("\U0001F30B Seismic Parameters")
        c1, c2 = st.columns(2)
        st.session_state["pga"] = c1.number_input(
            "PGA (g)", value=st.session_state["pga"], step=0.05, min_value=0.0, max_value=2.0,
            format="%.2f", help="Peak Ground Acceleration from ASCE 7 maps or site study")
        site_classes = ["A", "B", "C", "D", "E"]
        st.session_state["siteClass"] = c2.selectbox(
            "Site Class", site_classes,
            index=site_classes.index(st.session_state["siteClass"]),
            help="ASCE 7 site classification")
        pga_val = st.session_state["pga"]
        kh_val = round((2.0 / 3.0) * pga_val, 4)
        kv_val = round(kh_val / 2.0, 4)
        st.caption(f"kh = (2/3) \u00d7 PGA = **{kh_val}** | kv = kh/2 = **{kv_val}** (EM 2100 Sec. 3-6)")

        # Additional Loads — EM 1110-2-2502 / ASCE 7
        st.subheader("\u2795 Additional Loads")
        with st.expander("Silt / Sediment — EM 2502 Sec. 3-3", expanded=False):
            c1, c2, c3 = st.columns(3)
            st.session_state["siltDepth"] = c1.number_input(
                "Silt Depth (ft)", value=st.session_state["siltDepth"], step=0.5, min_value=0.0,
                help="Depth of silt/sediment measured from base of wall")
            st.session_state["siltUnitWt"] = c2.number_input(
                "Silt Unit Wt (pcf)", value=st.session_state["siltUnitWt"], step=5.0, min_value=0.0)
            st.session_state["k0Silt"] = c3.number_input(
                "K0 Silt", value=st.session_state["k0Silt"], step=0.05, format="%.2f")

        with st.expander("Surcharge / Impact / Wind / Temperature", expanded=False):
            c1, c2 = st.columns(2)
            st.session_state["surchargeLive"] = c1.number_input(
                "Surcharge Live Load (psf)", value=st.session_state["surchargeLive"], step=50.0, min_value=0.0,
                help="EM 2104 Table 2-5: traffic/equipment surcharge (250 psf typical)")
            st.session_state["debrisImpact"] = c2.number_input(
                "Debris Impact (kips)", value=st.session_state["debrisImpact"], step=1.0, min_value=0.0,
                help="EM 2502 Sec. 3-5: floating debris point load (10 kips typical)")
            c3, c4 = st.columns(2)
            st.session_state["windSpeed"] = c3.number_input(
                "Wind Speed (mph)", value=st.session_state["windSpeed"], step=5.0, min_value=0.0,
                help="ASCE 7 basic wind speed (0 = no wind load)")
            exposures = ["B", "C", "D"]
            st.session_state["windExposure"] = c4.selectbox(
                "Exposure Category", exposures,
                index=exposures.index(st.session_state["windExposure"]),
                help="ASCE 7 exposure category")
            st.session_state["deltaT"] = st.number_input(
                "Temperature Differential (\u00b0F)", value=st.session_state["deltaT"], step=5.0, min_value=0.0,
                help="ACI 350-20 Sec. 6.3: restrained thermal gradient (30\u00b0F typical)")

        with st.expander("Snow / Rain / Ice \u2014 ASCE 7 Ch. 7, 8, 10", expanded=False):
            c1, c2 = st.columns(2)
            st.session_state["snowGround"] = c1.number_input(
                "Ground Snow Load pg (psf)", value=st.session_state["snowGround"], step=5.0, min_value=0.0,
                help="ASCE 7 Fig. 7.2-1: ground snow load (0 = no snow)")
            st.session_state["rainDepth"] = c2.number_input(
                "Rain Ponding Depth (in)", value=st.session_state["rainDepth"], step=0.5, min_value=0.0,
                help="ASCE 7 Eq. 8.3-1: static head on heel surface")
            c3, c4 = st.columns(2)
            st.session_state["iceThickness"] = c3.number_input(
                "Ice Thickness (in)", value=st.session_state["iceThickness"], step=0.25, min_value=0.0,
                help="ASCE 7 Ch. 10: atmospheric ice accretion")

            if st.session_state["snowGround"] > 0:
                st.markdown("**Snow Load Factors** (ASCE 7 Table 7.3-1/2)")
                sc1, sc2, sc3 = st.columns(3)
                st.session_state["snowCe"] = sc1.number_input(
                    "Ce (Exposure)", value=st.session_state["snowCe"], step=0.1,
                    min_value=0.7, max_value=1.3, format="%.1f",
                    help="Table 7.3-1: 0.7 (fully exposed) to 1.3 (sheltered)")
                st.session_state["snowCt"] = sc2.number_input(
                    "Ct (Thermal)", value=st.session_state["snowCt"], step=0.1,
                    min_value=0.85, max_value=1.3, format="%.1f",
                    help="Table 7.3-2: 1.0 (heated) to 1.3 (unheated/open)")
                st.session_state["snowIs"] = sc3.number_input(
                    "Is (Importance)", value=st.session_state["snowIs"], step=0.1,
                    min_value=0.8, max_value=1.2, format="%.1f",
                    help="Table 1.5-2: 0.8 (Risk I) to 1.2 (Risk IV)")
                pf_val = round(0.7 * st.session_state["snowCe"] * st.session_state["snowCt"] * st.session_state["snowIs"] * st.session_state["snowGround"], 1)
                st.caption(f"pf = 0.7 \u00d7 Ce \u00d7 Ct \u00d7 Is \u00d7 pg = **{pf_val} psf** (ASCE 7 Eq. 7.3-1)")

    # Support Type
    st.subheader("\U0001F4CC Support Conditions")
    sup_options = ["Fixed", "Pinned", "Foundation - Plate Mat"]
    st.session_state["support_type"] = st.radio(
        "Support Type (applied to all base slab nodes)",
        sup_options,
        index=sup_options.index(st.session_state["support_type"]) if st.session_state["support_type"] in sup_options else 0,
        horizontal=True,
    )

    if st.session_state["support_type"] == "Foundation - Plate Mat":
        c1, c2 = st.columns(2)
        dir_options = ["X", "Y", "Z"]
        st.session_state["support_direction"] = c1.selectbox(
            "Direction", dir_options,
            index=dir_options.index(st.session_state["support_direction"]),
            help="Direction of subgrade spring. Y = vertical (most common).",
        )
        st.session_state["support_subgrade"] = c2.number_input(
            "Subgrade Modulus (force/length\u00b3)", value=st.session_state["support_subgrade"],
            step=10.0, min_value=0.1, format="%.1f",
            help="Spring constant per unit area. STAAD multiplies this by the tributary area of each node.",
        )
        st.info(
            f"Each base node will receive a spring support: "
            f"**K = {st.session_state['support_subgrade']} \u00d7 tributary area** in the **{st.session_state['support_direction']}** direction."
        )

    st.divider()

    # Design Codes
    st.subheader("\U0001F4CB Design Codes & Material")
    c1, c2, c3, c4 = st.columns(4)
    c1.text_input("Design Code", value=st.session_state["designCode"], disabled=True)
    c2.text_input("Load Code", value=st.session_state["loadCode"], disabled=True)
    concrete_codes = ["ACI 350-20", "ACI 318-19"]
    st.session_state["concreteCode"] = c3.selectbox(
        "Concrete Code", concrete_codes,
        index=concrete_codes.index(st.session_state["concreteCode"]) if st.session_state["concreteCode"] in concrete_codes else 0,
        help="ACI 350-20 for liquid-retaining; ACI 318-19 for general concrete")
    exposure_opts = ["Normal", "Severe"]
    st.session_state["exposure"] = c4.selectbox(
        "Exposure (ACI 350-20)", exposure_opts,
        index=exposure_opts.index(st.session_state["exposure"]) if st.session_state["exposure"] in exposure_opts else 0,
        help="ACI 350-20 Sec. 4.3: Normal (w\u22640.010\") or Severe (w\u22640.004\")")
    c5, c6 = st.columns(2)
    st.session_state["fc"] = c5.number_input("f'c Concrete (psi)", value=st.session_state["fc"], step=500.0)
    st.session_state["fy"] = c6.number_input("fy Rebar (ksi)", value=st.session_state["fy"], step=5.0)

    # ── Generate action ──
    if generate_clicked:
        gen = get_generator()
        gen.reset()
        gen.connect()

        params = {
            "geometry": {
                "wallHeight": st.session_state["wallHeight"],
                "stemThick": st.session_state["stemThick"],
                "baseWidth": st.session_state["baseWidth"],
                "baseThick": st.session_state["baseThick"],
                "toeLength": st.session_state["toeLength"],
                "heelLength": st.session_state["heelLength"],
                "meshSize": st.session_state["meshSize"],
                "runLength": st.session_state["runLength"],
                "keyDepth": st.session_state["keyDepth"],
                "keyWidth": st.session_state["keyWidth"],
            },
            "geotechnical": {
                "bearingCap": st.session_state["bearingCap"],
                "ka": st.session_state["ka"],
                "k0": st.session_state["k0"],
                "kp": st.session_state.get("kp", 3.0),
                "soilUnitWt": st.session_state["soilUnitWt"],
                "frictionAngle": st.session_state["frictionAngle"],
                "siltDepth": st.session_state["siltDepth"],
                "siltUnitWt": st.session_state["siltUnitWt"],
                "k0Silt": st.session_state["k0Silt"],
            },
            "hydraulic": {
                "diffHead": st.session_state["diffHead"],
                "waveHeight": st.session_state["waveHeight"],
            },
            "seismic": {
                "pga": st.session_state["pga"],
                "siteClass": st.session_state["siteClass"],
            },
            "loads": {
                "surchargeLive": st.session_state["surchargeLive"],
                "debrisImpact": st.session_state["debrisImpact"],
                "windSpeed": st.session_state["windSpeed"],
                "windExposure": st.session_state["windExposure"],
                "deltaT": st.session_state["deltaT"],
                "snowGround": st.session_state["snowGround"],
                "snowCe": st.session_state["snowCe"],
                "snowCt": st.session_state["snowCt"],
                "snowIs": st.session_state["snowIs"],
                "rainDepth": st.session_state["rainDepth"],
                "iceThickness": st.session_state["iceThickness"],
            },
            "code": {"fc": st.session_state["fc"]},
            "support": _build_support_config(),
        }

        try:
            result = gen.generate_full_model(params)
            st.session_state["generated"] = result
            st.session_state["analysis_done"] = False
            st.session_state["stress_results"] = None
            st.session_state["gen_error"] = None
            st.success("Generation complete! Click **2 — Generate** in the sidebar to view results.")
        except Exception as e:
            import traceback
            st.session_state["gen_error"] = traceback.format_exc()

    # Show persistent error if generation failed
    if st.session_state.get("gen_error"):
        st.error("Generation failed:")
        st.code(st.session_state["gen_error"])


# ══════════════════════════════════════════════════════════════════
# STAGE 1: GENERATED
# ══════════════════════════════════════════════════════════════════

elif st.session_state["stage"] == 1:
    gen_data = st.session_state["generated"]
    if gen_data is None:
        st.warning("No model generated yet. Go back to Input.")
        st.stop()

    col_title, col_btns = st.columns([3, 1])
    with col_title:
        st.header("Model Generated in STAAD.Pro")
        st.caption(f"{st.session_state['proj_name']} \u2014 {st.session_state['struct_type']}")
    with col_btns:
        st.write("")
        c1, c2 = st.columns(2)
        if c1.button("\u2190 Edit", width="stretch"):
            st.session_state["stage"] = 0
            st.rerun()
        if c2.button("Analyze \u2192", type="primary", width="stretch"):
            st.session_state["stage"] = 2
            st.rerun()

    # Stats
    geo_info = gen_data["geometry"]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Nodes", geo_info["totalNodes"])
    c2.metric("Total Plates", geo_info["totalPlates"])
    c3.metric("Base Plates", geo_info["basePlates"])
    c4.metric("Stem Plates", geo_info["stemPlates"])
    c5.metric("Load Cases", len(gen_data["loads"]))

    # 3D Mesh
    st.subheader("\U0001F532 3D FE Mesh Preview")
    st.plotly_chart(draw_3d_mesh(), width="stretch")

    # Load Cases
    col_loads, col_groups = st.columns(2)

    with col_loads:
        st.subheader("\u26A1 Generated Load Cases")
        load_rows = []
        for i, lc in enumerate(gen_data["loads"]):
            load_rows.append({
                "#": lc.get("loadCase", i + 1),
                "Title": lc["title"],
                "Total Force": f"{lc['totalForce']:.2f}" if "totalForce" in lc else "\u2014",
            })
        st.dataframe(load_rows, width="stretch", hide_index=True)

    with col_groups:
        st.subheader("\U0001F4C1 STAAD Groups")
        for name, status in geo_info["groups"].items():
            if "created" in str(status) or "updated" in str(status) or "assigned" in str(status):
                st.success(f"{name}: {status}", icon="\u2705")
            else:
                st.error(f"{name}: {status}", icon="\u274C")

        st.subheader("\U0001F4CC Supports")
        sup = gen_data["supports"]
        st.info(f"**{sup['nodeCount']}** nodes with **{sup['supportType']}** support on base slab")

    # Mesh info
    mesh = geo_info["mesh"]
    st.caption(f"Mesh grid: {mesh['nx']} x {mesh['nz']} (base) | {mesh['ny']} x {mesh['nz']} (stem) | "
               f"dx={mesh['dx']:.3f} dy={mesh['dy']:.3f} dz={mesh['dz']:.3f}")

    st.divider()

    # ── Load Diagrams ──
    st.subheader("Load Diagrams")
    ld1, ld2 = st.columns(2)
    with ld1:
        st.plotly_chart(draw_wall_section(st.session_state), width="stretch")
        st.plotly_chart(draw_earth_pressure_diagram(st.session_state), width="stretch")
    with ld2:
        st.plotly_chart(draw_hydrostatic_diagram(st.session_state), width="stretch")
        st.plotly_chart(draw_combined_load_diagram(st.session_state), width="stretch")

    st.divider()

    # ── File Write Status ──
    file_result = gen_data.get("file_write", {})
    if file_result and file_result.get("file_modified"):
        st.success(
            "Plate Mat support and USACE load combinations written directly into the STAAD model file.",
            icon="\u2705",
        )
        if file_result.get("file_path"):
            st.caption(f"Modified: `{file_result['file_path']}`")

    # ── USACE Load Combinations ──
    combos = gen_data.get("combinations", {})
    if combos:
        st.subheader("\u2696 Load Combinations — USACE EM 1110-2-2104")
        st.caption(f"{combos['count']} combinations inserted into STAAD model.")

        combo_rows = []
        for c in combos["combinations"]:
            factor_str = "  ".join(f"LC{k}\u00d7{v}" for k, v in c["factors"].items())
            combo_rows.append({
                "ID": c["id"],
                "Name": c["name"],
                "Factors": factor_str,
            })
        st.dataframe(combo_rows, width="stretch", hide_index=True)


# ══════════════════════════════════════════════════════════════════
# STAGE 2: EXTRACT RESULTS
# ══════════════════════════════════════════════════════════════════

elif st.session_state["stage"] == 2:
    st.header("Extract Plate Stresses")
    st.caption("Run analysis and extract principal stresses per group")

    gen_data = st.session_state["generated"]
    if gen_data is None:
        st.warning("No model generated. Go back to Input.")
        st.stop()

    # Build combo lookup: LC id -> name
    combo_lookup = {}
    for c in gen_data.get("combinations", {}).get("combinations", []):
        combo_lookup[c["id"]] = c["name"]
    combo_lcs = sorted(combo_lookup.keys())

    if not st.session_state.get("stress_results"):
        st.markdown(f"""
        **Model summary:** {gen_data['geometry']['totalPlates']} plates,
        {len(combo_lcs)} load combinations (LC {combo_lcs[0]}–{combo_lcs[-1]})
        """)

        if st.button("Extract Results", type="primary"):
            gen = get_generator()
            progress = st.progress(0, text="Starting...")

            try:
                # Step 1: Reconnect to STAAD
                progress.progress(5, text="Connecting to STAAD.Pro...")
                gen.connect()
                st.caption(f"Connected: {gen._staad.GetSTAADFile()}")

                # Step 2: Run Analysis — wait for completion
                progress.progress(10, text="Running STAAD analysis (waiting for completion)...")
                analysis_status = gen.run_analysis()
                st.caption(f"Analysis: {analysis_status}")

                # Step 3: Get actual combo LC numbers from STAAD
                progress.progress(25, text="Reading load combination numbers...")
                actual_combo_lcs = gen.get_load_combination_numbers()
                st.caption(f"Combo LCs from STAAD: {actual_combo_lcs}")
                if not actual_combo_lcs:
                    actual_combo_lcs = combo_lcs  # fallback to expected

                # Step 4: Select STEM_WALL and extract plate stresses
                progress.progress(35, text="Selecting STEM_WALL and extracting plate stresses...")
                stem_result = gen.extract_plate_stresses("STEM_WALL", actual_combo_lcs)
                if stem_result.get("first_error"):
                    st.warning(f"STEMWALL: {stem_result['first_error']}")

                # Step 5: Select BASE_SLAB and extract plate stresses
                progress.progress(65, text="Selecting BASE_SLAB and extracting plate stresses...")
                base_result = gen.extract_plate_stresses("BASE_SLAB", actual_combo_lcs)
                if base_result.get("first_error"):
                    st.warning(f"BASESLAB: {base_result['first_error']}")

                progress.progress(100, text="Done!")

                st.session_state["stress_results"] = {
                    "stem": stem_result,
                    "base": base_result,
                }
                st.session_state["analysis_done"] = True
                st.rerun()

            except Exception as e:
                import traceback
                st.error(f"Extraction failed: {e}")
                st.code(traceback.format_exc())

    else:
        st.success("Stress extraction complete!", icon="\u2705")
        results = st.session_state["stress_results"]
        stress_keys = ["SQX", "SQY", "MX", "MY", "MXY", "SX", "SY", "SXY"]

        for label, key in [("STEMWALL", "stem"), ("BASESLAB", "base")]:
            data = results[key]
            st.subheader(f"_{label} \u2014 Plate Stresses ({len(data['plates'])} plates)")

            # Summary table: max/min per stress component per LC
            rows = []
            for lc in combo_lcs:
                s = data["summary"].get(lc, {})
                row = {"LC": lc, "Combination": combo_lookup.get(lc, "")}
                for k in stress_keys:
                    row[f"Max {k}"] = f"{s.get(f'Max {k}', 0):.4f}"
                    row[f"Min {k}"] = f"{s.get(f'Min {k}', 0):.4f}"
                rows.append(row)
            st.dataframe(rows, width="stretch", hide_index=True)

            # Governing values across all LCs
            gov = {}
            for k in stress_keys:
                gov[f"Max {k}"] = max(data["summary"][lc][f"Max {k}"] for lc in combo_lcs)
                gov[f"Min {k}"] = min(data["summary"][lc][f"Min {k}"] for lc in combo_lcs)

            st.markdown("**Governing Values**")
            cols = st.columns(4)
            for i, k in enumerate(["SX", "SY", "SXY", "MX"]):
                cols[i].metric(f"Max {k}", f"{gov[f'Max {k}']:.4f}")
            cols2 = st.columns(4)
            for i, k in enumerate(["MY", "MXY", "SQX", "SQY"]):
                cols2[i].metric(f"Max {k}", f"{gov[f'Max {k}']:.4f}")

            st.divider()

        if st.button("View Results \u2192", type="primary"):
            st.session_state["stage"] = 3
            st.rerun()


# ══════════════════════════════════════════════════════════════════
# STAGE 3: RESULTS
# ══════════════════════════════════════════════════════════════════

elif st.session_state["stage"] == 3:
    st.header("Design Checks")
    st.caption(f"{st.session_state['proj_name']} — ACI 350-20 / EM 1110-2-2104")

    stress_data = st.session_state.get("stress_results")
    if not stress_data:
        st.warning("No stress results. Run extraction on the Extract page first.")
        st.stop()

    # ── Design Override Section ──
    rebar_fmt = lambda x: f"#{x} (db={REBAR_DB[x][0]}\", Ab={REBAR_DB[x][1]} in\u00b2)"
    def_idx = list(REBAR_DB.keys()).index(DEFAULT_REBAR["size"])

    with st.expander("Design Parameters (click to override)", expanded=False):
        stem_col, base_col = st.columns(2)

        with stem_col:
            st.markdown("**Stem Wall**")
            override_stem = st.number_input("Thickness (ft)", value=st.session_state["stemThick"],
                                            step=0.25, min_value=0.5, key="ov_stem_t")
            stem_size = st.selectbox("Rebar Size", options=list(REBAR_DB.keys()), index=def_idx,
                                     format_func=rebar_fmt, key="stem_bar")
            stem_spacing = st.number_input("Spacing (in)", value=DEFAULT_REBAR["spacing"],
                                           step=1.0, min_value=3.0, key="stem_sp")
            sc1, sc2 = st.columns(2)
            stem_cover_pos = sc1.number_input("Cover Pos (in)", value=3.0, step=0.5, min_value=1.0, key="stem_cp")
            stem_cover_neg = sc2.number_input("Cover Neg (in)", value=3.0, step=0.5, min_value=1.0, key="stem_cn")

        with base_col:
            st.markdown("**Base Slab**")
            override_base = st.number_input("Thickness (ft)", value=st.session_state["baseThick"],
                                            step=0.25, min_value=0.5, key="ov_base_t")
            base_size = st.selectbox("Rebar Size", options=list(REBAR_DB.keys()), index=def_idx,
                                     format_func=rebar_fmt, key="base_bar")
            base_spacing = st.number_input("Spacing (in)", value=DEFAULT_REBAR["spacing"],
                                           step=1.0, min_value=3.0, key="base_sp")
            bc1, bc2 = st.columns(2)
            base_cover_pos = bc1.number_input("Cover Pos (in)", value=3.0, step=0.5, min_value=1.0, key="base_cp")
            base_cover_neg = bc2.number_input("Cover Neg (in)", value=3.0, step=0.5, min_value=1.0, key="base_cn")

    rebar_stem = {"size": stem_size, "spacing": stem_spacing,
                  "cover_pos": stem_cover_pos, "cover_neg": stem_cover_neg}
    rebar_base = {"size": base_size, "spacing": base_spacing,
                  "cover_pos": base_cover_pos, "cover_neg": base_cover_neg}

    # Build overridden session state for design checks
    design_state = dict(st.session_state)
    design_state["stemThick"] = override_stem
    design_state["baseThick"] = override_base

    # ── Apply optimized design if selected ──
    opt_result = st.session_state.get("optimization_result")
    if st.session_state.get("use_optimized") and opt_result and opt_result.get("optimal"):
        oc = opt_result["optimal"].config
        design_state["stemThick"] = oc.stem_thick_ft
        design_state["baseThick"] = oc.base_thick_ft
        design_state["baseWidth"] = oc.base_width_ft
        design_state["toeLength"] = oc.toe_length_ft
        design_state["heelLength"] = oc.heel_length_ft
        design_state["keyDepth"] = oc.key_depth_ft
        design_state["keyWidth"] = oc.key_width_ft
        opt_rs = opt_result["optimal"].rebar_stem
        opt_rb = opt_result["optimal"].rebar_base
        rebar_stem = {"size": opt_rs.bar_size, "spacing": opt_rs.spacing_in,
                      "cover_pos": opt_rs.cover_in, "cover_neg": opt_rs.cover_in}
        rebar_base = {"size": opt_rb.bar_size, "spacing": opt_rb.spacing_in,
                      "cover_pos": opt_rb.cover_in, "cover_neg": opt_rb.cover_in}
        st.info(
            f"**Optimized design active** \u2014 Stem: {oc.stem_thick_ft * 12:.0f}\" | "
            f"Base: {oc.base_width_ft:.1f} ft | "
            f"Rebar: #{opt_rs.bar_size}@{opt_rs.spacing_in}\" (stem), "
            f"#{opt_rb.bar_size}@{opt_rb.spacing_in}\" (base)"
        )

    # ── Run All Checks ──
    checks = run_all_checks(stress_data, design_state, rebar_stem=rebar_stem, rebar_base=rebar_base)

    # ── Two-column layout: Details (left) | D/C Summary (right) ──
    col_detail, col_dcr = st.columns([3, 2])

    # ── RIGHT PANEL: D/C Summary Chart (built first so it appears alongside) ──
    all_dc = []
    for label in ["STEMWALL", "BASESLAB"]:
        grp = checks[label]
        sh = grp["shear"]
        all_dc.append({"check": f"{label} Shear", "dc": sh["dc_ratio"],
                       "gov_lc": sh.get("gov_lc", "—")})
        for direction, key in [("Mx+", "flexure_mx_pos"), ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"), ("My-", "flexure_my_neg")]:
            all_dc.append({"check": f"{label} {direction}", "dc": grp[key]["dc_ratio"],
                           "gov_lc": grp[key].get("gov_lc", "—")})

    with col_dcr:
        st.subheader("D/C Summary")
        st.caption(f"Stem: {override_stem:.2f} ft, #{stem_size}@{stem_spacing}\" | Base: {override_base:.2f} ft, #{base_size}@{base_spacing}\"")

        labels = [d["check"] for d in all_dc]
        dcs = [d["dc"] for d in all_dc]
        gov_lcs = [d.get("gov_lc", "—") for d in all_dc]
        colors = ["#DC2626" if d > 1 else "#E3610F" if d > 0.85 else "#16A34A" for d in dcs]

        fig = go.Figure(go.Bar(
            y=labels, x=dcs, orientation="h",
            marker_color=colors,
            text=[f"{d:.3f} (LC {lc})" if lc and lc != "—" else f"{d:.3f}" for d, lc in zip(dcs, gov_lcs)],
            textposition="outside",
        ))
        fig.add_vline(x=1.0, line_dash="dash", line_color="#DC2626",
                      annotation_text="Unity", annotation_position="top right")
        fig.update_layout(
            xaxis_title="D/C Ratio", yaxis=dict(autorange="reversed"),
            height=max(400, len(all_dc) * 40), margin=dict(l=10, r=40, t=10, b=40),
            xaxis=dict(range=[0, max(max(dcs) * 1.2, 1.2)] if dcs else [0, 1.2]),
        )
        st.plotly_chart(fig, width="stretch")

        # Min rebar & crack width summary
        for label in ["STEMWALL", "BASESLAB"]:
            grp = checks[label]
            mr = grp["min_rebar"]
            mr_icon = "PASS" if mr["status"] == "PASS" else "FAIL"
            st.caption(f"**_{label}** Min Rebar: As={mr['As_provided']:.3f} vs {mr['As_min']:.3f} in\u00b2 — {mr_icon}")
            for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
                cw = grp[key]
                w_calc = cw.get("w_calc", 0)
                w_max = cw.get("w_max", 0.010)
                st.caption(f"  Crack {dir_label}: w={w_calc:.4f}\" / {w_max:.3f}\" — {cw['status']}")

    # ── LEFT PANEL: Detailed Checks ──
    with col_detail:
        # Stability
        st.subheader("Stability — EM 1110-2-2100")
        stab = checks["stability"]
        s1, s2 = st.columns(2)
        fos_sl = stab["fos_sliding"]
        fos_ot = stab["fos_overturning"]
        q_max = stab["q_max"]
        dc_b = stab["dc_bearing"]
        s1.metric("FOS Sliding", f"{fos_sl:.2f}",
                  delta="PASS" if fos_sl >= 1.5 else "FAIL",
                  delta_color="normal" if fos_sl >= 1.5 else "inverse")
        s2.metric("FOS Overturning", f"{fos_ot:.2f}",
                  delta="PASS" if fos_ot >= 1.5 else "FAIL",
                  delta_color="normal" if fos_ot >= 1.5 else "inverse")
        s3, s4 = st.columns(2)
        s3.metric("Bearing Pressure", f"{q_max:.2f} ksf",
                  delta="PASS" if dc_b <= 1.0 else "FAIL",
                  delta_color="normal" if dc_b <= 1.0 else "inverse")
        s4.metric("Resultant", stab["resultant_location"][:25],
                  delta="PASS" if "Kern" in stab["resultant_location"] else "CHECK",
                  delta_color="normal" if "Kern" in stab["resultant_location"] else "inverse")

        # Stability diagrams
        sd1, sd2 = st.columns(2)
        with sd1:
            st.plotly_chart(draw_stability_force_diagram(design_state, checks), width="stretch")
        with sd2:
            st.plotly_chart(draw_bearing_pressure_diagram(design_state, checks), width="stretch")

        st.divider()

        # Stem wall shear & moment diagrams
        st.subheader("Stem Wall — Shear & Moment (Hand-Calc)")
        vm1, vm2 = st.columns(2)
        with vm1:
            st.plotly_chart(draw_stem_shear_diagram(design_state), width="stretch")
        with vm2:
            st.plotly_chart(draw_stem_moment_diagram(design_state), width="stretch")

        # Base slab shear & moment diagrams
        st.subheader("Base Slab — Shear & Moment (Hand-Calc)")
        bm1, bm2 = st.columns(2)
        with bm1:
            st.plotly_chart(draw_base_shear_diagram(design_state, checks), width="stretch")
        with bm2:
            st.plotly_chart(draw_base_moment_diagram(design_state, checks), width="stretch")

        st.divider()

        # Per-group details
        for label in ["STEMWALL", "BASESLAB"]:
            grp = checks[label]
            st.subheader(f"_{label} Design")

            # Shear
            sh = grp["shear"]
            sc1, sc2, sc3 = st.columns(3)
            sc1.metric("Vu (kip)", f"{sh['Vu']:.3f}")
            sc2.metric("\u03d5Vc (kip)", f"{sh['phi_Vc']:.3f}")
            sc3.metric("Shear D/C", f"{sh['dc_ratio']:.3f}",
                       delta=sh["status"],
                       delta_color="normal" if sh["status"] == "PASS" else "inverse")

            # Flexure table
            st.markdown("**Flexural Strength** (ACI 350-20, Sd applied)")
            flex_keys = [("Mx+", "flexure_mx_pos"), ("Mx-", "flexure_mx_neg"),
                         ("My+", "flexure_my_pos"), ("My-", "flexure_my_neg")]
            flex_rows = []
            for direction, key in flex_keys:
                fr = grp[key]
                gov_lc = fr.get("gov_lc", "—")
                flex_rows.append({
                    "Direction": direction,
                    "Mu (kip-ft)": f"{fr['Mu']:.4f}",
                    "Mu×Sd": f"{fr.get('Mu_Sd', abs(fr['Mu'])):.4f}",
                    "\u03d5Mn (kip-ft)": f"{fr['phi_Mn']:.4f}",
                    "D/C": f"{fr['dc_ratio']:.4f}",
                    "Gov LC": str(gov_lc) if gov_lc else "—",
                    "Status": fr["status"],
                })
            st.dataframe(flex_rows, width="stretch", hide_index=True)

            # Min rebar + crack width
            mr_col, cw_col = st.columns(2)
            with mr_col:
                mr = grp["min_rebar"]
                st.markdown("**Minimum Reinforcement**")
                st.caption(f"As provided: {mr['As_provided']:.4f} in\u00b2 | As min: {mr['As_min']:.4f} in\u00b2")
                if mr["status"] == "PASS":
                    st.success(f"As >= As_min — {mr['status']}")
                else:
                    st.error(f"As < As_min — {mr['status']}")

            with cw_col:
                exp_label = grp.get("exposure", "Normal")
                st.markdown(f"**Crack Width (ACI 350-20, {exp_label})**")
                for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
                    cw = grp[key]
                    w_calc = cw.get("w_calc", 0)
                    w_max = cw.get("w_max", 0.010)
                    st.caption(f"{dir_label}: fs={cw['fs_ksi']:.2f} ksi, w={w_calc:.4f}\" (limit {w_max:.3f}\")")
                    if cw["status"] == "PASS":
                        st.success(f"{dir_label}: w={w_calc:.4f}\" \u2264 {w_max:.3f}\" — PASS")
                    else:
                        st.error(f"{dir_label}: w={w_calc:.4f}\" > {w_max:.3f}\" — FAIL")

            st.divider()

    # ══════════════════════════════════════════════════════════════
    # DESIGN OPTIMIZATION
    # ══════════════════════════════════════════════════════════════
    st.subheader("Design Optimization")
    st.caption("Parametric sweep to find the lowest-cost section that passes all checks")

    opt_col1, opt_col2 = st.columns([1, 3])
    with opt_col1:
        if st.button("Run Optimization", type="primary", key="btn_optimize"):
            # Snapshot user-input metrics for comparison (before optimized override)
            if not st.session_state.get("use_optimized"):
                st.session_state["_user_dc_max"] = max(d["dc"] for d in all_dc)
                st.session_state["_user_fos_sl"] = checks["stability"]["fos_sliding"]
                st.session_state["_user_fos_ot"] = checks["stability"]["fos_overturning"]
            with st.spinner("Running parametric optimization..."):
                try:
                    geotech_opt = {
                        "soilUnitWt": design_state["soilUnitWt"],
                        "ka": design_state["ka"],
                        "k0": design_state["k0"],
                        "kp": design_state.get("kp", 3.0),
                        "frictionAngle": design_state["frictionAngle"],
                        "bearingCap": design_state["bearingCap"],
                    }
                    hydraulic_opt = {
                        "diffHead": design_state["diffHead"],
                        "waveHeight": design_state.get("waveHeight", 0),
                    }
                    opt_result = optimize_wall(
                        wall_height_ft=design_state["wallHeight"],
                        geotech=geotech_opt,
                        hydraulic=hydraulic_opt,
                        fc_psi=design_state["fc"],
                        fy_ksi=design_state["fy"],
                        run_length_ft=design_state["runLength"],
                    )
                    st.session_state["optimization_result"] = opt_result
                    st.rerun()
                except Exception as e:
                    import traceback
                    st.error(f"Optimization failed: {e}")
                    st.code(traceback.format_exc())

    opt_result = st.session_state.get("optimization_result")
    if opt_result and opt_result.get("optimal"):
        opt = opt_result["optimal"]
        summary = opt_result["summary"]

        st.success(
            f"Found **{opt_result['passing_count']}** passing configs "
            f"out of **{opt_result['total_iterations']}** evaluated."
        )

        # Comparison table: User Input vs Optimized
        st.markdown("**Comparison: User Input vs Optimized**")
        # Use original session_state values for "User Input" column
        _u_stem = st.session_state.get("ov_stem_t", st.session_state["stemThick"])
        _u_base_bar = st.session_state.get("stem_bar", DEFAULT_REBAR["size"])
        _u_stem_sp = st.session_state.get("stem_sp", DEFAULT_REBAR["spacing"])
        _u_base_bar2 = st.session_state.get("base_bar", DEFAULT_REBAR["size"])
        _u_base_sp = st.session_state.get("base_sp", DEFAULT_REBAR["spacing"])
        comp_data = [
            {"Parameter": "Stem Thickness (in)",
             "User Input": f"{st.session_state['stemThick'] * 12:.1f}",
             "Optimized": f"{summary['optimal_stem_in']:.1f}"},
            {"Parameter": "Base Width (ft)",
             "User Input": f"{st.session_state['baseWidth']:.1f}",
             "Optimized": f"{summary['optimal_base_ft']:.1f}"},
            {"Parameter": "Toe Length (ft)",
             "User Input": f"{st.session_state['toeLength']:.1f}",
             "Optimized": f"{summary['optimal_toe_ft']:.1f}"},
            {"Parameter": "Stem Rebar",
             "User Input": f"#{_u_base_bar} @ {_u_stem_sp}\" O.C.",
             "Optimized": summary["stem_rebar"] or "\u2014"},
            {"Parameter": "Base Rebar",
             "User Input": f"#{_u_base_bar2} @ {_u_base_sp}\" O.C.",
             "Optimized": summary["base_rebar"] or "\u2014"},
            {"Parameter": "Max D/C",
             "User Input": f"{st.session_state.get('_user_dc_max', max(d['dc'] for d in all_dc)):.3f}",
             "Optimized": f"{summary['dc_max']:.3f}"},
            {"Parameter": "FOS Sliding",
             "User Input": f"{st.session_state.get('_user_fos_sl', checks['stability']['fos_sliding']):.2f}",
             "Optimized": f"{summary['fos_sliding']:.2f}"},
            {"Parameter": "FOS Overturning",
             "User Input": f"{st.session_state.get('_user_fos_ot', checks['stability']['fos_overturning']):.2f}",
             "Optimized": f"{summary['fos_overturning']:.2f}"},
            {"Parameter": "Est. Cost ($/ft run)",
             "User Input": "\u2014",
             "Optimized": f"${summary['optimal_cost']:,.0f}"},
        ]
        st.dataframe(comp_data, width="stretch", hide_index=True)

        # Choice: use optimized or keep current
        choice = st.radio(
            "Select design to use for report and BOQ:",
            ["Keep User Input", "Use Optimized"],
            horizontal=True, key="opt_choice",
        )
        if choice == "Use Optimized":
            st.session_state["use_optimized"] = True
            st.info(
                f"Optimized section selected: stem {summary['optimal_stem_in']:.0f}\", "
                f"base {summary['optimal_base_ft']:.1f} ft, "
                f"toe {summary['optimal_toe_ft']:.1f} ft"
            )
        else:
            st.session_state["use_optimized"] = False

    elif opt_result and not opt_result.get("optimal"):
        st.warning("No configuration passed all checks. Try adjusting geometry bounds or loads.")

    st.divider()

    # ══════════════════════════════════════════════════════════════
    # QUANTITY ESTIMATE / BOQ
    # ══════════════════════════════════════════════════════════════
    st.subheader("Quantity Estimate & BOQ")
    st.caption("Bill of quantities with itemized cost breakdown")

    # Auto-compute BOQ using current design parameters (already overridden if optimized)
    boq = None
    try:
        rebar_sched = generate_rebar_schedule(
            wall_height_ft=design_state["wallHeight"],
            base_width_ft=design_state["baseWidth"],
            stem_thick_ft=design_state["stemThick"],
            base_thick_ft=design_state["baseThick"],
            run_length_ft=design_state["runLength"],
            stem_bar=rebar_stem["size"],
            stem_spacing=rebar_stem["spacing"],
            base_bot_bar=rebar_base["size"],
            base_bot_spacing=rebar_base["spacing"],
            cover_in=3.0,
            fy_ksi=design_state["fy"],
        )
        boq = compute_full_boq(
            wall_height_ft=design_state["wallHeight"],
            stem_thick_ft=design_state["stemThick"],
            base_width_ft=design_state["baseWidth"],
            base_thick_ft=design_state["baseThick"],
            toe_length_ft=design_state["toeLength"],
            wall_length_ft=design_state["runLength"],
            key_depth_ft=design_state.get("keyDepth", 0),
            key_width_ft=design_state.get("keyWidth", 0),
            rebar_schedule=rebar_sched,
        )
        st.session_state["boq_result"] = boq
    except Exception as e:
        import traceback
        st.error(f"BOQ computation failed: {e}")
        st.code(traceback.format_exc())

    if boq:
        source_label = "Optimized" if st.session_state.get("use_optimized") else "User Input"
        st.caption(f"Based on: **{source_label}** design | Wall length: {boq['wall_length_ft']:.1f} ft")

        # Summary metrics
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Concrete", f"{boq['concrete']['total_cy']:.1f} CY")
        m2.metric("Rebar", f"{boq['rebar']['total_tons']:.3f} tons")
        m3.metric("Formwork", f"{boq['formwork']['total_sf']:.0f} SF")
        m4.metric("Total Cost", f"${boq['cost_summary']['grand_total']:,.0f}")

        # Itemized cost table
        st.markdown("**Itemized Cost Breakdown**")
        cost_rows = []
        for item in boq["cost_summary"]["items"]:
            cost_rows.append({
                "Category": item["category"],
                "Item": item["item"],
                "Qty": f"{item['qty']:.2f}",
                "Unit": item["unit"],
                "Unit Cost": f"${item['unit_cost']:,.2f}",
                "Total": f"${item['total']:,.2f}",
            })
        st.dataframe(cost_rows, width="stretch", hide_index=True)

        # Subtotals
        st.markdown("**Subtotals by Category**")
        sub_cols = st.columns(len(boq["cost_summary"]["subtotals"]))
        for i, (cat, amt) in enumerate(boq["cost_summary"]["subtotals"].items()):
            sub_cols[i].metric(cat, f"${amt:,.0f}")

        if boq["cost_summary"].get("cost_per_lf"):
            st.info(f"Cost per linear foot: **${boq['cost_summary']['cost_per_lf']:,.2f}/LF**")

        # Rebar schedule
        if boq["rebar"].get("schedule"):
            with st.expander("Rebar Schedule Detail", expanded=False):
                sched_rows = []
                for item in boq["rebar"]["schedule"]:
                    sched_rows.append({
                        "Mark": item["mark"],
                        "Size": item["size"],
                        "Length (ft)": f"{item['length_ft']:.1f}",
                        "Qty": item["qty"],
                        "Shape": item["shape"],
                        "Location": item["location"],
                        "Weight (lb)": f"{item['weight_lb']:.1f}",
                    })
                st.dataframe(sched_rows, width="stretch", hide_index=True)

    st.divider()

    # ══════════════════════════════════════════════════════════════
    # REPORT DOWNLOAD
    # ══════════════════════════════════════════════════════════════
    st.subheader("Calculation Report")
    gen_data = st.session_state.get("generated")

    report_fmt = st.radio("Report Format",
                          ["PDF", "Word (.docx)"],
                          horizontal=True, key="report_format")

    if report_fmt == "PDF":
        if st.button("Generate Report (PDF)", type="primary", key="gen_pdf_report"):
            with st.spinner("Generating PDF report..."):
                try:
                    pdf_bytes = generate_pdf_report(
                        session_state=design_state,
                        gen_data=gen_data,
                        stress_results=stress_data,
                        checks=checks,
                        rebar_stem=rebar_stem,
                        rebar_base=rebar_base,
                        boq_data=boq,
                    )
                    st.download_button(
                        "\u2b07 Download PDF Report",
                        data=pdf_bytes,
                        file_name=f"{st.session_state['proj_name'].replace(' ', '_')}_report.pdf",
                        mime="application/pdf",
                        key="dl_pdf_report",
                    )
                    st.success("PDF report generated! Click Download above.")
                except Exception as e:
                    import traceback
                    st.error(f"PDF report generation failed: {e}")
                    st.code(traceback.format_exc())
    else:
        if st.button("Generate Report (.docx)", type="primary", key="gen_report"):
            with st.spinner("Generating report..."):
                try:
                    report_bytes = generate_report(
                        session_state=design_state,
                        gen_data=gen_data,
                        stress_results=stress_data,
                        checks=checks,
                        rebar_stem=rebar_stem,
                        rebar_base=rebar_base,
                    )
                    st.download_button(
                        "\u2b07 Download Word Report",
                        data=report_bytes,
                        file_name=f"{st.session_state['proj_name'].replace(' ', '_')}_report.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key="dl_report",
                    )
                    st.success("Report generated! Click Download above.")
                except Exception as e:
                    import traceback
                    st.error(f"Report generation failed: {e}")
                    st.code(traceback.format_exc())
