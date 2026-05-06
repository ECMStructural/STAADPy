"""
report_generator.py
Comprehensive Word (.docx) calculation report generator for AutoFW — ANA Water Structures
retaining wall design application.

Generates a formal engineering calculation document following
ACI 350-06, EM 1110-2-2104, EM 1110-2-2100, ASCE 7-22, ACI 318-19.
"""

import io
import math
from datetime import date

from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

import plotly.graph_objects as go

from design_checks import REBAR_DB, PHI_F, PHI_S, ES, ZS_LIMIT_NORMAL, ZS_LIMIT_SEVERE
from diagrams import (draw_wall_section, draw_earth_pressure_diagram,
                       draw_hydrostatic_diagram, draw_combined_load_diagram,
                       draw_stem_shear_diagram, draw_stem_moment_diagram,
                       draw_base_shear_diagram, draw_base_moment_diagram,
                       draw_bearing_pressure_diagram, draw_stability_force_diagram)
from omml_builder import (OMath, add_math_paragraph, add_simple_assignment,
                          add_computed_equation, GREEK)


# ══════════════════════════════════════════════════════════════════════════════
# CONSTANTS
# ══════════════════════════════════════════════════════════════════════════════

HEADER_GRAY = "#D9D9D9"
ARCADIS_ORANGE = RGBColor(0xE3, 0x61, 0x0F)
FONT_BODY = "Calibri"
FONT_SIZE_BODY = Pt(9)          # Match FW.pdf body text
FONT_SIZE_HEADING1 = Pt(12)
FONT_SIZE_HEADING2 = Pt(11)
FONT_SIZE_CALC = Pt(9)          # Equation/calc lines
MAX_IMAGE_WIDTH = Inches(6)
PAGE_WIDTH_IN = 8.5
PAGE_HEIGHT_IN = 11.0
MARGIN_IN = 1.0


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: PLOTLY IMAGE EXPORT
# ══════════════════════════════════════════════════════════════════════════════

def _plotly_to_image(fig, width=900, height=500):
    """Export Plotly figure to PNG bytes using kaleido."""
    try:
        return fig.to_image(format="png", width=width, height=height, engine="kaleido")
    except Exception:
        return None


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: STAAD SCREENSHOT
# ══════════════════════════════════════════════════════════════════════════════

def _capture_staad_screenshot():
    """Try to capture STAAD.Pro window. Returns PNG bytes or None."""
    try:
        import win32gui
        import win32ui
        import win32con
        import win32api

        # Try to find the STAAD.Pro window by class or title fragment
        target_hwnd = None

        def enum_callback(hwnd, results):
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if "STAAD" in title.upper():
                    results.append(hwnd)

        results = []
        win32gui.EnumWindows(enum_callback, results)

        if not results:
            return None

        target_hwnd = results[0]

        # Get window dimensions
        left, top, right, bottom = win32gui.GetClientRect(target_hwnd)
        width = right - left
        height = bottom - top

        if width <= 0 or height <= 0:
            return None

        # Capture the window
        hwnd_dc = win32gui.GetWindowDC(target_hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()

        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(bitmap)
        save_dc.BitBlt((0, 0), (width, height), mfc_dc, (0, 0), win32con.SRCCOPY)

        # Convert to PNG bytes via temporary BMP info
        bmp_info = bitmap.GetInfo()
        bmp_bits = bitmap.GetBitmapBits(True)

        # Clean up GDI objects
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(target_hwnd, hwnd_dc)
        win32gui.DeleteObject(bitmap.GetHandle())

        # Convert raw BMP bits to PNG using PIL if available
        try:
            from PIL import Image
            img = Image.frombuffer(
                "RGB",
                (bmp_info["bmWidth"], bmp_info["bmHeight"]),
                bmp_bits, "raw", "BGRX", 0, 1,
            )
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
        except ImportError:
            return None

    except Exception:
        return None


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: 3D MESH FIGURE FROM gen_data
# ══════════════════════════════════════════════════════════════════════════════

def _build_mesh_figure(gen_data):
    """
    Build a Plotly 3D mesh figure from gen_data nodes and elements.
    Returns a plotly Figure or None.
    """
    nodes = gen_data.get("nodes")
    elements = gen_data.get("elements")
    if not nodes or not elements:
        return None

    # Build node coordinate lookup: id -> (x, y, z)
    node_lookup = {}
    for n in nodes:
        node_lookup[n["id"]] = (n["x"], n["y"], n["z"])

    fig = go.Figure()

    # Draw quad outlines as lines
    for group_label, color in [("base", "#E3610F"), ("stem", "#EFAF86")]:
        group_elems = [e for e in elements if e.get("group") == group_label]
        for elem in group_elems:
            corners = [elem["n1"], elem["n2"], elem["n3"], elem["n4"], elem["n1"]]
            xs, ys, zs = [], [], []
            for nid in corners:
                c = node_lookup.get(nid)
                if c:
                    xs.append(c[0])
                    ys.append(c[2])  # Z -> Y axis for display
                    zs.append(c[1])  # Y -> Z axis (height)
            fig.add_trace(go.Scatter3d(
                x=xs, y=ys, z=zs, mode="lines",
                line=dict(color=color, width=1.5),
                showlegend=False, hoverinfo="skip",
            ))

    # Add nodes
    base_nodes = [(n["x"], n["z"], n["y"]) for n in nodes if n.get("part") == "base"]
    stem_nodes = [(n["x"], n["z"], n["y"]) for n in nodes if n.get("part") == "stem"]

    if base_nodes:
        bx, by, bz = zip(*base_nodes)
        fig.add_trace(go.Scatter3d(
            x=list(bx), y=list(by), z=list(bz), mode="markers",
            marker=dict(size=2, color="#E3610F"),
            name="Base", hoverinfo="skip",
        ))
    if stem_nodes:
        sx, sy, sz = zip(*stem_nodes)
        fig.add_trace(go.Scatter3d(
            x=list(sx), y=list(sy), z=list(sz), mode="markers",
            marker=dict(size=2, color="#EFAF86"),
            name="Stem", hoverinfo="skip",
        ))

    geo_info = gen_data.get("geometry", {})
    total_nodes = geo_info.get("totalNodes", len(nodes))
    total_plates = geo_info.get("totalPlates", len(elements))

    fig.update_layout(
        scene=dict(
            xaxis_title="X (ft)",
            yaxis_title="Z (ft)",
            zaxis_title="Y (ft)",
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
        legend=dict(font=dict(color="#333")),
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
    """Build horizontal bar chart of all D/C ratios. Returns Plotly Figure."""
    all_dc = []

    for label in ["STEMWALL", "BASESLAB"]:
        grp = checks.get(label, {})
        sh = grp.get("shear", {})
        if sh:
            all_dc.append({"check": f"{label} Shear", "dc": sh.get("dc_ratio", 0)})
        for direction, key in [("Mx+", "flexure_mx_pos"), ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"), ("My-", "flexure_my_neg")]:
            fr = grp.get(key, {})
            if fr:
                all_dc.append({"check": f"{label} {direction}", "dc": fr.get("dc_ratio", 0)})

    # Add stability D/C values
    stab = checks.get("stability", {})
    if stab:
        fos_s = stab.get("fos_sliding", 0)
        fos_o = stab.get("fos_overturning", 0)
        dc_bearing = stab.get("dc_bearing", 0)
        # For FOS checks, D/C = 1.5 / FOS (inverted: need >= 1.5)
        all_dc.append({"check": "Sliding (1.5/FOS)", "dc": round(1.5 / fos_s, 4) if fos_s > 0 else 999})
        all_dc.append({"check": "Overturning (1.5/FOS)", "dc": round(1.5 / fos_o, 4) if fos_o > 0 else 999})
        all_dc.append({"check": "Bearing Pressure", "dc": dc_bearing})

    if not all_dc:
        return None

    labels = [d["check"] for d in all_dc]
    dcs = [d["dc"] for d in all_dc]
    colors = ["#DC2626" if d > 1.0 else "#E3610F" if d > 0.85 else "#16A34A" for d in dcs]

    fig = go.Figure(go.Bar(
        y=labels, x=dcs, orientation="h",
        marker_color=colors,
        text=[f"{d:.3f}" for d in dcs],
        textposition="outside",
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
# DOCX TABLE HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _set_cell_shading(cell, hex_color):
    """Apply background shading to a table cell."""
    shading_elm = parse_xml(
        f'<w:shd {nsdecls("w")} w:fill="{hex_color}" w:val="clear"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading_elm)


def _format_table(table, header_row=True):
    """Apply standard formatting to a docx table: all borders, gray header."""
    # Set table alignment
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Apply borders to every cell
    tbl = table._tbl
    tbl_pr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '  <w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '</w:tblBorders>'
    )
    # Remove existing borders if any
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    tbl_pr.append(borders)

    # Header row shading
    if header_row and len(table.rows) > 0:
        for cell in table.rows[0].cells:
            _set_cell_shading(cell, HEADER_GRAY)
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.bold = True
                    run.font.size = FONT_SIZE_BODY
                    run.font.name = FONT_BODY

    # Body cell formatting
    start = 1 if header_row else 0
    for row in table.rows[start:]:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = FONT_SIZE_BODY
                    run.font.name = FONT_BODY


def _add_two_col_table(doc, rows, col_widths=None):
    """Add a two-column Property|Value table."""
    table = doc.add_table(rows=len(rows) + 1, cols=2)
    table.rows[0].cells[0].text = "Property"
    table.rows[0].cells[1].text = "Value"
    for i, (prop, val) in enumerate(rows):
        table.rows[i + 1].cells[0].text = str(prop)
        table.rows[i + 1].cells[1].text = str(val)
    if col_widths:
        for i, w in enumerate(col_widths):
            for row in table.rows:
                row.cells[i].width = Inches(w)
    _format_table(table)
    return table


def _add_data_table(doc, headers, rows):
    """Add a multi-column table with headers and data rows."""
    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    for i, h in enumerate(headers):
        table.rows[0].cells[i].text = str(h)
    for r_idx, row_data in enumerate(rows):
        for c_idx, val in enumerate(row_data):
            table.rows[r_idx + 1].cells[c_idx].text = str(val)
    _format_table(table)
    return table


def _add_image_from_bytes(doc, img_bytes, width=MAX_IMAGE_WIDTH, caption=None):
    """Insert a PNG image (from bytes) centered in the document."""
    if img_bytes is None:
        return
    stream = io.BytesIO(img_bytes)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(stream, width=width)
    if caption:
        cap = doc.add_paragraph(caption)
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in cap.runs:
            run.font.size = Pt(8)
            run.font.italic = True
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)


def _add_heading(doc, text, level=1):
    """Add a heading with correct font."""
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.name = FONT_BODY
        if level == 1:
            run.font.size = FONT_SIZE_HEADING1
        else:
            run.font.size = FONT_SIZE_HEADING2
    return h


def _add_paragraph(doc, text, bold=False, italic=False, alignment=None):
    """Add a formatted paragraph."""
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.name = FONT_BODY
    run.font.size = FONT_SIZE_BODY
    run.bold = bold
    run.italic = italic
    if alignment:
        p.alignment = alignment
    return p



def _fmt(value, decimals=2):
    """Format a number to a given number of decimal places."""
    if value is None:
        return "N/A"
    if isinstance(value, float):
        if abs(value) == float("inf"):
            return "INF"
        return f"{value:.{decimals}f}"
    return str(value)


def _status_text(status):
    """Return a clean status string."""
    return "PASS" if status == "PASS" else "FAIL"


# ══════════════════════════════════════════════════════════════════════════════
# HEADER / FOOTER SETUP
# ══════════════════════════════════════════════════════════════════════════════

def _setup_header_footer(doc, session_state):
    """Configure header and footer for all sections."""
    proj_name = session_state.get("proj_name", "Project")
    client_name = session_state.get("proj_client", "")
    struct_type = session_state.get("struct_type", "Retaining Wall")
    designed_by = session_state.get("proj_designed_by", "")
    checked_by = session_state.get("proj_checked_by", "")
    checked_date = session_state.get("proj_checked_date", "")
    reviewed_by = session_state.get("proj_reviewed_by", "")
    reviewed_date = session_state.get("proj_reviewed_date", "")

    for section in doc.sections:
        # Page size and margins
        section.page_width = Inches(PAGE_WIDTH_IN)
        section.page_height = Inches(PAGE_HEIGHT_IN)
        section.top_margin = Inches(MARGIN_IN)
        section.bottom_margin = Inches(MARGIN_IN)
        section.left_margin = Inches(MARGIN_IN)
        section.right_margin = Inches(MARGIN_IN)

        # ── HEADER ──
        header = section.header
        header.is_linked_to_previous = False

        # Clear any default paragraphs
        for p in header.paragraphs:
            p.clear()

        # Create a header table (1 row, 3 cols): Logo | Project | Designer/Checker/Reviewer
        header_table = header.add_table(rows=1, cols=3, width=Inches(6.5))
        header_table.alignment = WD_TABLE_ALIGNMENT.CENTER

        # Orange bottom border
        tbl = header_table._tbl
        tbl_pr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '  <w:bottom w:val="single" w:sz="6" w:space="0" w:color="E3610F"/>'
            '  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '</w:tblBorders>'
        )
        existing = tbl_pr.find(qn("w:tblBorders"))
        if existing is not None:
            tbl_pr.remove(existing)
        tbl_pr.append(borders)

        # Left cell: Arcadis logo
        logo_cell = header_table.rows[0].cells[0]
        logo_p = logo_cell.paragraphs[0]
        logo_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        try:
            import os as _os
            logo_path = _os.path.join(_os.path.dirname(__file__), "assets", "logo.png")
            if _os.path.exists(logo_path):
                logo_p.add_run().add_picture(logo_path, width=Inches(1.3))
        except Exception:
            run_logo = logo_p.add_run("ARCADIS")
            run_logo.font.name = FONT_BODY
            run_logo.font.size = Pt(11)
            run_logo.bold = True
            run_logo.font.color.rgb = RGBColor(0xE3, 0x61, 0x0F)

        # Center cell: client name (uppercase, bold) | project name (orange) | structure type (gray)
        mid_cell = header_table.rows[0].cells[1]
        mid_p = mid_cell.paragraphs[0]
        mid_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_client = mid_p.add_run(client_name.upper())
        run_client.font.name = FONT_BODY
        run_client.font.size = Pt(8)
        run_client.bold = True
        mid_p.add_run("\n")
        run_proj = mid_p.add_run(proj_name)
        run_proj.font.name = FONT_BODY
        run_proj.font.size = Pt(9)
        run_proj.bold = True
        run_proj.font.color.rgb = RGBColor(0xE3, 0x61, 0x0F)
        mid_p.add_run("\n")
        run_type = mid_p.add_run(struct_type)
        run_type.font.name = FONT_BODY
        run_type.font.size = Pt(8)
        run_type.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

        # Right cell: Designed by / Checked by / Reviewed by
        right_cell = header_table.rows[0].cells[2]
        right_p = right_cell.paragraphs[0]
        right_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run_des = right_p.add_run(f"Designed by: {designed_by}")
        run_des.font.name = FONT_BODY
        run_des.font.size = Pt(7)
        right_p.add_run("\n")
        run_chk = right_p.add_run(f"Checked by: {checked_by}    Date: {checked_date}")
        run_chk.font.name = FONT_BODY
        run_chk.font.size = Pt(7)
        right_p.add_run("\n")
        run_rev = right_p.add_run(f"Reviewed by: {reviewed_by}    Date: {reviewed_date}")
        run_rev.font.name = FONT_BODY
        run_rev.font.size = Pt(7)

        # ── FOOTER: centered page number ──
        footer = section.footer
        footer.is_linked_to_previous = False
        footer_p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Add page number field
        run_page = footer_p.add_run()
        fld_char_begin = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
        run_page._r.append(fld_char_begin)

        run_instr = footer_p.add_run()
        instr_text = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>')
        run_instr._r.append(instr_text)

        run_end = footer_p.add_run()
        fld_char_end = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
        run_end._r.append(fld_char_end)

        for run in [run_page, run_instr, run_end]:
            run.font.name = FONT_BODY
            run.font.size = Pt(8)


# ══════════════════════════════════════════════════════════════════════════════
# MAIN REPORT GENERATOR
# ══════════════════════════════════════════════════════════════════════════════

def generate_report(session_state, gen_data, stress_results, checks,
                    rebar_stem, rebar_base):
    """
    Generate a Word (.docx) report.

    Parameters
    ----------
    session_state : dict
        Project parameters (proj_name, wallHeight, fc, fy, etc.).
    gen_data : dict
        Output from generate_full_model (geometry, supports, loads,
        combinations, nodes, elements).
    stress_results : dict
        {"stem": {summary, plates, load_cases}, "base": {...}}.
    checks : dict
        Output from run_all_checks (STEMWALL, BASESLAB, stability).
    rebar_stem : dict
        Rebar config for stem {size, spacing, cover_pos, cover_neg}.
    rebar_base : dict
        Rebar config for base slab.

    Returns
    -------
    bytes
        The .docx file as bytes suitable for Streamlit download_button.
    """
    s = session_state
    doc = Document()

    # ── Set default font ──
    style = doc.styles["Normal"]
    font = style.font
    font.name = FONT_BODY
    font.size = FONT_SIZE_BODY

    # Configure heading styles
    for level, size in [(1, FONT_SIZE_HEADING1), (2, FONT_SIZE_HEADING2)]:
        h_style = doc.styles[f"Heading {level}"]
        h_style.font.name = FONT_BODY
        h_style.font.size = size
        h_style.font.bold = True
        h_style.font.color.rgb = RGBColor(0xE3, 0x61, 0x0F)

    # ── Set page layout and header/footer ──
    _setup_header_footer(doc, s)

    # ══════════════════════════════════════════════════════════════════
    # SECTION 1: COVER / INTRODUCTION
    # ══════════════════════════════════════════════════════════════════

    # Title block
    doc.add_paragraph()  # spacer
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("STRUCTURAL CALCULATION REPORT")
    run.font.name = FONT_BODY
    run.font.size = Pt(18)
    run.bold = True
    run.font.color.rgb = RGBColor(0xE3, 0x61, 0x0F)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("Retaining Wall Design")
    run.font.name = FONT_BODY
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)

    doc.add_paragraph()  # spacer

    # Project info table
    proj_rows = [
        ("Project Name", s.get("proj_name", "")),
        ("Client", s.get("proj_client", "")),
        ("Location", s.get("proj_location", "")),
        ("Designed by", s.get("proj_designed_by", "")),
        ("Structure Type", s.get("struct_type", "Cantilever Wall")),
        ("Date", date.today().strftime("%B %d, %Y")),
    ]
    _add_two_col_table(doc, proj_rows, col_widths=[2.5, 4.0])

    doc.add_paragraph()

    # References
    _add_heading(doc, "References", level=2)
    references = [
        "ACI 350-06: Code Requirements for Environmental Engineering Concrete Structures",
        "EM 1110-2-2104: Strength Design for Reinforced-Concrete Hydraulic Structures",
        "EM 1110-2-2100: Stability Analysis of Concrete Structures",
        "ASCE 7-22: Minimum Design Loads for Buildings and Other Structures",
        "ACI 318-19: Building Code Requirements for Structural Concrete",
    ]
    for ref in references:
        p = doc.add_paragraph(ref, style="List Bullet")
        for run in p.runs:
            run.font.name = FONT_BODY
            run.font.size = FONT_SIZE_BODY

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 2: MATERIAL PROPERTIES
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "1. Material Properties", level=1)

    fc_psi = s.get("fc", 4000.0)
    fy_ksi = s.get("fy", 60.0)
    Ec_psi = 57000.0 * math.sqrt(fc_psi)
    Ec_ksi = Ec_psi / 1000.0
    gamma_soil = s.get("soilUnitWt", 118.0)
    gamma_w_pcf = 62.4
    phi_deg = s.get("frictionAngle", 30.0)

    add_simple_assignment(doc, "Density of Concrete:", "\u03b3", 150, "pcf", sub="c")
    add_simple_assignment(doc, "Density of Water:", "\u03b3", gamma_w_pcf, "pcf", sub="w")
    add_simple_assignment(doc, "Density of Soil:", "\u03b3", gamma_soil, "pcf", sub="soil")

    add_simple_assignment(doc, "Compressive Strength of Concrete:", "f\u2032", fc_psi, "psi", sub="c")

    add_computed_equation(doc, "Modulus of Elasticity of Concrete:", "E",
        OMath().num(57000).dot().sqrt(OMath().var("f\u2032", sub="c")),
        round(Ec_psi, 0), "psi", sub="c")

    add_simple_assignment(doc, "Yield Strength of Steel:", "f", fy_ksi, "ksi", sub="y")
    add_simple_assignment(doc, "Modulus of Elasticity of Steel:", "E", int(ES), "ksi", sub="s")

    doc.add_paragraph()

    add_simple_assignment(doc, "At-rest earth pressure coefficient:", "K", s.get("k0", 0.5), "",
                          sub="0", reference="[GER]")
    add_simple_assignment(doc, "Active earth pressure coefficient:", "K", s.get("ka", 0.33), "",
                          sub="a", reference="[GER]")
    add_simple_assignment(doc, "Passive earth pressure coefficient:", "K", s.get("kp", 3.0), "",
                          sub="p", reference="[GER]")

    doc.add_paragraph()

    add_simple_assignment(doc, "Flexure Strength Reduction Factor:", "\u03c6", PHI_F, "",
                          sub="f", reference="[ACI 350-06 9.3.2.1]")
    add_simple_assignment(doc, "Shear Strength Reduction Factor:", "\u03c6", PHI_S, "",
                          sub="s", reference="[ACI 350-06 9.3.2.3]")
    add_simple_assignment(doc, "Angle of internal friction:", "\u03c6", phi_deg, "deg",
                          reference="[GER]")

    doc.add_paragraph()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 3: DESIGN PARAMETERS
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "2. Design Parameters", level=1)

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

    add_simple_assignment(doc, "Wall Height:", "H", wh, "ft")
    add_simple_assignment(doc, "Stem Thickness:", "T", st_thick, f"ft  ({st_thick * 12:.1f} in)", sub="ww")
    add_simple_assignment(doc, "Base Width:", "B", bw, "ft", sub="bs")
    add_simple_assignment(doc, "Base Thickness:", "T", bt, f"ft  ({bt * 12:.1f} in)", sub="bs")
    add_simple_assignment(doc, "Toe Length:", "W", toe, "ft", sub="ws")
    add_simple_assignment(doc, "Heel Length:", "W", heel, "ft", sub="ls")
    add_simple_assignment(doc, "Run Length (Z):", "L", run_len, "ft")
    add_simple_assignment(doc, "FE Mesh Size:", "m", mesh_sz, "ft")
    add_simple_assignment(doc, "Differential Head:", "H", diff_head, "ft", sub="w")
    add_simple_assignment(doc, "Allowable Bearing Capacity:", "SBC", bearing_cap, "ksf", sub="soil")

    doc.add_paragraph()

    # Rebar configuration tables
    _add_heading(doc, "Reinforcement Configuration", level=2)

    db_stem, Ab_stem = REBAR_DB.get(rebar_stem.get("size", 6), (0.75, 0.44))
    db_base, Ab_base = REBAR_DB.get(rebar_base.get("size", 6), (0.75, 0.44))
    As_stem = Ab_stem * (12.0 / rebar_stem.get("spacing", 9.0))
    As_base = Ab_base * (12.0 / rebar_base.get("spacing", 9.0))

    rebar_headers = ["Parameter", "Stem Wall", "Base Slab"]
    rebar_rows = [
        ["Bar Size", f"#{rebar_stem.get('size', 6)}", f"#{rebar_base.get('size', 6)}"],
        ["Bar Diameter (in)", _fmt(db_stem, 3), _fmt(db_base, 3)],
        ["Bar Area (in^2)", _fmt(Ab_stem, 3), _fmt(Ab_base, 3)],
        ["Spacing (in)", _fmt(rebar_stem.get("spacing", 9.0), 1), _fmt(rebar_base.get("spacing", 9.0), 1)],
        ["Cover - Pos Face (in)", _fmt(rebar_stem.get("cover_pos", 3.0), 1), _fmt(rebar_base.get("cover_pos", 3.0), 1)],
        ["Cover - Neg Face (in)", _fmt(rebar_stem.get("cover_neg", 3.0), 1), _fmt(rebar_base.get("cover_neg", 3.0), 1)],
        ["As Provided (in^2/ft)", _fmt(As_stem, 4), _fmt(As_base, 4)],
    ]
    _add_data_table(doc, rebar_headers, rebar_rows)

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 4: GEOMETRY
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "3. Geometry & Finite Element Model", level=1)

    if gen_data:
        geo_info = gen_data.get("geometry", {})
        mesh_info = geo_info.get("mesh", {})

        geo_dim_rows = [
            ("Total Nodes", str(geo_info.get("totalNodes", "N/A"))),
            ("Total Plates", str(geo_info.get("totalPlates", "N/A"))),
            ("Base Slab Plates", str(geo_info.get("basePlates", "N/A"))),
            ("Stem Wall Plates", str(geo_info.get("stemPlates", "N/A"))),
            ("Grid (nx x nz, base)", f"{mesh_info.get('nx', '')} x {mesh_info.get('nz', '')}"),
            ("Grid (ny x nz, stem)", f"{mesh_info.get('ny', '')} x {mesh_info.get('nz', '')}"),
            ("dx", f"{_fmt(mesh_info.get('dx'), 4)} ft"),
            ("dy", f"{_fmt(mesh_info.get('dy'), 4)} ft"),
            ("dz", f"{_fmt(mesh_info.get('dz'), 4)} ft"),
        ]
        _add_two_col_table(doc, geo_dim_rows, col_widths=[3.5, 3.0])

        doc.add_paragraph()

        # 3D mesh preview image
        _add_heading(doc, "3D Finite Element Mesh", level=2)
        mesh_fig = _build_mesh_figure(gen_data)
        if mesh_fig is not None:
            mesh_img = _plotly_to_image(mesh_fig, width=900, height=500)
            if mesh_img:
                _add_image_from_bytes(doc, mesh_img, width=Inches(6),
                                      caption="Figure 1: 3D Finite Element Mesh Preview")
            else:
                _add_paragraph(doc, "3D mesh image could not be generated (kaleido export failed).",
                               italic=True)
        else:
            _add_paragraph(doc, "3D mesh data not available.", italic=True)

        # STAAD screenshot attempt
        _add_heading(doc, "STAAD.Pro Model View", level=2)
        staad_img = _capture_staad_screenshot()
        if staad_img:
            _add_image_from_bytes(doc, staad_img, width=Inches(6),
                                  caption="Figure 2: STAAD.Pro Model Screenshot")
        else:
            _add_paragraph(doc, "STAAD.Pro screenshot not available (application window not captured).",
                           italic=True)

        # Wall cross-section diagram
        _add_heading(doc, "Wall Cross-Section", level=2)
        try:
            xsec_img = _plotly_to_image(draw_wall_section(s), width=800, height=500)
            if xsec_img:
                _add_image_from_bytes(doc, xsec_img, width=Inches(5.5),
                                      caption="Figure 3: Wall Cross-Section with Dimensions")
        except Exception:
            _add_paragraph(doc, "Cross-section diagram could not be generated.", italic=True)

    else:
        _add_paragraph(doc, "Model geometry data not available.", italic=True)

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 5: SUPPORT CONDITIONS
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "4. Support Conditions", level=1)

    if gen_data:
        sup = gen_data.get("supports", {})
        sup_rows = [
            ("Support Type", sup.get("supportType", "N/A")),
            ("Nodes Supported", str(sup.get("nodeCount", "N/A"))),
        ]
        # Add subgrade modulus if plate mat
        sup_type_str = s.get("support_type", "")
        if "plate" in sup_type_str.lower() or "mat" in sup_type_str.lower() or "foundation" in sup_type_str.lower():
            sup_rows.append(("Subgrade Modulus", f"{s.get('support_subgrade', 100.0):.1f} force/length^3"))
            sup_rows.append(("Spring Direction", s.get("support_direction", "Y")))
        _add_two_col_table(doc, sup_rows, col_widths=[3.5, 3.0])
    else:
        _add_paragraph(doc, "Support data not available.", italic=True)

    doc.add_paragraph()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 6: LOAD CASES
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "5. Load Cases", level=1)

    if gen_data and gen_data.get("loads"):
        loads = gen_data["loads"]
        load_headers = ["LC #", "Title", "Total Force (kip)"]
        load_rows = []
        for lc in loads:
            lc_num = lc.get("loadCase", "")
            title = lc.get("title", "")
            force = lc.get("totalForce", "")
            force_str = _fmt(force, 2) if isinstance(force, (int, float)) else str(force)
            load_rows.append([str(lc_num), title, force_str])
        _add_data_table(doc, load_headers, load_rows)
    else:
        _add_paragraph(doc, "Load case data not available.", italic=True)

    doc.add_paragraph()

    # ── Load Calculations (OMML) ──
    doc.add_paragraph()
    _add_heading(doc, "Load Calculations", level=2)

    gamma_w_kcf = 0.0624
    gamma_soil_kcf = s.get("soilUnitWt", 118.0) / 1000.0
    K0 = s.get("k0", 0.5)
    diff_head = s.get("diffHead", 0.0)
    H = s.get("wallHeight", 15.0)

    _add_paragraph(doc, "DL - Dead Load:", bold=True)
    _add_paragraph(doc, "Self weight is computed by the STAAD program for all modelled elements.")

    doc.add_paragraph()
    _add_paragraph(doc, "HS - Hydrostatic Pressure:", bold=True)

    P_hyd_base = gamma_w_kcf * diff_head
    add_computed_equation(doc, "Hydrostatic pressure at base of wall:", "P",
        OMath().var("\u03b3", sub="w").dot().var("H", sub="w"),
        round(P_hyd_base, 4), "ksf", sub="hyd")

    doc.add_paragraph()
    _add_paragraph(doc, "EH - Earth Pressure (At-Rest):", bold=True)

    P_e_base = K0 * gamma_soil_kcf * H
    add_computed_equation(doc, "Earth pressure at base of wall:", "P",
        OMath().var("K", sub="0").dot().var("\u03b3", sub="s").dot().var("H"),
        round(P_e_base, 4), "ksf", sub="e")

    doc.add_paragraph()
    _add_paragraph(doc, "U - Uplift Pressure:", bold=True)

    add_computed_equation(doc, "Uplift pressure:", "P",
        OMath().var("\u03b3", sub="w").dot().var("H", sub="w"),
        round(P_hyd_base, 4), "ksf", sub="u")

    doc.add_paragraph()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 7: LOAD COMBINATIONS
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "6. Load Combinations (USACE EM 1110-2-2104)", level=1)

    if gen_data and gen_data.get("combinations"):
        combos = gen_data["combinations"]
        combo_list = combos.get("combinations", [])
        combo_headers = ["ID", "Name", "Factor Expression"]
        combo_rows = []
        for c in combo_list:
            factor_str = "  ".join(
                f"LC{k} x {v}" for k, v in c.get("factors", {}).items()
            )
            combo_rows.append([str(c.get("id", "")), c.get("name", ""), factor_str])
        _add_data_table(doc, combo_headers, combo_rows)
        _add_paragraph(doc, f"Total combinations: {combos.get('count', len(combo_list))}")
    else:
        _add_paragraph(doc, "Load combination data not available.", italic=True)

    # ── Load Diagrams ──
    _add_heading(doc, "Load Diagrams", level=2)

    fig_num = 4
    for diagram_name, diagram_func in [
        ("Earth Pressure Distribution", draw_earth_pressure_diagram),
        ("Hydrostatic Pressure Distribution", draw_hydrostatic_diagram),
        ("Combined Load Diagram", draw_combined_load_diagram),
    ]:
        try:
            fig_img = _plotly_to_image(diagram_func(s), width=800, height=450)
            if fig_img:
                _add_image_from_bytes(doc, fig_img, width=Inches(5.5),
                                      caption=f"Figure {fig_num}: {diagram_name}")
                fig_num += 1
        except Exception:
            _add_paragraph(doc, f"{diagram_name} could not be generated.", italic=True)

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 8: ANALYSIS RESULTS
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "7. Analysis Results - Plate Stresses", level=1)

    if stress_results:
        for label, key in [("STEMWALL", "stem"), ("BASESLAB", "base")]:
            data = stress_results.get(key, {})
            summary = data.get("summary", {})
            load_cases = data.get("load_cases", [])
            plates = data.get("plates", [])

            _add_heading(doc, f"_{label} ({len(plates)} plates)", level=2)

            if not summary or not load_cases:
                _add_paragraph(doc, f"No stress results available for {label}.", italic=True)
                continue

            stress_keys_display = ["Max SQX", "Min SQX", "Max MX", "Min MX", "Max MY", "Min MY"]
            headers = ["LC"] + stress_keys_display
            rows = []
            for lc in load_cases:
                lc_data = summary.get(lc, {})
                row = [str(lc)]
                for sk in stress_keys_display:
                    val = lc_data.get(sk, 0.0)
                    row.append(_fmt(val, 4))
                rows.append(row)
            _add_data_table(doc, headers, rows)
            doc.add_paragraph()
    else:
        _add_paragraph(doc, "Stress results not available. Analysis may not have been run.",
                       italic=True)

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 9: STABILITY CHECKS
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "8. Stability Checks (EM 1110-2-2100)", level=1)

    stab = checks.get("stability", {})
    forces = stab.get("forces", {})

    H = s.get("wallHeight", 15.0)
    B_base = s.get("baseWidth", 10.0)
    T_base = s.get("baseThick", 2.0)
    T_stem = s.get("stemThick", 1.5)
    toe_len = s.get("toeLength", 3.0)
    diff_head = s.get("diffHead", 0.0)
    K0 = s.get("k0", 0.5)
    gamma_soil_kcf = s.get("soilUnitWt", 118.0) / 1000.0
    gamma_w = 0.0624  # kcf
    gamma_c = 0.150  # kcf

    _add_heading(doc, "Lateral Forces", level=2)

    add_computed_equation(doc, "Hydrostatic force:", "P",
        OMath().frac(
            OMath().var("\u03b3", sub="w").dot().var("H", sub="w", sup="2"),
            OMath().num(2)),
        round(forces.get("Pw", 0), 4), "kip/ft", sub="w")

    add_computed_equation(doc, "Earth pressure force:", "P",
        OMath().frac(
            OMath().var("K", sub="0").dot().var("\u03b3", sub="s").dot().var("H", sup="2"),
            OMath().num(2)),
        round(forces.get("Pe", 0), 4), "kip/ft", sub="e")

    doc.add_paragraph()

    _add_heading(doc, "Vertical Forces (Self-Weight)", level=2)

    add_computed_equation(doc, "Weight of base slab:", "W",
        OMath().var("\u03b3", sub="c").dot().var("B").dot().var("T", sub="bs"),
        round(forces.get("W_slab", 0), 4), "kip/ft", sub="slab")

    add_computed_equation(doc, "Weight of stem wall:", "W",
        OMath().var("\u03b3", sub="c").dot().var("T", sub="ww").dot().var("H"),
        round(forces.get("W_stem", 0), 4), "kip/ft", sub="stem")

    add_computed_equation(doc, "Total self-weight:", "W",
        OMath().var("W", sub="slab").plus().var("W", sub="stem"),
        round(forces.get("W", 0), 4), "kip/ft")

    doc.add_paragraph()

    _add_heading(doc, "Overturning Moments (about toe)", level=2)

    add_computed_equation(doc, "Overturning moment:", "M",
        OMath().var("P", sub="w").dot()
              .frac(OMath().var("H", sub="w"), OMath().num(3))
              .plus()
              .var("P", sub="e").dot()
              .frac(OMath().var("H"), OMath().num(3)),
        round(forces.get("Mo", 0), 4), "kip\u00b7ft/ft", sub="o")

    doc.add_paragraph()

    _add_heading(doc, "Resisting Moments (about toe)", level=2)

    add_computed_equation(doc, "Resisting moment:", "M",
        OMath().var("W", sub="slab").dot()
              .frac(OMath().var("B"), OMath().num(2))
              .plus()
              .var("W", sub="stem").dot().var("toe"),
        round(forces.get("Mr", 0), 4), "kip\u00b7ft/ft", sub="r")

    doc.add_paragraph()

    _add_heading(doc, "Factor of Safety", level=2)

    fos_s = stab.get("fos_sliding", 0)
    fos_o = stab.get("fos_overturning", 0)
    q_max = stab.get("q_max", 0)
    dc_b = stab.get("dc_bearing", 0)
    eccentricity = stab.get("eccentricity", 0)
    kern = stab.get("kern", 0)
    res_loc = stab.get("resultant_location", "")
    res_dist = stab.get("resultant_distance", 0)

    fos_s_status = "\u2265 1.5  OK" if fos_s >= 1.5 else "< 1.5  NG"
    add_computed_equation(doc, "FOS (sliding):", "FOS",
        OMath().frac(
            OMath().var("W").dot().func("tan", OMath().var("\u03c6")),
            OMath().paren(OMath().var("P", sub="w").plus().var("P", sub="e"))),
        round(fos_s, 4), f"  {fos_s_status}", sub="sliding")

    doc.add_paragraph()

    fos_o_status = "\u2265 1.5  OK" if fos_o >= 1.5 else "< 1.5  NG"
    add_computed_equation(doc, "FOS (overturning):", "FOS",
        OMath().frac(OMath().var("M", sub="r"), OMath().var("M", sub="o")),
        round(fos_o, 4), f"  {fos_o_status}", sub="ot")

    doc.add_paragraph()

    _add_heading(doc, "Bearing Pressure", level=2)

    add_computed_equation(doc, "Resultant distance from toe:", "x",
        OMath().frac(
            OMath().var("M", sub="r").minus().var("M", sub="o"),
            OMath().var("W")),
        round(res_dist, 4), "ft", sub="R")

    add_computed_equation(doc, "Eccentricity:", "e",
        OMath().frac(OMath().var("B"), OMath().num(2)).minus().var("x", sub="R"),
        round(eccentricity, 4), "ft")

    add_computed_equation(doc, "Kern:", "kern",
        OMath().frac(OMath().var("B"), OMath().num(6)),
        round(kern, 4), "ft")

    doc.add_paragraph()

    eq_qmax = OMath().var("q", sub="max").assign().num(round(q_max, 4)).text(" ksf")
    add_math_paragraph(doc, eq_qmax, description="Maximum bearing pressure:")

    eq_qa = OMath().var("q", sub="allow").assign().num(s.get("bearingCap", 3.0)).text(" ksf")
    add_math_paragraph(doc, eq_qa, description="Allowable bearing pressure:")

    bearing_status = "\u2264 1.0  OK" if dc_b <= 1.0 else "> 1.0  NG"
    add_computed_equation(doc, "Bearing D/C:", "D/C",
        OMath().frac(OMath().var("q", sub="max"), OMath().var("q", sub="allow")),
        round(dc_b, 4), f"  {bearing_status}")

    _add_paragraph(doc, f"Resultant location: {res_loc}")

    doc.add_paragraph()

    # Summary table
    stab_summary_rows = [
        ["FOS Sliding", _fmt(fos_s, 4), ">= 1.5", "PASS" if fos_s >= 1.5 else "FAIL"],
        ["FOS Overturning", _fmt(fos_o, 4), ">= 1.5", "PASS" if fos_o >= 1.5 else "FAIL"],
        ["Bearing Pressure (ksf)", _fmt(q_max, 4), f"<= {s.get('bearingCap', 3.0):.2f}", "PASS" if dc_b <= 1.0 else "FAIL"],
        ["Resultant", res_loc[:40], "Within Kern", "PASS" if "Kern" in res_loc else "CHECK"],
    ]
    _add_data_table(doc, ["Check", "Value", "Criteria", "Status"], stab_summary_rows)

    doc.add_paragraph()

    # Stability Force Diagram
    _add_heading(doc, "Stability Force Diagram", level=2)
    try:
        stab_fig_img = _plotly_to_image(draw_stability_force_diagram(s, checks), width=900, height=550)
        if stab_fig_img:
            _add_image_from_bytes(doc, stab_fig_img, width=Inches(6),
                                  caption=f"Figure {fig_num}: Stability Force Diagram")
            fig_num += 1
    except Exception:
        _add_paragraph(doc, "Stability force diagram could not be generated.", italic=True)

    # Bearing Pressure Distribution
    _add_heading(doc, "Bearing Pressure Distribution", level=2)
    try:
        bear_fig_img = _plotly_to_image(draw_bearing_pressure_diagram(s, checks), width=900, height=550)
        if bear_fig_img:
            _add_image_from_bytes(doc, bear_fig_img, width=Inches(6),
                                  caption=f"Figure {fig_num}: Bearing Pressure Distribution")
            fig_num += 1
    except Exception:
        _add_paragraph(doc, "Bearing pressure diagram could not be generated.", italic=True)

    doc.add_page_break()

    # Stem Wall Shear & Moment Diagrams
    _add_heading(doc, "Stem Wall — Shear & Moment Diagrams (Hand-Calc)", level=2)
    for diag_name, diag_func in [("Shear Diagram", draw_stem_shear_diagram),
                                   ("Moment Diagram", draw_stem_moment_diagram)]:
        try:
            diag_img = _plotly_to_image(diag_func(s), width=800, height=400)
            if diag_img:
                _add_image_from_bytes(doc, diag_img, width=Inches(5.5),
                                      caption=f"Figure {fig_num}: Stem Wall {diag_name}")
                fig_num += 1
        except Exception:
            _add_paragraph(doc, f"Stem wall {diag_name.lower()} could not be generated.", italic=True)

    # Base Slab Shear & Moment Diagrams
    _add_heading(doc, "Base Slab — Shear & Moment Diagrams (Hand-Calc)", level=2)
    for diag_name, diag_func in [("Shear Diagram", draw_base_shear_diagram),
                                   ("Moment Diagram", draw_base_moment_diagram)]:
        try:
            diag_img = _plotly_to_image(diag_func(s, checks), width=800, height=400)
            if diag_img:
                _add_image_from_bytes(doc, diag_img, width=Inches(5.5),
                                      caption=f"Figure {fig_num}: Base Slab {diag_name}")
                fig_num += 1
        except Exception:
            _add_paragraph(doc, f"Base slab {diag_name.lower()} could not be generated.", italic=True)

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 10 & 11: SHEAR AND FLEXURAL DESIGN (per group)
    # ══════════════════════════════════════════════════════════════════

    for group_label, rebar_cfg in [("STEMWALL", rebar_stem), ("BASESLAB", rebar_base)]:
        grp = checks.get(group_label, {})
        if not grp:
            continue

        rebar_info = grp.get("rebar", {})
        gov = grp.get("governing_stresses", {})
        thickness_key = "stemThick" if group_label == "STEMWALL" else "baseThick"
        thickness_ft = s.get(thickness_key, 1.5)
        thickness_in = thickness_ft * 12.0

        bar_size = rebar_cfg.get("size", 6)
        db_in, Ab_in2 = REBAR_DB.get(bar_size, (0.75, 0.44))
        spacing_in = rebar_cfg.get("spacing", 9.0)
        cover_pos = rebar_cfg.get("cover_pos", 3.0)
        cover_neg = rebar_cfg.get("cover_neg", 3.0)

        _add_heading(doc, f"9. _{group_label} Design", level=1)

        # ── SHEAR DESIGN ──
        _add_heading(doc, "Shear Design (ACI 350-06 Sec. 11.3)", level=2)

        sh = grp.get("shear", {})
        _add_paragraph(doc, f"Section: {thickness_ft:.2f} ft ({thickness_in:.1f} in) thick, "
                           f"#{bar_size} @ {spacing_in:.1f}\" o.c., cover = {cover_pos:.1f}\"")

        # Governing shear
        sqx_max = max(abs(gov.get("Max SQX", 0)), abs(gov.get("Min SQX", 0)))
        sqy_max = max(abs(gov.get("Max SQY", 0)), abs(gov.get("Min SQY", 0)))
        sq_gov = max(sqx_max, sqy_max)

        doc.add_paragraph()

        d_val = sh.get("d", 0)
        Vu = sh.get("Vu", 0)
        Vc = sh.get("Vc", 0)
        phi_Vc = sh.get("phi_Vc", 0)
        dc_shear = sh.get("dc_ratio", 0)

        add_computed_equation(doc, "Effective depth:", "d",
            OMath().var("h").minus().text("cover").minus().num(1.5).dot().var("d", sub="b"),
            round(d_val, 4), "in")

        add_computed_equation(doc, "Factored shear demand:", "V",
            OMath().var("SQ", sub="gov").dot().var("h").dot().var("b"),
            round(Vu, 4), "kip", sub="u")

        add_computed_equation(doc, "Concrete shear capacity:", "V",
            OMath().frac(
                OMath().num(2).dot().sqrt(OMath().var("f\u2032", sub="c")).dot().var("b").dot().var("d"),
                OMath().num(1000)),
            round(Vc, 4), "kip", sub="c")

        add_computed_equation(doc, "Design shear capacity:", "\u03c6V",
            OMath().num(PHI_S).dot().var("V", sub="c"),
            round(phi_Vc, 4), "kip", sub="c")

        shear_status = "\u2264 1.0  OK" if dc_shear <= 1.0 else "> 1.0  NG"
        add_computed_equation(doc, "Shear D/C:", "D/C",
            OMath().frac(OMath().var("V", sub="u"), OMath().var("\u03c6V", sub="c")),
            round(dc_shear, 4), f"  {shear_status}")

        doc.add_paragraph()

        doc.add_paragraph()

        # ── FLEXURAL DESIGN ──
        _add_heading(doc, "Flexural Design (ACI 350-06 Sec. 10.2/10.3)", level=2)

        fy_psi = fy_ksi * 1000.0
        As_provided = Ab_in2 * (12.0 / spacing_in)

        add_computed_equation(doc, "Steel area provided:", "A",
            OMath().var("A", sub="b").dot()
                  .frac(OMath().num(12), OMath().var("s")),
            round(As_provided, 4), "in\u00b2/ft", sub="s")

        flex_headers = ["Direction", "Mu (kip-ft)", "As (in^2)", "a (in)", "phi*Mn (kip-ft)", "D/C", "Status"]
        flex_rows = []
        for direction, key in [("Mx+", "flexure_mx_pos"), ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"), ("My-", "flexure_my_neg")]:
            fr = grp.get(key, {})
            flex_rows.append([
                direction,
                _fmt(fr.get("Mu", 0), 4),
                _fmt(fr.get("As", 0), 4),
                _fmt(fr.get("a", 0), 4),
                _fmt(fr.get("phi_Mn", 0), 4),
                _fmt(fr.get("dc_ratio", 0), 4),
                _status_text(fr.get("status", "N/A")),
            ])
        _add_data_table(doc, flex_headers, flex_rows)

        # Full OMML for each direction
        for direction, key in [("Mx+", "flexure_mx_pos"), ("Mx\u2212", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"), ("My\u2212", "flexure_my_neg")]:
            fr = grp.get(key, {})
            if not fr:
                continue

            Mu = fr.get("Mu", 0)
            a_val = fr.get("a", 0)
            Mn_val = fr.get("Mn", 0)
            phi_Mn = fr.get("phi_Mn", 0)
            dc_flex = fr.get("dc_ratio", 0)
            d_val = fr.get("d", 0)

            _add_paragraph(doc, f"Direction: {direction}", bold=True)

            add_computed_equation(doc, "Effective depth:", "d",
                OMath().var("h").minus().text("cover").minus().num(1.5).dot().var("d", sub="b"),
                round(d_val, 4), "in")

            add_computed_equation(doc, "Compression block depth:", "a",
                OMath().frac(
                    OMath().var("A", sub="s").dot().var("f", sub="y"),
                    OMath().num(0.85).dot().var("f\u2032", sub="c").dot().var("b")),
                round(a_val, 4), "in")

            add_computed_equation(doc, "Nominal moment:", "M",
                OMath().frac(
                    OMath().var("A", sub="s").dot().var("f", sub="y").dot()
                          .paren(OMath().var("d").minus().frac(OMath().var("a"), OMath().num(2))),
                    OMath().num(12000)),
                round(Mn_val, 4), "kip\u00b7ft", sub="n")

            add_computed_equation(doc, "Design moment capacity:", "\u03c6M",
                OMath().num(PHI_F).dot().var("M", sub="n"),
                round(phi_Mn, 4), "kip\u00b7ft", sub="n")

            flex_status = "\u2264 1.0  OK" if dc_flex <= 1.0 else "> 1.0  NG"
            add_computed_equation(doc, "Flexure D/C:", "D/C",
                OMath().frac(OMath().var("M", sub="u"), OMath().var("\u03c6M", sub="n")),
                round(dc_flex, 4), f"  {flex_status}")

            doc.add_paragraph()

        # ── MINIMUM REINFORCEMENT ──
        _add_heading(doc, "Minimum Reinforcement (ACI 350-06 Sec. 7.12 / 10.5)", level=2)

        mr = grp.get("min_rebar", {})
        As_shrinkage = mr.get("As_shrinkage", 0)
        As_mcr = mr.get("As_mcr", 0)
        As_min = mr.get("As_min", 0)
        As_prov = mr.get("As_provided", 0)
        Mcr_kft = mr.get("Mcr_kip_ft", 0)

        fr_psi = 7.5 * math.sqrt(fc_psi)
        Ig = 12.0 * thickness_in**3 / 12.0
        yt = thickness_in / 2.0

        add_computed_equation(doc, "Shrinkage reinforcement:", "A",
            OMath().num(0.0018).dot().var("b").dot().var("h"),
            round(As_shrinkage, 4), "in\u00b2/ft", sub="s,shrink")

        add_computed_equation(doc, "Modulus of rupture:", "f",
            OMath().num(7.5).dot().sqrt(OMath().var("f\u2032", sub="c")),
            round(fr_psi, 2), "psi", sub="r")

        add_computed_equation(doc, "Gross moment of inertia:", "I",
            OMath().frac(
                OMath().var("b").dot().var("h", sup="3"),
                OMath().num(12)),
            round(Ig, 2), "in\u2074", sub="g")

        add_computed_equation(doc, "Cracking moment:", "M",
            OMath().frac(
                OMath().var("f", sub="r").dot().var("I", sub="g"),
                OMath().var("y", sub="t")),
            round(Mcr_kft, 4), "kip\u00b7ft", sub="cr")

        doc.add_paragraph()

        add_computed_equation(doc, "Minimum reinforcement:", "A",
            OMath().func("max",
                OMath().var("A", sub="s,shrink").text(", ").var("A", sub="s,mcr")),
            round(As_min, 4), "in\u00b2/ft", sub="s,min")

        add_simple_assignment(doc, "Reinforcement provided:", "A", round(As_prov, 4), "in\u00b2/ft",
                              sub="s,prov")

        status = mr.get("status", "N/A")
        check_str = "\u2265" if As_prov >= As_min else "<"
        _add_paragraph(doc, f"Check: As_provided {check_str} As_min  \u2192  {_status_text(status)}")

        doc.add_paragraph()

        # ── CRACK WIDTH ──
        _add_heading(doc, "Crack Width Check (ACI 350-06 Sec. 10.6)", level=2)

        crack_headers = ["Direction", "Ms (kip-ft)", "fs (ksi)", "dc (in)", "A (in^2)", "Zs", "Zs Limit", "Status"]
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
                _status_text(cw.get("status", "N/A")),
            ])
        _add_data_table(doc, crack_headers, crack_rows)

        for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
            cw = grp.get(key, {})
            if not cw:
                continue

            _add_paragraph(doc, f"Crack Width Calculation ({dir_label} direction):", bold=True)

            n_val = cw.get("n", 0)
            k_val = cw.get("k", 0)
            j_val = cw.get("j", 0)
            fs_ksi = cw.get("fs_ksi", 0)
            dc_val = cw.get("dc", 0)
            A_val = cw.get("A", 0)
            Zs_val = cw.get("Zs", 0)
            Zs_lim = cw.get("Zs_limit", ZS_LIMIT_NORMAL)

            add_computed_equation(doc, "Modular ratio:", "n",
                OMath().frac(OMath().var("E", sub="s"), OMath().var("E", sub="c")),
                round(n_val, 4), "")

            add_simple_assignment(doc, "Neutral axis ratio:", "k", round(k_val, 4), "")

            add_computed_equation(doc, "Lever arm ratio:", "j",
                OMath().num(1).minus().frac(OMath().var("k"), OMath().num(3)),
                round(j_val, 4), "")

            add_computed_equation(doc, "Steel stress:", "f",
                OMath().frac(
                    OMath().var("M", sub="s"),
                    OMath().var("A", sub="s").dot().var("j").dot().var("d")),
                round(fs_ksi, 4), "ksi", sub="s")

            add_computed_equation(doc, "Effective cover:", "d",
                OMath().text("cover").plus().frac(OMath().var("d", sub="b"), OMath().num(2)),
                round(dc_val, 4), "in", sub="c")

            add_computed_equation(doc, "Effective tension area:", "A",
                OMath().num(2).dot().var("d", sub="c").dot().var("s"),
                round(A_val, 4), "in\u00b2")

            add_computed_equation(doc, "Crack width parameter:", "Z",
                OMath().var("f", sub="s").dot()
                      .paren(OMath().var("d", sub="c").dot().var("A")).text("\u00b9\u2044\u00b3"),
                round(Zs_val, 4), "kip/in", sub="s",
                reference=f"[Limit = {Zs_lim:.0f}]")

            status = cw.get("status", "N/A")
            check_str = "\u2264" if Zs_val <= Zs_lim else ">"
            _add_paragraph(doc, f"Check: Zs = {_fmt(Zs_val, 2)} {check_str} {Zs_lim:.0f}  \u2192  {_status_text(status)}")

            doc.add_paragraph()

        doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 12: D/C SUMMARY
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "10. Demand-to-Capacity Summary", level=1)

    # D/C bar chart image
    dc_fig = _build_dc_chart(checks)
    if dc_fig is not None:
        dc_img = _plotly_to_image(dc_fig, width=800, height=max(400, 38 * 13))
        if dc_img:
            _add_image_from_bytes(doc, dc_img, width=Inches(6),
                                  caption="Figure 3: Demand-to-Capacity Ratio Summary")
        else:
            _add_paragraph(doc, "D/C chart could not be generated.", italic=True)

    doc.add_paragraph()

    # Summary table
    _add_heading(doc, "Summary Table", level=2)
    summary_headers = ["Check", "D/C Ratio", "Status"]
    summary_rows = []

    for label in ["STEMWALL", "BASESLAB"]:
        grp = checks.get(label, {})
        sh = grp.get("shear", {})
        summary_rows.append([f"{label} Shear", _fmt(sh.get("dc_ratio", 0), 4), _status_text(sh.get("status", "N/A"))])

        for direction, key in [("Mx+", "flexure_mx_pos"), ("Mx-", "flexure_mx_neg"),
                               ("My+", "flexure_my_pos"), ("My-", "flexure_my_neg")]:
            fr = grp.get(key, {})
            summary_rows.append([
                f"{label} Flexure {direction}",
                _fmt(fr.get("dc_ratio", 0), 4),
                _status_text(fr.get("status", "N/A")),
            ])

        mr = grp.get("min_rebar", {})
        summary_rows.append([f"{label} Min Rebar", f"As={_fmt(mr.get('As_provided', 0), 4)} vs {_fmt(mr.get('As_min', 0), 4)}", _status_text(mr.get("status", "N/A"))])

        for dir_label, key in [("Mx", "crack_mx"), ("My", "crack_my")]:
            cw = grp.get(key, {})
            summary_rows.append([
                f"{label} Crack {dir_label}",
                f"Zs={_fmt(cw.get('Zs', 0), 2)}",
                _status_text(cw.get("status", "N/A")),
            ])

    # Stability rows
    summary_rows.append(["Sliding FOS", _fmt(stab.get("fos_sliding", 0), 4), "PASS" if stab.get("fos_sliding", 0) >= 1.5 else "FAIL"])
    summary_rows.append(["Overturning FOS", _fmt(stab.get("fos_overturning", 0), 4), "PASS" if stab.get("fos_overturning", 0) >= 1.5 else "FAIL"])
    summary_rows.append(["Bearing Pressure", _fmt(stab.get("dc_bearing", 0), 4), "PASS" if stab.get("dc_bearing", 0) <= 1.0 else "FAIL"])

    _add_data_table(doc, summary_headers, summary_rows)

    doc.add_page_break()

    # ══════════════════════════════════════════════════════════════════
    # SECTION 13: CONCLUSION
    # ══════════════════════════════════════════════════════════════════

    _add_heading(doc, "11. Conclusion", level=1)

    # Count passes and fails
    pass_count = sum(1 for r in summary_rows if r[2] == "PASS")
    fail_count = sum(1 for r in summary_rows if r[2] == "FAIL")
    check_count = sum(1 for r in summary_rows if r[2] == "CHECK")
    total_checks = len(summary_rows)

    _add_paragraph(doc, f"Total design checks performed: {total_checks}")
    _add_paragraph(doc, f"Checks passing: {pass_count}")
    if fail_count > 0:
        _add_paragraph(doc, f"Checks failing: {fail_count}")
    if check_count > 0:
        _add_paragraph(doc, f"Checks requiring review: {check_count}")

    doc.add_paragraph()

    if fail_count == 0 and check_count == 0:
        _add_paragraph(doc, "OVERALL ASSESSMENT: ALL CHECKS PASS", bold=True)
        _add_paragraph(doc,
            f"The {s.get('struct_type', 'retaining wall')} as designed satisfies all "
            f"strength, serviceability, and stability requirements per "
            f"ACI 350-06, EM 1110-2-2104, and EM 1110-2-2100."
        )
    elif fail_count == 0:
        _add_paragraph(doc, "OVERALL ASSESSMENT: PASSES WITH ITEMS TO REVIEW", bold=True)
        _add_paragraph(doc,
            f"The {s.get('struct_type', 'retaining wall')} passes all critical "
            f"design checks. {check_count} item(s) flagged for engineering review."
        )
    else:
        _add_paragraph(doc, "OVERALL ASSESSMENT: DESIGN DOES NOT SATISFY ALL CHECKS", bold=True)
        _add_paragraph(doc,
            f"The {s.get('struct_type', 'retaining wall')} fails {fail_count} of "
            f"{total_checks} design checks. Revisions to geometry, reinforcement, "
            f"or loading are required."
        )

        # List failing checks
        _add_paragraph(doc, "Failing checks:", bold=True)
        for r in summary_rows:
            if r[2] == "FAIL":
                p = doc.add_paragraph(f"{r[0]}: {r[1]}", style="List Bullet")
                for run in p.runs:
                    run.font.name = FONT_BODY
                    run.font.size = FONT_SIZE_BODY

    doc.add_paragraph()
    _add_paragraph(doc, "Design Codes Applied:", bold=True)
    code_rows = [
        ("Design Code", s.get("designCode", "USACE EM 1110-2-2104")),
        ("Load Code", s.get("loadCode", "ASCE 7-22")),
        ("Concrete Code", s.get("concreteCode", "ACI 318-19")),
    ]
    _add_two_col_table(doc, code_rows, col_widths=[2.5, 4.0])

    doc.add_paragraph()

    # Signature block
    doc.add_paragraph()
    doc.add_paragraph()
    sig_table = doc.add_table(rows=2, cols=2)
    sig_table.rows[0].cells[0].text = "Prepared by:"
    sig_table.rows[0].cells[1].text = "Reviewed by:"
    sig_table.rows[1].cells[0].text = f"\n\n________________________\n{s.get('proj_designed_by', '')}"
    sig_table.rows[1].cells[1].text = "\n\n________________________\n"

    for row in sig_table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.name = FONT_BODY
                    run.font.size = FONT_SIZE_BODY

    # ══════════════════════════════════════════════════════════════════
    # SAVE TO BYTES
    # ══════════════════════════════════════════════════════════════════

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
