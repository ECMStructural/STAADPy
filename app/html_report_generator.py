"""
html_report_generator.py
Mathcad Prime-styled HTML calculation report generator for AutoFW — ANA Water
Structures retaining wall design application.

Generates a self-contained HTML document (inline CSS, embedded images) that
visually resembles a Mathcad Prime worksheet.  Every section mirrors the
content produced by the companion DOCX generator in report_generator.py.

Design codes: ACI 350-06, EM 1110-2-2104, EM 1110-2-2100, ASCE 7-22,
              ACI 318-19.
"""

import base64
import math
from datetime import date

import plotly.graph_objects as go

from design_checks import REBAR_DB, PHI_F, PHI_S, ES, ZS_LIMIT_NORMAL, ZS_LIMIT_SEVERE
from diagrams import (
    draw_wall_section,
    draw_earth_pressure_diagram,
    draw_hydrostatic_diagram,
    draw_combined_load_diagram,
    draw_stem_shear_diagram,
    draw_stem_moment_diagram,
    draw_base_shear_diagram,
    draw_base_moment_diagram,
    draw_bearing_pressure_diagram,
    draw_stability_force_diagram,
)


# ══════════════════════════════════════════════════════════════════════════════
# CSS STYLESHEET
# ══════════════════════════════════════════════════════════════════════════════

_CSS = r"""
@media print {
  .page-break { page-break-before: always; }
  @page { size: A4; margin: 0.6in 0.6in 0.5in 0.6in; }
}

body {
  font-family: Tahoma, Arial, sans-serif; font-size: 9pt; color: #1a1a18;
  max-width: 210mm; margin: 0 auto; padding: 0.5in; background: white;
  line-height: 1.35;
}

.mc-header-block {
  border-bottom: 3px solid #E3610F; padding-bottom: 8px; margin-bottom: 14px;
  display: flex; align-items: center; gap: 14px;
}
.mc-header-logo img {
  height: 36px; width: auto;
}
.mc-header-info {
  flex: 1;
}
.mc-header-client {
  font-size: 8pt; font-weight: bold; text-transform: uppercase; color: #333;
}
.mc-header-project {
  font-size: 11pt; font-weight: bold; color: #E3610F;
}
.mc-header-type {
  font-size: 8pt; color: #666;
}
.mc-header-meta {
  font-size: 7.5pt; color: #555; margin-top: 2px;
}

.mc-section {
  background: #FFF3E8; padding: 3px 8px; font-weight: bold; font-size: 10pt;
  color: #C85310; margin: 14px 0 6px; border-radius: 2px;
  border-left: 4px solid #E3610F;
}

.mc-label {
  font-size: 8pt; color: #777; font-family: Tahoma, Arial, sans-serif;
  margin: 4px 0 1px 24px;
}

.mc-math {
  font-family: 'Times New Roman', 'Times', serif; font-size: 10pt;
  margin: 2px 0 4px 24px; display: flex; align-items: baseline;
  flex-wrap: wrap; gap: 2px;
}

.mc-var { font-style: italic; color: #000; }
.mc-op  { font-style: normal; margin: 0 1px; }
.mc-num { font-style: normal; color: #000; }
.mc-unit { font-style: italic; color: #000; }

.mc-result {
  background: #FFF3E8; border: 1px solid #E3A86F; padding: 1px 6px;
  border-radius: 3px; font-style: normal; color: #8B4513; white-space: nowrap;
}
.mc-result.pass { background: #D6FFEE; border-color: #4CAF80; color: #1A6A3A; }
.mc-result.fail { background: #FFEEEE; border-color: #DD5555; color: #8B0000; }

.mc-ref {
  font-size: 7.5pt; color: #999; font-family: Tahoma, Arial, sans-serif;
  margin-left: 8px;
}

.mc-frac {
  display: inline-flex; flex-direction: column; align-items: center;
  vertical-align: middle; margin: 0 2px; line-height: 1.1;
}
.mc-frac-num { border-bottom: 1px solid #000; padding: 0 3px 1px; font-size: 0.92em; }
.mc-frac-den { padding: 1px 3px 0; font-size: 0.92em; }

.mc-sqrt {
  display: inline-flex; align-items: stretch; vertical-align: middle;
}
.mc-sqrt-sym { font-size: 1.2em; line-height: 1; margin-right: 1px; }
.mc-sqrt-content { border-top: 1px solid #000; padding: 0 2px; }

.mc-paren { font-style: normal; font-size: 1.05em; }

.mc-text {
  font-family: Tahoma, Arial, sans-serif; font-size: 9pt;
  margin: 3px 0; line-height: 1.4;
}

.mc-check {
  display: inline-block; padding: 2px 8px; border-radius: 3px; font-size: 9pt;
  font-family: Tahoma, Arial, sans-serif; font-weight: bold; margin: 2px 0;
}
.mc-check.pass { background: #D6FFEE; border: 1px solid #4CAF80; color: #1A6A3A; }
.mc-check.fail { background: #FFEEEE; border: 1px solid #DD5555; color: #8B0000; }

h1 {
  font-family: Tahoma, Arial, sans-serif; font-size: 16pt; font-weight: bold;
  color: #E3610F; margin-bottom: 2px;
}
h2 {
  font-family: Tahoma, Arial, sans-serif; font-size: 12pt; font-weight: bold;
  color: #C85310; margin: 10px 0 4px;
}

table {
  width: 100%; border-collapse: collapse; font-size: 8pt; margin: 6px 0;
}
th {
  background: #E3610F; color: white; padding: 4px 6px; text-align: left;
  font-size: 7pt; text-transform: uppercase; letter-spacing: 0.5px;
}
td { padding: 3px 6px; border-bottom: 1px solid #ddd; }
tr:nth-child(even) td { background: #FFF9F5; }

.page-break {
  page-break-before: always; margin-top: 10px; padding-top: 0;
}

.mc-footer {
  border-top: 2px solid #E3610F; margin-top: 20px; padding-top: 6px;
  font-size: 7.5pt; color: #666; display: flex; justify-content: space-between;
}

img { max-width: 100%; height: auto; }
.figure { text-align: center; margin: 8px 0; }
.figure img { max-width: 520px; }
.caption {
  font-size: 7pt; color: #666; font-style: italic; text-align: center;
  margin-top: 2px;
}

.sig-block {
  margin-top: 20px; display: grid; grid-template-columns: 1fr 1fr; gap: 30px;
}
.sig-line {
  border-top: 1px solid #000; margin-top: 30px; padding-top: 3px;
  font-size: 8pt;
}
"""


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: HTML BUILDERS
# ══════════════════════════════════════════════════════════════════════════════

def _esc(text):
    """Minimal HTML escape."""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _fmt(value, decimals=2):
    """Format a number to a fixed number of decimal places."""
    if value is None:
        return "N/A"
    if isinstance(value, float):
        if abs(value) == float("inf"):
            return "INF"
        return f"{value:.{decimals}f}"
    return str(value)


# ──────────────────────────────────────────────────────────────────────────
# Inline math element helpers
# ──────────────────────────────────────────────────────────────────────────

def _var(name, sub=None, sup=None):
    """Render a variable: italic with optional sub/superscript."""
    html = _esc(name)
    if sub is not None:
        html += f"<sub>{_esc(sub)}</sub>"
    if sup is not None:
        html += f"<sup>{_esc(sup)}</sup>"
    return f'<span class="mc-var">{html}</span>'


def _num(value, fmt=None):
    """Render a number in normal (non-italic) font."""
    if fmt is not None:
        text = f"{value:{fmt}}"
    elif isinstance(value, float):
        # Strip trailing zeros but keep at least one decimal
        text = f"{value:g}"
    else:
        text = str(value)
    return f'<span class="mc-num">{_esc(text)}</span>'


def _op(symbol):
    """Render an operator."""
    return f'<span class="mc-op">{_esc(symbol)}</span>'


def _unit(text):
    """Render a unit in italic."""
    return f'<span class="mc-unit">{_esc(text)}</span>'


def _result(value, unit="", status=None):
    """Render a result box. status='pass'|'fail'|None."""
    cls = "mc-result"
    if status == "pass":
        cls += " pass"
    elif status == "fail":
        cls += " fail"
    content = _esc(value)
    if unit:
        content += f" {_esc(unit)}"
    return f'<span class="{cls}">{content}</span>'


def _frac(num_html, den_html):
    """Render a CSS fraction."""
    return (
        '<span class="mc-frac">'
        f'<span class="mc-frac-num">{num_html}</span>'
        f'<span class="mc-frac-den">{den_html}</span>'
        '</span>'
    )


def _sqrt(content_html):
    """Render a square root."""
    return (
        '<span class="mc-sqrt">'
        '<span class="mc-sqrt-sym">&radic;</span>'
        f'<span class="mc-sqrt-content">{content_html}</span>'
        '</span>'
    )


def _paren(content_html):
    """Render parenthesized content."""
    return (
        '<span class="mc-paren">(</span>'
        f'{content_html}'
        '<span class="mc-paren">)</span>'
    )


def _dot():
    """Middle-dot multiplication operator."""
    return _op("\u00b7")


def _assign(desc, var_html, value_html, unit="", ref=None):
    """Full assignment line: desc + var := value unit [ref]."""
    parts = [f'<div class="mc-label">{_esc(desc)}</div>']
    math_inner = f'{var_html} {_op(":=")} {value_html}'
    if unit:
        math_inner += f' {_unit(unit)}'
    if ref:
        math_inner += f' <span class="mc-ref">{_esc(ref)}</span>'
    parts.append(f'<div class="mc-math">{math_inner}</div>')
    return "\n".join(parts)


def _equation(desc, var_html, formula_html, result_value, unit="",
              ref=None, status=None):
    """Full equation line: desc + var := formula = result unit [ref]."""
    parts = [f'<div class="mc-label">{_esc(desc)}</div>']
    math_inner = f'{var_html} {_op(":=")} {formula_html} {_op("=")} '
    math_inner += _result(str(result_value), unit, status)
    if ref:
        math_inner += f' <span class="mc-ref">{_esc(ref)}</span>'
    parts.append(f'<div class="mc-math">{math_inner}</div>')
    return "\n".join(parts)


def _section(title):
    """Blue section banner."""
    return f'<div class="mc-section">{_esc(title)}</div>'


def _heading(title, level=1):
    """Document heading."""
    tag = f"h{min(level, 6)}"
    return f'<{tag}>{_esc(title)}</{tag}>'


def _text(content):
    """Body text paragraph."""
    return f'<p class="mc-text">{content}</p>'


def _bold_text(content):
    """Bold body text."""
    return f'<p class="mc-text"><strong>{_esc(content)}</strong></p>'


def _table(headers, rows):
    """HTML table with header row."""
    parts = ['<table>']
    parts.append('<thead><tr>')
    for h in headers:
        parts.append(f'<th>{_esc(h)}</th>')
    parts.append('</tr></thead>')
    parts.append('<tbody>')
    for row in rows:
        parts.append('<tr>')
        for cell in row:
            parts.append(f'<td>{_esc(cell)}</td>')
        parts.append('</tr>')
    parts.append('</tbody></table>')
    return "\n".join(parts)


def _check_box(status, label=""):
    """Pass/fail badge with check/cross mark."""
    if status == "PASS":
        sym = "&#10003;"
        cls = "pass"
    else:
        sym = "&#10007;"
        cls = "fail"
    text = f"{sym} {_esc(label or status)}"
    return f'<span class="mc-check {cls}">{text}</span>'


def _page_break():
    """Visual page break."""
    return '<div class="page-break"></div>'


def _img_base64(fig, width=800, height=450):
    """Convert Plotly figure to base64 PNG data URI."""
    try:
        img_bytes = fig.to_image(
            format="png", width=width, height=height, engine="kaleido"
        )
        b64 = base64.b64encode(img_bytes).decode()
        return f'<img src="data:image/png;base64,{b64}" />'
    except Exception:
        return '<p class="mc-text" style="color:#999;">Image could not be generated.</p>'


def _figure(fig_or_html, caption_text="", width=800, height=450):
    """Wrap a Plotly figure (or raw HTML) in a figure div with caption."""
    if isinstance(fig_or_html, str):
        img_html = fig_or_html
    else:
        img_html = _img_base64(fig_or_html, width, height)
    parts = [f'<div class="figure">{img_html}']
    if caption_text:
        parts.append(f'<div class="caption">{_esc(caption_text)}</div>')
    parts.append('</div>')
    return "\n".join(parts)


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: 3D MESH FIGURE FROM gen_data
# ══════════════════════════════════════════════════════════════════════════════

def _build_mesh_figure(gen_data):
    """Build a Plotly 3D mesh figure from gen_data nodes and elements."""
    nodes = gen_data.get("nodes")
    elements = gen_data.get("elements")
    if not nodes or not elements:
        return None

    node_lookup = {}
    for n in nodes:
        node_lookup[n["id"]] = (n["x"], n["y"], n["z"])

    fig = go.Figure()

    for group_label, color in [("base", "#E3610F"), ("stem", "#EFAF86")]:
        group_elems = [e for e in elements if e.get("group") == group_label]
        for elem in group_elems:
            corners = [elem["n1"], elem["n2"], elem["n3"], elem["n4"], elem["n1"]]
            xs, ys, zs = [], [], []
            for nid in corners:
                c = node_lookup.get(nid)
                if c:
                    xs.append(c[0])
                    ys.append(c[2])
                    zs.append(c[1])
            fig.add_trace(go.Scatter3d(
                x=xs, y=ys, z=zs, mode="lines",
                line=dict(color=color, width=1.5),
                showlegend=False, hoverinfo="skip",
            ))

    base_nodes = [(n["x"], n["z"], n["y"]) for n in nodes if n.get("part") == "base"]
    stem_nodes = [(n["x"], n["z"], n["y"]) for n in nodes if n.get("part") == "stem"]

    if base_nodes:
        bx, by, bz = zip(*base_nodes)
        fig.add_trace(go.Scatter3d(
            x=list(bx), y=list(by), z=list(bz), mode="markers",
            marker=dict(size=2, color="#E3610F"), name="Base", hoverinfo="skip",
        ))
    if stem_nodes:
        sx, sy, sz = zip(*stem_nodes)
        fig.add_trace(go.Scatter3d(
            x=list(sx), y=list(sy), z=list(sz), mode="markers",
            marker=dict(size=2, color="#EFAF86"), name="Stem", hoverinfo="skip",
        ))

    geo_info = gen_data.get("geometry", {})
    total_nodes = geo_info.get("totalNodes", len(nodes))
    total_plates = geo_info.get("totalPlates", len(elements))

    fig.update_layout(
        scene=dict(
            xaxis_title="X (ft)", yaxis_title="Z (ft)", zaxis_title="Y (ft)",
            aspectmode="data",
            xaxis=dict(backgroundcolor="white", gridcolor="#ddd"),
            yaxis=dict(backgroundcolor="white", gridcolor="#ddd"),
            zaxis=dict(backgroundcolor="white", gridcolor="#ddd"),
            bgcolor="white",
        ),
        height=500, width=900,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="white",
        font=dict(color="#333"),
        title=dict(
            text=f"{total_nodes} Nodes | {total_plates} Plates",
            font=dict(size=12, color="#555"),
        ),
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: D/C BAR CHART
# ══════════════════════════════════════════════════════════════════════════════

def _build_dc_chart(checks):
    """Build horizontal bar chart of all D/C ratios."""
    all_dc = []

    for label in ["STEMWALL", "BASESLAB"]:
        grp = checks.get(label, {})
        sh = grp.get("shear", {})
        if sh:
            all_dc.append({"check": f"{label} Shear",
                           "dc": sh.get("dc_ratio", 0)})
        for direction, key in [("Mx+", "flexure_mx_pos"),
                               ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"),
                               ("My-", "flexure_my_neg")]:
            fr = grp.get(key, {})
            if fr:
                all_dc.append({"check": f"{label} {direction}",
                               "dc": fr.get("dc_ratio", 0)})

    stab = checks.get("stability", {})
    if stab:
        fos_s = stab.get("fos_sliding", 0)
        fos_o = stab.get("fos_overturning", 0)
        dc_bearing = stab.get("dc_bearing", 0)
        all_dc.append({
            "check": "Sliding (1.5/FOS)",
            "dc": round(1.5 / fos_s, 4) if fos_s > 0 else 999,
        })
        all_dc.append({
            "check": "Overturning (1.5/FOS)",
            "dc": round(1.5 / fos_o, 4) if fos_o > 0 else 999,
        })
        all_dc.append({"check": "Bearing Pressure", "dc": dc_bearing})

    if not all_dc:
        return None

    labels = [d["check"] for d in all_dc]
    dcs = [d["dc"] for d in all_dc]
    colors = [
        "#DC2626" if d > 1.0 else "#E3610F" if d > 0.85 else "#16A34A"
        for d in dcs
    ]

    fig = go.Figure(go.Bar(
        y=labels, x=dcs, orientation="h", marker_color=colors,
        text=[f"{d:.3f}" for d in dcs], textposition="outside",
    ))
    fig.add_vline(x=1.0, line_dash="dash", line_color="#DC2626",
                  annotation_text="Unity", annotation_position="top right")
    fig.update_layout(
        xaxis_title="D/C Ratio",
        yaxis=dict(autorange="reversed"),
        height=max(400, len(all_dc) * 38),
        width=800,
        margin=dict(l=10, r=60, t=30, b=40),
        xaxis=dict(range=[0, max(max(dcs) * 1.2, 1.3)] if dcs else [0, 1.3]),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(size=10),
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# MAIN REPORT GENERATOR
# ══════════════════════════════════════════════════════════════════════════════

def generate_html_report(session_state, gen_data, stress_results, checks,
                         rebar_stem, rebar_base, boq_data=None):
    """
    Generate a self-contained Mathcad Prime-styled HTML report.

    Parameters are identical to ``generate_report`` in report_generator.py.

    Returns
    -------
    str
        Complete HTML document string ready for browser display or download.
    """
    s = session_state
    out = []  # collect HTML fragments

    # ── Derived values used across sections ──
    fc_psi = s.get("fc", 4000.0)
    fy_ksi = s.get("fy", 60.0)
    fy_psi = fy_ksi * 1000.0
    Ec_psi = 57000.0 * math.sqrt(fc_psi)
    Ec_ksi = Ec_psi / 1000.0
    gamma_soil_pcf = s.get("soilUnitWt", 118.0)
    gamma_soil_kcf = gamma_soil_pcf / 1000.0
    gamma_w_pcf = 62.4
    gamma_w_kcf = 0.0624
    gamma_c_kcf = 0.150
    phi_deg = s.get("frictionAngle", 30.0)

    wh = s.get("wallHeight", 15.0)
    st_thick = s.get("stemThick", 1.5)
    bw = s.get("baseWidth", 10.0)
    bt = s.get("baseThick", 2.0)
    toe = s.get("toeLength", 3.0)
    heel = s.get("heelLength", 5.5)
    run_len = s.get("runLength", 5.0)
    mesh_sz = s.get("meshSize", 1.0)
    diff_head = s.get("diffHead", 0.0)
    bearing_cap = s.get("bearingCap", 3.0)
    K0 = s.get("k0", 0.5)
    Ka = s.get("ka", 0.33)
    Kp = s.get("kp", 3.0)

    proj_name = s.get("proj_name", "Project")
    client_name = s.get("proj_client", "")
    struct_type = s.get("struct_type", "Cantilever Wall")
    designed_by = s.get("proj_designed_by", "")
    checked_by = s.get("proj_checked_by", "")
    checked_date = s.get("proj_checked_date", "")
    reviewed_by = s.get("proj_reviewed_by", "")
    reviewed_date = s.get("proj_reviewed_date", "")
    today_str = date.today().strftime("%B %d, %Y")

    # Rebar lookups
    db_stem, Ab_stem = REBAR_DB.get(rebar_stem.get("size", 6), (0.75, 0.44))
    db_base, Ab_base = REBAR_DB.get(rebar_base.get("size", 6), (0.75, 0.44))
    As_stem = Ab_stem * (12.0 / rebar_stem.get("spacing", 9.0))
    As_base = Ab_base * (12.0 / rebar_base.get("spacing", 9.0))

    # figure counter
    fig_num = [1]  # mutable for nested helper

    def next_fig():
        n = fig_num[0]
        fig_num[0] += 1
        return n

    # ══════════════════════════════════════════════════════════════════
    # HTML HEAD
    # ══════════════════════════════════════════════════════════════════

    out.append("<!DOCTYPE html>")
    out.append('<html lang="en">')
    out.append("<head>")
    out.append('<meta charset="UTF-8">')
    out.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    out.append(f"<title>Structural Calculation Report - {_esc(proj_name)}</title>")
    out.append(f"<style>{_CSS}</style>")
    out.append("</head>")
    out.append("<body>")

    # ══════════════════════════════════════════════════════════════════
    # HEADER BLOCK
    # ══════════════════════════════════════════════════════════════════

    # Embed Arcadis logo as base64
    logo_b64 = ""
    try:
        import os as _os
        logo_path = _os.path.join(_os.path.dirname(__file__), "assets", "logo.png")
        if _os.path.exists(logo_path):
            with open(logo_path, "rb") as _lf:
                logo_b64 = base64.b64encode(_lf.read()).decode()
    except Exception:
        pass

    out.append('<div class="mc-header-block">')
    if logo_b64:
        out.append(f'<div class="mc-header-logo">'
                   f'<img src="data:image/png;base64,{logo_b64}" alt="Arcadis">'
                   f'</div>')
    out.append('<div class="mc-header-info">')
    out.append(f'<div class="mc-header-client">{_esc(client_name.upper())}</div>')
    out.append(f'<div class="mc-header-project">'
               f'{_esc(proj_name)} &mdash; {_esc(struct_type)}</div>')
    meta_parts = [f"Designed by: {_esc(designed_by)}"]
    if checked_by:
        meta_parts.append(
            f"Checked by: {_esc(checked_by)} ({_esc(checked_date)})"
        )
    if reviewed_by:
        meta_parts.append(
            f"Reviewed by: {_esc(reviewed_by)} ({_esc(reviewed_date)})"
        )
    out.append(f'<div class="mc-header-meta">{" | ".join(meta_parts)}</div>')
    out.append("</div>")  # mc-header-info
    out.append("</div>")  # mc-header-block

    # ══════════════════════════════════════════════════════════════════
    # SECTION 1: COVER / INTRODUCTION
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("1. Cover / Introduction"))
    out.append('<h1 style="text-align:center;">STRUCTURAL CALCULATION REPORT</h1>')
    out.append(
        '<h2 style="text-align:center; color:#444; font-weight:normal;">'
        'Retaining Wall Design</h2>'
    )

    # Project info table
    proj_rows = [
        ["Project Name", proj_name],
        ["Client", client_name],
        ["Location", s.get("proj_location", "")],
        ["Designed by", designed_by],
        ["Structure Type", struct_type],
        ["Date", today_str],
    ]
    out.append(_table(["Property", "Value"], proj_rows))

    # References
    out.append(_heading("References", 2))
    refs = [
        "ACI 350-06: Code Requirements for Environmental Engineering Concrete Structures",
        "EM 1110-2-2104: Strength Design for Reinforced-Concrete Hydraulic Structures",
        "EM 1110-2-2100: Stability Analysis of Concrete Structures",
        "ASCE 7-22: Minimum Design Loads for Buildings and Other Structures",
        "ACI 318-19: Building Code Requirements for Structural Concrete",
    ]
    out.append("<ul>")
    for r in refs:
        out.append(f"<li>{_esc(r)}</li>")
    out.append("</ul>")

    # ══════════════════════════════════════════════════════════════════
    # SECTION 2: MATERIAL PROPERTIES
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("2. Material Properties"))

    out.append(_assign("Density of Concrete:",
                       _var("\u03b3", sub="c"), _num(150), "pcf"))
    out.append(_assign("Density of Water:",
                       _var("\u03b3", sub="w"), _num(gamma_w_pcf), "pcf"))
    out.append(_assign("Density of Soil:",
                       _var("\u03b3", sub="soil"), _num(gamma_soil_pcf), "pcf"))

    out.append(_assign("Compressive Strength of Concrete:",
                       _var("f'", sub="c"), _num(fc_psi), "psi"))

    # Ec with square root
    out.append(_equation(
        "Modulus of Elasticity of Concrete:",
        _var("E", sub="c"),
        f'{_num(57000)}{_dot()}{_sqrt(_var("f\'", sub="c"))}',
        _fmt(round(Ec_psi, 0), 0),
        "psi",
    ))

    out.append(_assign("Yield Strength of Steel:",
                       _var("f", sub="y"), _num(fy_ksi), "ksi"))
    out.append(_assign("Modulus of Elasticity of Steel:",
                       _var("E", sub="s"), _num(int(ES)), "ksi"))

    out.append("<br>")

    out.append(_assign("At-rest earth pressure coefficient:",
                       _var("K", sub="0"), _num(K0), "", ref="[GER]"))
    out.append(_assign("Active earth pressure coefficient:",
                       _var("K", sub="a"), _num(Ka), "", ref="[GER]"))
    out.append(_assign("Passive earth pressure coefficient:",
                       _var("K", sub="p"), _num(Kp), "", ref="[GER]"))

    out.append("<br>")

    out.append(_assign("Flexure Strength Reduction Factor:",
                       _var("\u03c6", sub="f"), _num(PHI_F), "",
                       ref="[ACI 350-06 9.3.2.1]"))
    out.append(_assign("Shear Strength Reduction Factor:",
                       _var("\u03c6", sub="s"), _num(PHI_S), "",
                       ref="[ACI 350-06 9.3.2.3]"))
    out.append(_assign("Angle of internal friction:",
                       _var("\u03c6"), _num(phi_deg), "deg", ref="[GER]"))

    # ══════════════════════════════════════════════════════════════════
    # SECTION 3: DESIGN PARAMETERS
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("3. Design Parameters"))

    out.append(_assign("Wall Height:", _var("H"), _num(wh), "ft"))
    out.append(_assign("Stem Thickness:", _var("T", sub="ww"),
                       _num(st_thick),
                       f"ft  ({st_thick * 12:.1f} in)"))
    out.append(_assign("Base Width:", _var("B", sub="bs"), _num(bw), "ft"))
    out.append(_assign("Base Thickness:", _var("T", sub="bs"),
                       _num(bt),
                       f"ft  ({bt * 12:.1f} in)"))
    out.append(_assign("Toe Length:", _var("W", sub="ws"), _num(toe), "ft"))
    out.append(_assign("Heel Length:", _var("W", sub="ls"), _num(heel), "ft"))
    out.append(_assign("Run Length (Z):", _var("L"), _num(run_len), "ft"))
    out.append(_assign("FE Mesh Size:", _var("m"), _num(mesh_sz), "ft"))
    out.append(_assign("Differential Head:", _var("H", sub="w"),
                       _num(diff_head), "ft"))
    out.append(_assign("Allowable Bearing Capacity:", _var("SBC", sub="soil"),
                       _num(bearing_cap), "ksf"))

    out.append("<br>")

    # ══════════════════════════════════════════════════════════════════
    # SECTION 4: REINFORCEMENT CONFIGURATION
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("4. Reinforcement Configuration"))

    rebar_headers = ["Parameter", "Stem Wall", "Base Slab"]
    rebar_rows = [
        ["Bar Size",
         f"#{rebar_stem.get('size', 6)}",
         f"#{rebar_base.get('size', 6)}"],
        ["Bar Diameter (in)",
         _fmt(db_stem, 3), _fmt(db_base, 3)],
        ["Bar Area (in^2)",
         _fmt(Ab_stem, 3), _fmt(Ab_base, 3)],
        ["Spacing (in)",
         _fmt(rebar_stem.get("spacing", 9.0), 1),
         _fmt(rebar_base.get("spacing", 9.0), 1)],
        ["Cover - Pos Face (in)",
         _fmt(rebar_stem.get("cover_pos", 3.0), 1),
         _fmt(rebar_base.get("cover_pos", 3.0), 1)],
        ["Cover - Neg Face (in)",
         _fmt(rebar_stem.get("cover_neg", 3.0), 1),
         _fmt(rebar_base.get("cover_neg", 3.0), 1)],
        ["As Provided (in^2/ft)",
         _fmt(As_stem, 4), _fmt(As_base, 4)],
    ]
    out.append(_table(rebar_headers, rebar_rows))

    # ══════════════════════════════════════════════════════════════════
    # SECTION 5: GEOMETRY & FE MODEL
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("5. Geometry & Finite Element Model"))

    if gen_data:
        geo_info = gen_data.get("geometry", {})
        mesh_info = geo_info.get("mesh", {})

        geo_rows = [
            ["Total Nodes", str(geo_info.get("totalNodes", "N/A"))],
            ["Total Plates", str(geo_info.get("totalPlates", "N/A"))],
            ["Base Slab Plates", str(geo_info.get("basePlates", "N/A"))],
            ["Stem Wall Plates", str(geo_info.get("stemPlates", "N/A"))],
            ["Grid (nx x nz, base)",
             f"{mesh_info.get('nx', '')} x {mesh_info.get('nz', '')}"],
            ["Grid (ny x nz, stem)",
             f"{mesh_info.get('ny', '')} x {mesh_info.get('nz', '')}"],
            ["dx", f"{_fmt(mesh_info.get('dx'), 4)} ft"],
            ["dy", f"{_fmt(mesh_info.get('dy'), 4)} ft"],
            ["dz", f"{_fmt(mesh_info.get('dz'), 4)} ft"],
        ]
        out.append(_table(["Property", "Value"], geo_rows))

        # 3D Mesh
        out.append(_heading("3D Finite Element Mesh", 2))
        mesh_fig = _build_mesh_figure(gen_data)
        if mesh_fig is not None:
            out.append(_figure(
                mesh_fig,
                f"Figure {next_fig()}: 3D Finite Element Mesh Preview",
                width=900, height=500,
            ))
        else:
            out.append(_text("3D mesh data not available."))

        # Wall cross-section
        out.append(_heading("Wall Cross-Section", 2))
        try:
            out.append(_figure(
                draw_wall_section(s),
                f"Figure {next_fig()}: Wall Cross-Section with Dimensions",
                width=800, height=500,
            ))
        except Exception:
            out.append(_text("Cross-section diagram could not be generated."))
    else:
        out.append(_text("Model geometry data not available."))

    # ══════════════════════════════════════════════════════════════════
    # SECTION 6: LOAD CASES
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("6. Load Cases"))

    if gen_data and gen_data.get("loads"):
        loads = gen_data["loads"]
        load_headers = ["LC #", "Title", "Total Force (kip)"]
        load_rows = []
        for lc in loads:
            lc_num = lc.get("loadCase", "")
            title = lc.get("title", "")
            force = lc.get("totalForce", "")
            force_str = (_fmt(force, 2)
                         if isinstance(force, (int, float))
                         else str(force))
            load_rows.append([str(lc_num), title, force_str])
        out.append(_table(load_headers, load_rows))
    else:
        out.append(_text("Load case data not available."))

    out.append("<br>")

    # Load Calculations
    out.append(_heading("Load Calculations", 2))

    P_hyd_base = gamma_w_kcf * diff_head
    P_e_base = K0 * gamma_soil_kcf * wh

    out.append(_bold_text("DL - Dead Load:"))
    out.append(_text(
        "Self weight is computed by the STAAD program for all modelled elements."
    ))

    out.append(_bold_text("HS - Hydrostatic Pressure:"))
    out.append(_equation(
        "Hydrostatic pressure at base of wall:",
        _var("P", sub="hyd"),
        f'{_var("\u03b3", sub="w")}{_dot()}{_var("H", sub="w")}',
        _fmt(round(P_hyd_base, 4), 4), "ksf",
    ))

    out.append(_bold_text("EH - Earth Pressure (At-Rest):"))
    out.append(_equation(
        "Earth pressure at base of wall:",
        _var("P", sub="e"),
        f'{_var("K", sub="0")}{_dot()}{_var("\u03b3", sub="s")}{_dot()}{_var("H")}',
        _fmt(round(P_e_base, 4), 4), "ksf",
    ))

    out.append(_bold_text("U - Uplift Pressure:"))
    out.append(_equation(
        "Uplift pressure:",
        _var("P", sub="u"),
        f'{_var("\u03b3", sub="w")}{_dot()}{_var("H", sub="w")}',
        _fmt(round(P_hyd_base, 4), 4), "ksf",
    ))

    # ══════════════════════════════════════════════════════════════════
    # SECTION 7: LOAD COMBINATIONS
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("7. Load Combinations (USACE EM 1110-2-2104)"))

    if gen_data and gen_data.get("combinations"):
        combos = gen_data["combinations"]
        combo_list = combos.get("combinations", [])
        combo_headers = ["ID", "Name", "Factor Expression"]
        combo_rows = []
        for c in combo_list:
            factor_str = "  ".join(
                f"LC{k} x {v}" for k, v in c.get("factors", {}).items()
            )
            combo_rows.append([
                str(c.get("id", "")), c.get("name", ""), factor_str
            ])
        out.append(_table(combo_headers, combo_rows))
        out.append(_text(
            f"Total combinations: {combos.get('count', len(combo_list))}"
        ))
    else:
        out.append(_text("Load combination data not available."))

    # ══════════════════════════════════════════════════════════════════
    # SECTION 8: LOAD DIAGRAMS
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("8. Load Diagrams"))

    for diagram_name, diagram_func in [
        ("Earth Pressure Distribution", draw_earth_pressure_diagram),
        ("Hydrostatic Pressure Distribution", draw_hydrostatic_diagram),
        ("Combined Load Diagram", draw_combined_load_diagram),
    ]:
        try:
            out.append(_figure(
                diagram_func(s),
                f"Figure {next_fig()}: {diagram_name}",
                width=800, height=450,
            ))
        except Exception:
            out.append(_text(f"{diagram_name} could not be generated."))

    # ══════════════════════════════════════════════════════════════════
    # SECTION 9: ANALYSIS RESULTS
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("9. Analysis Results - Plate Stresses"))

    if stress_results:
        for label, key in [("STEMWALL", "stem"), ("BASESLAB", "base")]:
            data = stress_results.get(key, {})
            summary = data.get("summary", {})
            load_cases = data.get("load_cases", [])
            plates = data.get("plates", [])

            out.append(_heading(f"{label} ({len(plates)} plates)", 2))

            if not summary or not load_cases:
                out.append(_text(
                    f"No stress results available for {label}."
                ))
                continue

            stress_keys = [
                "Max SQX", "Min SQX", "Max MX", "Min MX", "Max MY", "Min MY"
            ]
            headers = ["LC"] + stress_keys
            rows = []
            for lc in load_cases:
                lc_data = summary.get(lc, {})
                row = [str(lc)]
                for sk in stress_keys:
                    row.append(_fmt(lc_data.get(sk, 0.0), 4))
                rows.append(row)
            out.append(_table(headers, rows))
    else:
        out.append(_text(
            "Stress results not available. Analysis may not have been run."
        ))

    out.append(_page_break())

    # ══════════════════════════════════════════════════════════════════
    # SECTION 10: STABILITY CHECKS
    # ══════════════════════════════════════════════════════════════════

    out.append(_section("10. Stability Checks (EM 1110-2-2100)"))

    stab = checks.get("stability", {})
    forces = stab.get("forces", {})

    # -- Lateral Forces --
    out.append(_heading("Lateral Forces", 2))

    out.append(_equation(
        "Hydrostatic force:",
        _var("P", sub="w"),
        _frac(
            f'{_var("\u03b3", sub="w")}{_dot()}{_var("H", sub="w", sup="2")}',
            _num(2),
        ),
        _fmt(round(forces.get("Pw", 0), 4), 4),
        "kip/ft",
    ))

    out.append(_equation(
        "Earth pressure force:",
        _var("P", sub="e"),
        _frac(
            f'{_var("K", sub="0")}{_dot()}{_var("\u03b3", sub="s")}{_dot()}{_var("H", sup="2")}',
            _num(2),
        ),
        _fmt(round(forces.get("Pe", 0), 4), 4),
        "kip/ft",
    ))

    # -- Vertical Forces --
    out.append(_heading("Vertical Forces (Self-Weight)", 2))

    out.append(_equation(
        "Weight of base slab:",
        _var("W", sub="slab"),
        f'{_var("\u03b3", sub="c")}{_dot()}{_var("B")}{_dot()}{_var("T", sub="bs")}',
        _fmt(round(forces.get("W_slab", 0), 4), 4),
        "kip/ft",
    ))

    out.append(_equation(
        "Weight of stem wall:",
        _var("W", sub="stem"),
        f'{_var("\u03b3", sub="c")}{_dot()}{_var("T", sub="ww")}{_dot()}{_var("H")}',
        _fmt(round(forces.get("W_stem", 0), 4), 4),
        "kip/ft",
    ))

    out.append(_equation(
        "Total self-weight:",
        _var("W"),
        f'{_var("W", sub="slab")} {_op("+")} {_var("W", sub="stem")}',
        _fmt(round(forces.get("W", 0), 4), 4),
        "kip/ft",
    ))

    # -- Overturning Moments --
    out.append(_heading("Overturning Moments (about toe)", 2))

    out.append(_equation(
        "Overturning moment:",
        _var("M", sub="o"),
        (f'{_var("P", sub="w")}{_dot()}'
         f'{_frac(_var("H", sub="w"), _num(3))}'
         f' {_op("+")} '
         f'{_var("P", sub="e")}{_dot()}'
         f'{_frac(_var("H"), _num(3))}'),
        _fmt(round(forces.get("Mo", 0), 4), 4),
        "kip\u00b7ft/ft",
    ))

    # -- Resisting Moments --
    out.append(_heading("Resisting Moments (about toe)", 2))

    out.append(_equation(
        "Resisting moment:",
        _var("M", sub="r"),
        (f'{_var("W", sub="slab")}{_dot()}'
         f'{_frac(_var("B"), _num(2))}'
         f' {_op("+")} '
         f'{_var("W", sub="stem")}{_dot()}{_var("toe")}'),
        _fmt(round(forces.get("Mr", 0), 4), 4),
        "kip\u00b7ft/ft",
    ))

    # -- Factor of Safety --
    out.append(_heading("Factor of Safety", 2))

    fos_s = stab.get("fos_sliding", 0)
    fos_o = stab.get("fos_overturning", 0)
    q_max = stab.get("q_max", 0)
    dc_b = stab.get("dc_bearing", 0)
    eccentricity = stab.get("eccentricity", 0)
    kern = stab.get("kern", 0)
    res_loc = stab.get("resultant_location", "")
    res_dist = stab.get("resultant_distance", 0)

    fos_s_status = "pass" if fos_s >= 1.5 else "fail"
    out.append(_equation(
        "FOS (sliding):",
        _var("FOS", sub="sliding"),
        _frac(
            f'{_var("W")}{_dot()}tan{_paren(_var("\u03c6"))}',
            f'{_var("P", sub="w")} {_op("+")} {_var("P", sub="e")}',
        ),
        _fmt(round(fos_s, 4), 4),
        ("\u2265 1.5  OK" if fos_s >= 1.5 else "< 1.5  NG"),
        status=fos_s_status,
    ))

    fos_o_status = "pass" if fos_o >= 1.5 else "fail"
    out.append(_equation(
        "FOS (overturning):",
        _var("FOS", sub="ot"),
        _frac(_var("M", sub="r"), _var("M", sub="o")),
        _fmt(round(fos_o, 4), 4),
        ("\u2265 1.5  OK" if fos_o >= 1.5 else "< 1.5  NG"),
        status=fos_o_status,
    ))

    # -- Bearing Pressure --
    out.append(_heading("Bearing Pressure", 2))

    out.append(_equation(
        "Resultant distance from toe:",
        _var("x", sub="R"),
        _frac(
            f'{_var("M", sub="r")} {_op("\u2212")} {_var("M", sub="o")}',
            _var("W"),
        ),
        _fmt(round(res_dist, 4), 4), "ft",
    ))

    out.append(_equation(
        "Eccentricity:",
        _var("e"),
        f'{_frac(_var("B"), _num(2))} {_op("\u2212")} {_var("x", sub="R")}',
        _fmt(round(eccentricity, 4), 4), "ft",
    ))

    out.append(_equation(
        "Kern:",
        _var("kern"),
        _frac(_var("B"), _num(6)),
        _fmt(round(kern, 4), 4), "ft",
    ))

    out.append(_assign("Maximum bearing pressure:",
                       _var("q", sub="max"),
                       _num(round(q_max, 4)), "ksf"))
    out.append(_assign("Allowable bearing pressure:",
                       _var("q", sub="allow"),
                       _num(bearing_cap), "ksf"))

    bearing_status = "pass" if dc_b <= 1.0 else "fail"
    out.append(_equation(
        "Bearing D/C:",
        _var("D/C"),
        _frac(_var("q", sub="max"), _var("q", sub="allow")),
        _fmt(round(dc_b, 4), 4),
        ("\u2264 1.0  OK" if dc_b <= 1.0 else "> 1.0  NG"),
        status=bearing_status,
    ))

    out.append(_text(f"Resultant location: {_esc(res_loc)}"))

    # Stability summary table
    stab_summary_rows = [
        ["FOS Sliding", _fmt(fos_s, 4), ">= 1.5",
         "PASS" if fos_s >= 1.5 else "FAIL"],
        ["FOS Overturning", _fmt(fos_o, 4), ">= 1.5",
         "PASS" if fos_o >= 1.5 else "FAIL"],
        ["Bearing Pressure (ksf)", _fmt(q_max, 4),
         f"<= {bearing_cap:.2f}",
         "PASS" if dc_b <= 1.0 else "FAIL"],
        ["Resultant", res_loc[:40], "Within Kern",
         "PASS" if "Kern" in res_loc else "CHECK"],
    ]
    out.append(_table(
        ["Check", "Value", "Criteria", "Status"], stab_summary_rows
    ))

    # Pass / Fail boxes for stability
    for row in stab_summary_rows:
        status_str = row[3]
        if status_str in ("PASS", "FAIL"):
            out.append(_check_box(status_str, f"{row[0]}: {status_str}"))
            out.append("<br>")

    # Stability diagrams
    out.append(_heading("Stability Force Diagram", 2))
    try:
        out.append(_figure(
            draw_stability_force_diagram(s, checks),
            f"Figure {next_fig()}: Stability Force Diagram",
            width=900, height=550,
        ))
    except Exception:
        out.append(_text("Stability force diagram could not be generated."))

    out.append(_heading("Bearing Pressure Distribution", 2))
    try:
        out.append(_figure(
            draw_bearing_pressure_diagram(s, checks),
            f"Figure {next_fig()}: Bearing Pressure Distribution",
            width=900, height=550,
        ))
    except Exception:
        out.append(_text(
            "Bearing pressure diagram could not be generated."
        ))

    # Stem shear & moment diagrams
    out.append(_heading("Stem Wall \u2014 Shear & Moment Diagrams", 2))
    for diag_name, diag_func in [
        ("Shear Diagram", draw_stem_shear_diagram),
        ("Moment Diagram", draw_stem_moment_diagram),
    ]:
        try:
            out.append(_figure(
                diag_func(s),
                f"Figure {next_fig()}: Stem Wall {diag_name}",
                width=800, height=400,
            ))
        except Exception:
            out.append(_text(
                f"Stem wall {diag_name.lower()} could not be generated."
            ))

    # Base slab shear & moment diagrams
    out.append(_heading("Base Slab \u2014 Shear & Moment Diagrams", 2))
    for diag_name, diag_func in [
        ("Shear Diagram", draw_base_shear_diagram),
        ("Moment Diagram", draw_base_moment_diagram),
    ]:
        try:
            out.append(_figure(
                diag_func(s, checks),
                f"Figure {next_fig()}: Base Slab {diag_name}",
                width=800, height=400,
            ))
        except Exception:
            out.append(_text(
                f"Base slab {diag_name.lower()} could not be generated."
            ))

    out.append(_page_break())

    # ══════════════════════════════════════════════════════════════════
    # SECTIONS 11-14: PER-GROUP DESIGN CHECKS
    # ══════════════════════════════════════════════════════════════════

    section_counter = 11
    for group_label, rebar_cfg in [("STEMWALL", rebar_stem),
                                    ("BASESLAB", rebar_base)]:
        grp = checks.get(group_label, {})
        if not grp:
            continue

        rebar_info = grp.get("rebar", {})
        gov = grp.get("governing_stresses", {})
        thickness_key = ("stemThick" if group_label == "STEMWALL"
                         else "baseThick")
        thickness_ft = s.get(thickness_key, 1.5)
        thickness_in = thickness_ft * 12.0

        bar_size = rebar_cfg.get("size", 6)
        db_in, Ab_in2 = REBAR_DB.get(bar_size, (0.75, 0.44))
        spacing_in = rebar_cfg.get("spacing", 9.0)
        cover_pos = rebar_cfg.get("cover_pos", 3.0)
        cover_neg = rebar_cfg.get("cover_neg", 3.0)
        As_prov_group = Ab_in2 * (12.0 / spacing_in)

        out.append(_section(
            f"{section_counter}. {group_label} Design"
        ))
        section_counter += 1

        # ── SHEAR DESIGN ──
        out.append(_heading(
            "Shear Design (ACI 350-06 Sec. 11.3)", 2
        ))
        out.append(_text(
            f"Section: {thickness_ft:.2f} ft ({thickness_in:.1f} in) thick, "
            f"#{bar_size} @ {spacing_in:.1f}\" o.c., cover = {cover_pos:.1f}\""
        ))

        sh = grp.get("shear", {})
        d_val = sh.get("d", 0)
        Vu = sh.get("Vu", 0)
        Vc = sh.get("Vc", 0)
        phi_Vc = sh.get("phi_Vc", 0)
        dc_shear = sh.get("dc_ratio", 0)

        out.append(_equation(
            "Effective depth:",
            _var("d"),
            f'{_var("h")} {_op("\u2212")} cover {_op("\u2212")} '
            f'{_num(1.5)}{_dot()}{_var("d", sub="b")}',
            _fmt(round(d_val, 4), 4), "in",
        ))

        out.append(_equation(
            "Factored shear demand:",
            _var("V", sub="u"),
            f'{_var("SQ", sub="gov")}{_dot()}{_var("h")}{_dot()}{_var("b")}',
            _fmt(round(Vu, 4), 4), "kip",
        ))

        out.append(_equation(
            "Concrete shear capacity:",
            _var("V", sub="c"),
            _frac(
                f'{_num(2)}{_dot()}{_sqrt(_var("f\'", sub="c"))}'
                f'{_dot()}{_var("b")}{_dot()}{_var("d")}',
                _num(1000),
            ),
            _fmt(round(Vc, 4), 4), "kip",
        ))

        out.append(_equation(
            "Design shear capacity:",
            _var("\u03c6V", sub="c"),
            f'{_num(PHI_S)}{_dot()}{_var("V", sub="c")}',
            _fmt(round(phi_Vc, 4), 4), "kip",
        ))

        shear_status = "pass" if dc_shear <= 1.0 else "fail"
        out.append(_equation(
            "Shear D/C:",
            _var("D/C"),
            _frac(_var("V", sub="u"), _var("\u03c6V", sub="c")),
            _fmt(round(dc_shear, 4), 4),
            ("\u2264 1.0  OK" if dc_shear <= 1.0 else "> 1.0  NG"),
            status=shear_status,
        ))
        out.append(_check_box(sh.get("status", "FAIL"),
                              f"Shear: {sh.get('status', 'FAIL')}"))

        # ── FLEXURAL DESIGN ──
        out.append(_heading(
            "Flexural Design (ACI 350-06 Sec. 10.2/10.3)", 2
        ))

        out.append(_equation(
            "Steel area provided:",
            _var("A", sub="s"),
            f'{_var("A", sub="b")}{_dot()}'
            f'{_frac(_num(12), _var("s"))}',
            _fmt(round(As_prov_group, 4), 4),
            "in\u00b2/ft",
        ))

        # Summary table
        flex_headers = [
            "Direction", "Mu (kip-ft)", "As (in^2)", "a (in)",
            "phi*Mn (kip-ft)", "D/C", "Status",
        ]
        flex_rows = []
        for direction, key in [("Mx+", "flexure_mx_pos"),
                               ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"),
                               ("My-", "flexure_my_neg")]:
            fr = grp.get(key, {})
            flex_rows.append([
                direction,
                _fmt(fr.get("Mu", 0), 4),
                _fmt(fr.get("As", 0), 4),
                _fmt(fr.get("a", 0), 4),
                _fmt(fr.get("phi_Mn", 0), 4),
                _fmt(fr.get("dc_ratio", 0), 4),
                fr.get("status", "N/A"),
            ])
        out.append(_table(flex_headers, flex_rows))

        # Full equations per direction
        for direction, key in [("Mx+", "flexure_mx_pos"),
                               ("Mx\u2212", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"),
                               ("My\u2212", "flexure_my_neg")]:
            fr = grp.get(key, {})
            if not fr:
                continue

            Mu = fr.get("Mu", 0)
            a_val = fr.get("a", 0)
            Mn_val = fr.get("Mn", 0)
            phi_Mn = fr.get("phi_Mn", 0)
            dc_flex = fr.get("dc_ratio", 0)
            d_flex = fr.get("d", 0)

            out.append(_bold_text(f"Direction: {direction}"))

            out.append(_equation(
                "Effective depth:",
                _var("d"),
                f'{_var("h")} {_op("\u2212")} cover {_op("\u2212")} '
                f'{_num(1.5)}{_dot()}{_var("d", sub="b")}',
                _fmt(round(d_flex, 4), 4), "in",
            ))

            out.append(_equation(
                "Compression block depth:",
                _var("a"),
                _frac(
                    f'{_var("A", sub="s")}{_dot()}{_var("f", sub="y")}',
                    f'{_num(0.85)}{_dot()}{_var("f\'", sub="c")}{_dot()}{_var("b")}',
                ),
                _fmt(round(a_val, 4), 4), "in",
            ))

            out.append(_equation(
                "Nominal moment:",
                _var("M", sub="n"),
                _frac(
                    (f'{_var("A", sub="s")}{_dot()}{_var("f", sub="y")}{_dot()}'
                     f'{_paren(_var("d") + _op("\u2212") + _frac(_var("a"), _num(2)))}'),
                    _num(12000),
                ),
                _fmt(round(Mn_val, 4), 4), "kip\u00b7ft",
            ))

            out.append(_equation(
                "Design moment capacity:",
                _var("\u03c6M", sub="n"),
                f'{_num(PHI_F)}{_dot()}{_var("M", sub="n")}',
                _fmt(round(phi_Mn, 4), 4), "kip\u00b7ft",
            ))

            flex_status = "pass" if dc_flex <= 1.0 else "fail"
            out.append(_equation(
                "Flexure D/C:",
                _var("D/C"),
                _frac(_var("M", sub="u"), _var("\u03c6M", sub="n")),
                _fmt(round(dc_flex, 4), 4),
                ("\u2264 1.0  OK" if dc_flex <= 1.0 else "> 1.0  NG"),
                status=flex_status,
            ))
            out.append(
                _check_box(fr.get("status", "FAIL"),
                           f"{direction}: {fr.get('status', 'FAIL')}")
            )
            out.append("<br>")

        # ── MINIMUM REINFORCEMENT ──
        out.append(_heading(
            "Minimum Reinforcement (ACI 350-06 Sec. 7.12 / 10.5)", 2
        ))

        mr = grp.get("min_rebar", {})
        As_shrinkage = mr.get("As_shrinkage", 0)
        As_mcr = mr.get("As_mcr", 0)
        As_min = mr.get("As_min", 0)
        As_prov_mr = mr.get("As_provided", 0)
        Mcr_kft = mr.get("Mcr_kip_ft", 0)

        fr_psi = 7.5 * math.sqrt(fc_psi)
        Ig = 12.0 * thickness_in ** 3 / 12.0
        yt = thickness_in / 2.0

        out.append(_equation(
            "Shrinkage reinforcement:",
            _var("A", sub="s,shrink"),
            f'{_num(0.0018)}{_dot()}{_var("b")}{_dot()}{_var("h")}',
            _fmt(round(As_shrinkage, 4), 4), "in\u00b2/ft",
        ))

        out.append(_equation(
            "Modulus of rupture:",
            _var("f", sub="r"),
            f'{_num(7.5)}{_dot()}{_sqrt(_var("f\'", sub="c"))}',
            _fmt(round(fr_psi, 2), 2), "psi",
        ))

        out.append(_equation(
            "Gross moment of inertia:",
            _var("I", sub="g"),
            _frac(
                f'{_var("b")}{_dot()}{_var("h", sup="3")}',
                _num(12),
            ),
            _fmt(round(Ig, 2), 2), "in\u2074",
        ))

        out.append(_equation(
            "Cracking moment:",
            _var("M", sub="cr"),
            _frac(
                f'{_var("f", sub="r")}{_dot()}{_var("I", sub="g")}',
                _var("y", sub="t"),
            ),
            _fmt(round(Mcr_kft, 4), 4), "kip\u00b7ft",
        ))

        out.append(_equation(
            "Minimum reinforcement:",
            _var("A", sub="s,min"),
            f'max({_var("A", sub="s,shrink")}, {_var("A", sub="s,mcr")})',
            _fmt(round(As_min, 4), 4), "in\u00b2/ft",
        ))

        out.append(_assign(
            "Reinforcement provided:",
            _var("A", sub="s,prov"),
            _num(round(As_prov_mr, 4)),
            "in\u00b2/ft",
        ))

        mr_status = mr.get("status", "N/A")
        check_sym = "\u2265" if As_prov_mr >= As_min else "<"
        out.append(_text(
            f"Check: A<sub>s,provided</sub> {check_sym} A<sub>s,min</sub>"
        ))
        out.append(_check_box(mr_status, f"Min Rebar: {mr_status}"))

        # ── CRACK WIDTH ──
        out.append(_heading(
            "Crack Width Check (ACI 350-06 Sec. 10.6)", 2
        ))

        crack_headers = [
            "Direction", "Ms (kip-ft)", "fs (ksi)", "dc (in)",
            "A (in^2)", "Zs", "Zs Limit", "Status",
        ]
        crack_rows = []
        for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
            cw = grp.get(key, {})
            crack_rows.append([
                dir_label,
                _fmt(cw.get("Ms_kip_ft", 0), 4),
                _fmt(cw.get("fs_ksi", 0), 4),
                _fmt(cw.get("dc", 0), 4),
                _fmt(cw.get("A", 0), 4),
                _fmt(cw.get("Zs", 0), 4),
                _fmt(cw.get("Zs_limit", ZS_LIMIT_NORMAL), 1),
                cw.get("status", "N/A"),
            ])
        out.append(_table(crack_headers, crack_rows))

        for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
            cw = grp.get(key, {})
            if not cw:
                continue

            out.append(_bold_text(
                f"Crack Width Calculation ({dir_label} direction):"
            ))

            n_val = cw.get("n", 0)
            k_val = cw.get("k", 0)
            j_val = cw.get("j", 0)
            fs_ksi = cw.get("fs_ksi", 0)
            dc_val = cw.get("dc", 0)
            A_val = cw.get("A", 0)
            Zs_val = cw.get("Zs", 0)
            Zs_lim = cw.get("Zs_limit", ZS_LIMIT_NORMAL)

            out.append(_equation(
                "Modular ratio:",
                _var("n"),
                _frac(_var("E", sub="s"), _var("E", sub="c")),
                _fmt(round(n_val, 4), 4), "",
            ))

            out.append(_assign(
                "Neutral axis ratio:",
                _var("k"), _num(round(k_val, 4)), "",
            ))

            out.append(_equation(
                "Lever arm ratio:",
                _var("j"),
                f'{_num(1)} {_op("\u2212")} '
                f'{_frac(_var("k"), _num(3))}',
                _fmt(round(j_val, 4), 4), "",
            ))

            out.append(_equation(
                "Steel stress:",
                _var("f", sub="s"),
                _frac(
                    _var("M", sub="s"),
                    f'{_var("A", sub="s")}{_dot()}{_var("j")}{_dot()}{_var("d")}',
                ),
                _fmt(round(fs_ksi, 4), 4), "ksi",
            ))

            out.append(_equation(
                "Effective cover:",
                _var("d", sub="c"),
                f'cover {_op("+")} '
                f'{_frac(_var("d", sub="b"), _num(2))}',
                _fmt(round(dc_val, 4), 4), "in",
            ))

            out.append(_equation(
                "Effective tension area:",
                _var("A"),
                f'{_num(2)}{_dot()}{_var("d", sub="c")}{_dot()}{_var("s")}',
                _fmt(round(A_val, 4), 4), "in\u00b2",
            ))

            out.append(_equation(
                "Crack width parameter:",
                _var("Z", sub="s"),
                (f'{_var("f", sub="s")}{_dot()}'
                 f'{_paren(_var("d", sub="c") + _dot() + _var("A"))}'
                 f'<sup>1/3</sup>'),
                _fmt(round(Zs_val, 4), 4), "kip/in",
                ref=f"[Limit = {Zs_lim:.0f}]",
            ))

            cw_status = cw.get("status", "N/A")
            check_sym = "\u2264" if Zs_val <= Zs_lim else ">"
            out.append(_text(
                f"Check: Z<sub>s</sub> = {_fmt(Zs_val, 2)} "
                f"{check_sym} {Zs_lim:.0f}"
            ))
            out.append(_check_box(
                cw_status, f"Crack {dir_label}: {cw_status}"
            ))
            out.append("<br>")

        out.append(_page_break())

    # ══════════════════════════════════════════════════════════════════
    # SECTION 15: D/C SUMMARY
    # ══════════════════════════════════════════════════════════════════

    out.append(_section(f"{section_counter}. Demand-to-Capacity Summary"))
    section_counter += 1

    dc_fig = _build_dc_chart(checks)
    if dc_fig is not None:
        out.append(_figure(
            dc_fig,
            f"Figure {next_fig()}: Demand-to-Capacity Ratio Summary",
            width=800,
            height=max(400, 38 * 13),
        ))

    out.append(_heading("Summary Table", 2))

    summary_headers = ["Check", "D/C Ratio", "Status"]
    summary_rows = []

    for label in ["STEMWALL", "BASESLAB"]:
        grp = checks.get(label, {})
        sh = grp.get("shear", {})
        summary_rows.append([
            f"{label} Shear",
            _fmt(sh.get("dc_ratio", 0), 4),
            sh.get("status", "N/A"),
        ])

        for direction, key in [("Mx+", "flexure_mx_pos"),
                               ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"),
                               ("My-", "flexure_my_neg")]:
            fr = grp.get(key, {})
            summary_rows.append([
                f"{label} Flexure {direction}",
                _fmt(fr.get("dc_ratio", 0), 4),
                fr.get("status", "N/A"),
            ])

        mr = grp.get("min_rebar", {})
        summary_rows.append([
            f"{label} Min Rebar",
            f"As={_fmt(mr.get('As_provided', 0), 4)} vs "
            f"{_fmt(mr.get('As_min', 0), 4)}",
            mr.get("status", "N/A"),
        ])

        for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
            cw = grp.get(key, {})
            summary_rows.append([
                f"{label} Crack {dir_label}",
                f"Zs={_fmt(cw.get('Zs', 0), 2)}",
                cw.get("status", "N/A"),
            ])

    # Stability rows
    summary_rows.append([
        "Sliding FOS", _fmt(stab.get("fos_sliding", 0), 4),
        "PASS" if stab.get("fos_sliding", 0) >= 1.5 else "FAIL",
    ])
    summary_rows.append([
        "Overturning FOS", _fmt(stab.get("fos_overturning", 0), 4),
        "PASS" if stab.get("fos_overturning", 0) >= 1.5 else "FAIL",
    ])
    summary_rows.append([
        "Bearing Pressure", _fmt(stab.get("dc_bearing", 0), 4),
        "PASS" if stab.get("dc_bearing", 0) <= 1.0 else "FAIL",
    ])

    out.append(_table(summary_headers, summary_rows))

    out.append(_page_break())

    # ══════════════════════════════════════════════════════════════════
    # SECTION: QUANTITY ESTIMATE
    # ══════════════════════════════════════════════════════════════════

    if boq_data:
        out.append(_section(f"{section_counter}. Quantity Estimate"))
        section_counter += 1

        conc = boq_data.get("concrete", {})
        reb = boq_data.get("rebar", {})
        form = boq_data.get("formwork", {})
        cost = boq_data.get("cost_summary", {})

        out.append(_bold_text("Material Quantities"))
        qty_rows = [
            ["Structural Concrete (4000 psi)",
             f"{conc.get('structural_cy', 0):.1f}", "CY"],
            ["Lean Concrete / Mud Mat",
             f"{conc.get('mudmat_cy', 0):.2f}", "CY"],
            ["Total Concrete (incl. waste)",
             f"{conc.get('total_cy', 0):.1f}", "CY"],
            ["Reinforcement",
             f"{reb.get('total_tons', 0):.3f}", "tons"],
            ["Formwork",
             f"{form.get('total_sf', 0):.0f}", "SF"],
        ]
        out.append(_table(["Item", "Quantity", "Unit"], qty_rows))

        if cost.get("items"):
            out.append(_bold_text("Itemized Cost Breakdown"))
            cost_rows = []
            for item in cost["items"]:
                cost_rows.append([
                    item["category"],
                    item["item"],
                    f"{item['qty']:.2f}",
                    item["unit"],
                    f"${item['unit_cost']:,.2f}",
                    f"${item['total']:,.2f}",
                ])
            out.append(_table(
                ["Category", "Item", "Qty", "Unit", "Unit Cost", "Total"],
                cost_rows,
            ))

        if cost.get("subtotals"):
            out.append(_bold_text("Subtotals by Category"))
            sub_rows = [
                [cat, f"${amt:,.0f}"]
                for cat, amt in cost["subtotals"].items()
            ]
            out.append(_table(["Category", "Amount"], sub_rows))

        grand = cost.get("grand_total", 0)
        out.append(_text(f"<strong>Grand Total: ${grand:,.0f}</strong>"))
        if cost.get("cost_per_lf"):
            out.append(_text(
                f"Cost per linear foot: ${cost['cost_per_lf']:,.2f}/LF"
            ))

        if reb.get("schedule"):
            out.append(_bold_text("Rebar Schedule"))
            sched_rows = []
            for item in reb["schedule"]:
                sched_rows.append([
                    item["mark"],
                    item["size"],
                    f"{item['length_ft']:.1f}",
                    str(item["qty"]),
                    item["shape"],
                    item["location"],
                    f"{item['weight_lb']:.1f}",
                ])
            out.append(_table(
                ["Mark", "Size", "Length (ft)", "Qty",
                 "Shape", "Location", "Weight (lb)"],
                sched_rows,
            ))

        out.append(_page_break())

    # ══════════════════════════════════════════════════════════════════
    # SECTION: CONCLUSION
    # ══════════════════════════════════════════════════════════════════

    out.append(_section(f"{section_counter}. Conclusion"))

    pass_count = sum(1 for r in summary_rows if r[2] == "PASS")
    fail_count = sum(1 for r in summary_rows if r[2] == "FAIL")
    check_count = sum(1 for r in summary_rows
                      if r[2] not in ("PASS", "FAIL"))
    total_checks = len(summary_rows)

    out.append(_text(f"Total design checks performed: {total_checks}"))
    out.append(_text(f"Checks passing: {pass_count}"))
    if fail_count > 0:
        out.append(_text(f"Checks failing: {fail_count}"))
    if check_count > 0:
        out.append(_text(f"Checks requiring review: {check_count}"))

    if fail_count == 0 and check_count == 0:
        out.append(_check_box("PASS", "ALL CHECKS PASS"))
        out.append(_text(
            f"The {struct_type} as designed satisfies all "
            f"strength, serviceability, and stability requirements per "
            f"ACI 350-06, EM 1110-2-2104, and EM 1110-2-2100."
        ))
    elif fail_count == 0:
        out.append(_check_box("PASS", "PASSES WITH ITEMS TO REVIEW"))
        out.append(_text(
            f"The {struct_type} passes all critical "
            f"design checks. {check_count} item(s) flagged for "
            f"engineering review."
        ))
    else:
        out.append(_check_box("FAIL",
                              "DESIGN DOES NOT SATISFY ALL CHECKS"))
        out.append(_text(
            f"The {struct_type} fails {fail_count} of "
            f"{total_checks} design checks. Revisions to geometry, "
            f"reinforcement, or loading are required."
        ))

        out.append(_bold_text("Failing checks:"))
        out.append("<ul>")
        for r in summary_rows:
            if r[2] == "FAIL":
                out.append(f"<li>{_esc(r[0])}: {_esc(r[1])}</li>")
        out.append("</ul>")

    out.append("<br>")

    out.append(_bold_text("Design Codes Applied:"))
    code_rows = [
        ["Design Code", s.get("designCode", "USACE EM 1110-2-2104")],
        ["Load Code", s.get("loadCode", "ASCE 7-22")],
        ["Concrete Code", s.get("concreteCode", "ACI 318-19")],
    ]
    out.append(_table(["Standard", "Code"], code_rows))

    # Signature block
    out.append('<div class="sig-block">')
    out.append('<div>')
    out.append('<div class="sig-line">Prepared by:</div>')
    out.append(f'<div class="mc-text">{_esc(designed_by)}</div>')
    out.append("</div>")
    out.append('<div>')
    out.append('<div class="sig-line">Reviewed by:</div>')
    out.append(f'<div class="mc-text">{_esc(reviewed_by)}</div>')
    out.append("</div>")
    out.append("</div>")

    # ══════════════════════════════════════════════════════════════════
    # FOOTER
    # ══════════════════════════════════════════════════════════════════

    out.append('<div class="mc-footer">')
    out.append(f"<span>{_esc(client_name or 'Firm')}</span>")
    out.append("<span>Generated by AutoFW</span>")
    out.append(f"<span>{_esc(today_str)}</span>")
    out.append("</div>")

    out.append("</body>")
    out.append("</html>")

    return "\n".join(out)


# ══════════════════════════════════════════════════════════════════════════════
# PDF GENERATION (via WeasyPrint)
# ══════════════════════════════════════════════════════════════════════════════

def generate_pdf_report(session_state, gen_data, stress_results, checks,
                        rebar_stem, rebar_base, boq_data=None):
    """Generate a PDF report by rendering the HTML via Playwright (Chromium).

    Returns PDF bytes suitable for Streamlit download_button.
    """
    import tempfile
    import os

    html_str = generate_html_report(
        session_state, gen_data, stress_results, checks,
        rebar_stem, rebar_base, boq_data=boq_data,
    )

    # Write HTML to a temp file so Chromium can load it with file:// protocol
    # (required for base64 images to render reliably)
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".html")
    pdf_fd, pdf_path = tempfile.mkstemp(suffix=".pdf")
    os.close(pdf_fd)
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            f.write(html_str)

        # Run Playwright in a separate process to avoid asyncio conflict
        # with Streamlit's event loop on Windows (Python 3.12+)
        import subprocess
        import sys

        _pw_script = '''
import sys, os
from playwright.sync_api import sync_playwright

html_path, pdf_path = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto("file:///" + html_path.replace(os.sep, "/"))
    page.wait_for_load_state("networkidle")
    pdf_bytes = page.pdf(
        format="A4",
        margin={"top": "0.5in", "bottom": "0.5in",
                "left": "0.5in", "right": "0.5in"},
        print_background=True,
    )
    with open(pdf_path, "wb") as f:
        f.write(pdf_bytes)
    browser.close()
'''
        result = subprocess.run(
            [sys.executable, "-c", _pw_script, tmp_path, pdf_path],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Playwright PDF subprocess failed:\n{result.stderr}"
            )

        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()
        return pdf_bytes
    finally:
        for p in (tmp_path, pdf_path):
            try:
                os.unlink(p)
            except OSError:
                pass
