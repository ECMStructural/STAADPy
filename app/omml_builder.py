"""
omml_builder.py
Fluent builder API for constructing OMML (Office Math Markup Language) XML
elements compatible with python-docx.  Used to render Mathcad-style equations
in Word calculation reports.

Usage example::

    eq = (
        OMath()
        .var("E", sub="c")
        .assign()
        .num(57000).dot()
        .sqrt(OMath().var("f", sub="c", sup="'"))
        .equals()
        .num(3_605_000).space().text("psi")
    )
    add_math_paragraph(doc, eq, description="Modulus of elasticity of concrete")
"""

from __future__ import annotations

from lxml import etree

# ══════════════════════════════════════════════════════════════════════════════
# CONSTANTS
# ══════════════════════════════════════════════════════════════════════════════

MATH_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NSMAP = {"m": MATH_NS, "w": WORD_NS}

# Greek letter map — lowercase + select uppercase
GREEK: dict[str, str] = {
    # lowercase
    "alpha":   "\u03B1",
    "beta":    "\u03B2",
    "gamma":   "\u03B3",
    "delta":   "\u03B4",
    "epsilon": "\u03B5",
    "zeta":    "\u03B6",
    "eta":     "\u03B7",
    "theta":   "\u03B8",
    "lambda":  "\u03BB",
    "mu":      "\u03BC",
    "nu":      "\u03BD",
    "pi":      "\u03C0",
    "rho":     "\u03C1",
    "sigma":   "\u03C3",
    "tau":     "\u03C4",
    "phi":     "\u03C6",
    "omega":   "\u03C9",
    # uppercase
    "Gamma":   "\u0393",
    "Delta":   "\u0394",
    "Sigma":   "\u03A3",
    "Phi":     "\u03A6",
    "Omega":   "\u03A9",
}


# ══════════════════════════════════════════════════════════════════════════════
# HELPER: MATH RUN
# ══════════════════════════════════════════════════════════════════════════════

def _math_run(text_content: str) -> etree._Element:
    """
    Build ``<m:r><m:t xml:space="preserve">text_content</m:t></m:r>``.
    """
    r = etree.Element(f"{{{MATH_NS}}}r", nsmap=NSMAP)
    t = etree.SubElement(r, f"{{{MATH_NS}}}t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text_content
    return r


# ══════════════════════════════════════════════════════════════════════════════
# OMath FLUENT BUILDER
# ══════════════════════════════════════════════════════════════════════════════

class OMath:
    """Fluent builder that accumulates OMML child elements and produces an
    ``<m:oMath>`` lxml element via :meth:`build`."""

    def __init__(self) -> None:
        self._children: list[etree._Element] = []

    # ── helpers ───────────────────────────────────────────────────────────

    def _append(self, el: etree._Element) -> "OMath":
        self._children.append(el)
        return self

    # ── text / numbers ───────────────────────────────────────────────────

    def text(self, s: str) -> "OMath":
        """Append a plain text math run."""
        return self._append(_math_run(s))

    def num(self, value, fmt: str | None = None) -> "OMath":
        """Append a formatted number.

        * *fmt* — Python format spec (e.g. ``".2f"``).  When *None* the
          number is auto-formatted with comma separators for values >= 1000.
        """
        if fmt is not None:
            s = format(value, fmt)
        else:
            if isinstance(value, float):
                # Format float, then add commas to integer part
                s = str(value)
                if abs(value) >= 1000:
                    int_part, _, dec_part = s.partition(".")
                    int_part = f"{int(int_part):,}"
                    s = f"{int_part}.{dec_part}" if dec_part else int_part
            else:
                if abs(value) >= 1000:
                    s = f"{value:,}"
                else:
                    s = str(value)
        return self._append(_math_run(s))

    # ── variables with optional sub/superscript ──────────────────────────

    def var(self, name: str, sub: str | None = None, sup: str | None = None) -> "OMath":
        """Append a variable, optionally with subscript and/or superscript."""
        base_run = _math_run(name)

        if sub is not None and sup is not None:
            # m:sSubSup
            el = etree.Element(f"{{{MATH_NS}}}sSubSup", nsmap=NSMAP)
            e = etree.SubElement(el, f"{{{MATH_NS}}}e")
            e.append(base_run)
            sub_el = etree.SubElement(el, f"{{{MATH_NS}}}sub")
            sub_el.append(_math_run(sub))
            sup_el = etree.SubElement(el, f"{{{MATH_NS}}}sup")
            sup_el.append(_math_run(sup))
            return self._append(el)

        if sub is not None:
            # m:sSub
            el = etree.Element(f"{{{MATH_NS}}}sSub", nsmap=NSMAP)
            e = etree.SubElement(el, f"{{{MATH_NS}}}e")
            e.append(base_run)
            sub_el = etree.SubElement(el, f"{{{MATH_NS}}}sub")
            sub_el.append(_math_run(sub))
            return self._append(el)

        if sup is not None:
            # m:sSup
            el = etree.Element(f"{{{MATH_NS}}}sSup", nsmap=NSMAP)
            e = etree.SubElement(el, f"{{{MATH_NS}}}e")
            e.append(base_run)
            sup_el = etree.SubElement(el, f"{{{MATH_NS}}}sup")
            sup_el.append(_math_run(sup))
            return self._append(el)

        # Plain variable — just a run
        return self._append(base_run)

    def greek(self, letter: str, sub: str | None = None, sup: str | None = None) -> "OMath":
        """Append a Greek letter (looked up from :data:`GREEK`), with
        optional subscript/superscript.  Delegates to :meth:`var`."""
        symbol = GREEK[letter]
        return self.var(symbol, sub=sub, sup=sup)

    # ── operators ────────────────────────────────────────────────────────

    def assign(self) -> "OMath":
        """\u2254  (colon-equals)"""
        return self._append(_math_run(" \u2254 "))

    def equals(self) -> "OMath":
        """= sign."""
        return self._append(_math_run(" = "))

    def plus(self) -> "OMath":
        """+ sign."""
        return self._append(_math_run(" + "))

    def minus(self) -> "OMath":
        """\u2212 (true minus)."""
        return self._append(_math_run(" \u2212 "))

    def dot(self) -> "OMath":
        """\u00B7 (middle dot / multiplication)."""
        return self._append(_math_run("\u00B7"))

    def times(self) -> "OMath":
        """\u00D7 (multiplication sign)."""
        return self._append(_math_run(" \u00D7 "))

    def ge(self) -> "OMath":
        """\u2265 (greater-than or equal)."""
        return self._append(_math_run(" \u2265 "))

    def le(self) -> "OMath":
        """\u2264 (less-than or equal)."""
        return self._append(_math_run(" \u2264 "))

    def space(self) -> "OMath":
        """Thin space."""
        return self._append(_math_run(" "))

    # ── structures ───────────────────────────────────────────────────────

    def frac(self, numerator: "OMath", denominator: "OMath") -> "OMath":
        """Append a fraction ``m:f`` element.

        *numerator* and *denominator* are :class:`OMath` instances whose
        built children are placed inside ``m:num`` and ``m:den``.
        """
        f_el = etree.Element(f"{{{MATH_NS}}}f", nsmap=NSMAP)

        num_el = etree.SubElement(f_el, f"{{{MATH_NS}}}num")
        num_built = numerator.build()
        for child in list(num_built):
            num_el.append(child)

        den_el = etree.SubElement(f_el, f"{{{MATH_NS}}}den")
        den_built = denominator.build()
        for child in list(den_built):
            den_el.append(child)

        return self._append(f_el)

    def sqrt(self, content: "OMath") -> "OMath":
        """Append a square-root ``m:rad`` element.

        Sets ``m:degHide val="1"`` to suppress the degree indicator and
        places *content*'s children inside ``m:e``.
        """
        rad = etree.Element(f"{{{MATH_NS}}}rad", nsmap=NSMAP)

        # m:radPr / m:degHide val="1"
        rad_pr = etree.SubElement(rad, f"{{{MATH_NS}}}radPr")
        deg_hide = etree.SubElement(rad_pr, f"{{{MATH_NS}}}degHide")
        deg_hide.set(f"{{{MATH_NS}}}val", "1")

        # empty m:deg (required by schema)
        etree.SubElement(rad, f"{{{MATH_NS}}}deg")

        # m:e with content
        e = etree.SubElement(rad, f"{{{MATH_NS}}}e")
        content_built = content.build()
        for child in list(content_built):
            e.append(child)

        return self._append(rad)

    def paren(self, content: "OMath") -> "OMath":
        """Append a delimiter (parentheses) ``m:d`` element."""
        d = etree.Element(f"{{{MATH_NS}}}d", nsmap=NSMAP)

        # m:dPr
        dpr = etree.SubElement(d, f"{{{MATH_NS}}}dPr")
        beg = etree.SubElement(dpr, f"{{{MATH_NS}}}begChr")
        beg.set(f"{{{MATH_NS}}}val", "(")
        end = etree.SubElement(dpr, f"{{{MATH_NS}}}endChr")
        end.set(f"{{{MATH_NS}}}val", ")")

        # m:e with content
        e = etree.SubElement(d, f"{{{MATH_NS}}}e")
        content_built = content.build()
        for child in list(content_built):
            e.append(child)

        return self._append(d)

    def func(self, name: str, content: "OMath") -> "OMath":
        """Append a function name followed by its parenthesized argument.

        E.g. ``func("tan", OMath().greek("phi"))`` produces ``tan(phi)``.
        """
        self._append(_math_run(name))
        return self.paren(content)

    # ── build ────────────────────────────────────────────────────────────

    def build(self) -> etree._Element:
        """Return the assembled ``<m:oMath>`` element."""
        root = etree.Element(f"{{{MATH_NS}}}oMath", nsmap=NSMAP)
        for child in self._children:
            root.append(child)
        return root


# ══════════════════════════════════════════════════════════════════════════════
# INTEGRATION FUNCTIONS (python-docx helpers)
# ══════════════════════════════════════════════════════════════════════════════

def add_math_paragraph(doc, omath: OMath, description: str | None = None,
                       reference: str | None = None):
    """Add a paragraph containing an OMML equation to *doc*.

    Parameters
    ----------
    doc : docx.Document
        The python-docx Document.
    omath : OMath
        The equation builder (will be ``.build()``-ed).
    description : str, optional
        Text placed before the equation (e.g. "Modulus of elasticity:").
    reference : str, optional
        Reference tag placed after the equation (e.g. "[ACI 318-19 Table 19.2.2.1]").
    """
    para = doc.add_paragraph()

    if description:
        run = para.add_run(f"{description}    ")
        run.font.size = _pt(9)

    # Inject OMML into paragraph XML
    omath_el = omath.build()
    para._element.append(omath_el)

    if reference:
        run = para.add_run(f"    {reference}")
        run.font.size = _pt(9)
        run.font.color.rgb = _rgb(0x80, 0x80, 0x80)

    return para


def add_simple_assignment(doc, description: str, var_name: str, value,
                          unit: str = "", reference: str | None = None,
                          sub: str | None = None):
    """Shortcut: ``var := value unit``.

    Parameters
    ----------
    doc : docx.Document
    description : str
        Description text before the equation.
    var_name : str
        Variable name (left-hand side).
    value : int | float
        The numeric value.
    unit : str
        Unit string (e.g. "psi", "pcf").
    reference : str, optional
        Reference tag.
    sub : str, optional
        Subscript for the variable.
    """
    eq = OMath().var(var_name, sub=sub).assign().num(value)
    if unit:
        eq.space().text(unit)
    return add_math_paragraph(doc, eq, description=description, reference=reference)


def add_computed_equation(doc, description: str, var_name: str,
                          formula_omath: OMath, result, unit: str = "",
                          reference: str | None = None, sub: str | None = None):
    """Shortcut: ``var := formula = result unit``.

    Parameters
    ----------
    doc : docx.Document
    description : str
    var_name : str
    formula_omath : OMath
        The symbolic formula (middle part of the equation).
    result : int | float
        Computed numeric result.
    unit : str
    reference : str, optional
    sub : str, optional
    """
    eq = OMath().var(var_name, sub=sub).assign()

    # Extract children from the formula and append to this equation
    formula_built = formula_omath.build()
    for child in list(formula_built):
        eq._children.append(child)

    eq.equals().num(result)
    if unit:
        eq.space().text(unit)

    return add_math_paragraph(doc, eq, description=description, reference=reference)


# ── tiny helpers (avoid importing from report_generator) ─────────────────

def _pt(size):
    """Return a Pt size without importing at module level."""
    from docx.shared import Pt
    return Pt(size)


def _rgb(r, g, b):
    """Return an RGBColor without importing at module level."""
    from docx.shared import RGBColor
    return RGBColor(r, g, b)
