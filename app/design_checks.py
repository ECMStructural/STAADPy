"""
design_checks.py
Structural design checks per ACI 350-20, EM 1110-2-2104, EM 1110-2-2100.

Tasks 1-7 of Stage 4: shear, flexure, minimum reinforcement, crack width,
stability, and the run_all_checks orchestrator.

ACI 350-20 Key Requirements:
  - Sanitary Durability Factor (Sd) per Section 9.2.6
  - Crack width control per Section 24.3 (Frosch model)
  - Environmental exposure categories per Section 4.3
"""

import math

# ══════════════════════════════════════════════════════════════════════════════
# CONSTANTS & DATA
# ══════════════════════════════════════════════════════════════════════════════

# ACI standard rebar database: {size_number: (diameter_in, area_in2)}
REBAR_DB = {
    3: (0.375, 0.11),
    4: (0.500, 0.20),
    5: (0.625, 0.31),
    6: (0.750, 0.44),
    7: (0.875, 0.60),
    8: (1.000, 0.79),
    9: (1.128, 1.00),
    10: (1.270, 1.27),
    11: (1.410, 1.56),
}

DEFAULT_REBAR = {
    "size": 6,
    "spacing": 9.0,
    "cover_pos": 3.0,
    "cover_neg": 3.0,
}

PHI_F = 0.90          # Flexural strength reduction factor
PHI_S = 0.75          # Shear strength reduction factor
LAMBDA_C = 1.0        # Lightweight-concrete factor (1.0 = normal weight)
ES = 29000.0           # Steel modulus of elasticity (ksi)

# ── ACI 350-20 Section 9.2.6: Sanitary Durability Factor (Sd) ──
# Applied to factored demands: U_design = Sd × U
SD_FLEXURE = {"Normal": 1.3, "Severe": 1.3}       # ACI 350-20 Table 9.2.6
SD_TENSION = {"Normal": 1.65, "Severe": 1.65}     # ACI 350-20 Table 9.2.6
SD_SHEAR = {"Normal": 1.0, "Severe": 1.0}         # Shear: Sd not applied per 9.2.6

# ── ACI 350-20 Section 24.3: Crack Width Limits ──
# Maximum crack width (inches) by exposure category (Section 4.3)
CRACK_WIDTH_LIMITS = {
    "Normal": 0.010,    # ACI 350-20 Table 24.3.1 — normal environmental exposure
    "Severe": 0.004,    # ACI 350-20 Table 24.3.1 — severe (liquid-retaining)
}

# Legacy Z-factor limits (ACI 350-06 reference for backward compatibility)
ZS_LIMIT_NORMAL = 115.0   # kip/in — normal exposure (ACI 350-06 Sec. 10.6)
ZS_LIMIT_SEVERE = 95.0    # kip/in — severe exposure (ACI 350-06 Sec. 10.6)


# ══════════════════════════════════════════════════════════════════════════════
# TASK 1 — SHEAR CHECK (one-way shear on a 1-ft strip)
# ══════════════════════════════════════════════════════════════════════════════

def shear_check(thickness_in, cover_in, db_in, fc_psi, Vu_kip,
                phi_s=PHI_S, exposure="Normal"):
    """
    One-way shear check per ACI 350-20 Sec. 22.5 / EM 1110-2-2104 Eq 5-1.

    Sd factor per ACI 350-20 Sec. 9.2.6 is applied to the shear demand.

    Parameters
    ----------
    thickness_in : float   – Section thickness (inches).
    cover_in     : float   – Clear cover to outermost bar (inches).
    db_in        : float   – Bar diameter (inches).
    fc_psi       : float   – Concrete compressive strength (psi).
    Vu_kip       : float   – Factored shear demand (kip per ft width).
    phi_s        : float   – Shear strength reduction factor (default 0.75).
    exposure     : str     – Exposure category per ACI 350-20 Sec. 4.3.

    Returns
    -------
    dict with Vu, Vu_Sd, Vc, phi_Vc, d, dc_ratio, Sd, status.
    """
    b = 12.0  # 1-ft strip width (in)
    d = thickness_in - cover_in - db_in - 0.5 * db_in
    if d <= 0:
        d = thickness_in * 0.8  # fallback for very thin sections

    Sd = SD_SHEAR.get(exposure, 1.0)
    Vu = abs(Vu_kip)
    Vu_Sd = Vu * Sd  # ACI 350-20 Sec. 9.2.6: factored demand × Sd

    # Vc = 2 * sqrt(f'c) * b * d   (lb), convert to kip — ACI 350-20 Eq. 22.5.5.1
    Vc = 2.0 * math.sqrt(fc_psi) * b * d / 1000.0

    phi_Vc = phi_s * Vc
    dc_ratio = Vu_Sd / phi_Vc if phi_Vc > 0 else float("inf")
    status = "PASS" if dc_ratio <= 1.0 else "FAIL"

    return {
        "Vu": round(Vu, 4),
        "Vu_Sd": round(Vu_Sd, 4),
        "Sd": Sd,
        "Vc": round(Vc, 4),
        "phi_Vc": round(phi_Vc, 4),
        "d": round(d, 4),
        "dc_ratio": round(dc_ratio, 4),
        "status": status,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TASK 2 — FLEXURAL CHECK (ultimate moment on a 1-ft strip)
# ══════════════════════════════════════════════════════════════════════════════

def flexural_check(Mu_kip_ft, thickness_in, cover_in, db_in, Ab_in2,
                    spacing_in, fy_psi, fc_psi, phi_f=PHI_F, exposure="Normal"):
    """
    Flexural strength check per ACI 350-20 Sec. 22.2 / 22.3.

    Sd factor per ACI 350-20 Sec. 9.2.6 is applied to the moment demand.

    Parameters
    ----------
    Mu_kip_ft    : float – Factored moment demand (kip-ft).
    thickness_in : float – Section thickness (inches).
    cover_in     : float – Clear cover (inches).
    db_in        : float – Bar diameter (inches).
    Ab_in2       : float – Single bar area (in^2).
    spacing_in   : float – Bar spacing (inches).
    fy_psi       : float – Rebar yield strength (psi).
    fc_psi       : float – Concrete compressive strength (psi).
    phi_f        : float – Flexural strength reduction factor (default 0.90).
    exposure     : str   – Exposure category per ACI 350-20 Sec. 4.3.

    Returns
    -------
    dict with Mu, Mu_Sd, Mn, phi_Mn, As, d, a, dc_ratio, Sd, status.
    """
    b = 12.0  # 1-ft strip
    d = thickness_in - cover_in - db_in - 0.5 * db_in
    if d <= 0:
        d = thickness_in * 0.8

    Sd = SD_FLEXURE.get(exposure, 1.3)
    Mu_Sd = abs(Mu_kip_ft) * Sd  # ACI 350-20 Sec. 9.2.6: Sd × U

    # Steel area per foot of width
    As = Ab_in2 * (b / spacing_in)

    # Whitney stress block depth — ACI 350-20 Sec. 22.2.2.4.1
    a = As * fy_psi / (0.85 * fc_psi * b)

    # Nominal moment  (As * fy * (d - a/2))  in lb-in  ->  kip-ft
    Mn = As * fy_psi * (d - a / 2.0) / 12000.0

    phi_Mn = phi_f * Mn
    dc_ratio = Mu_Sd / phi_Mn if phi_Mn > 0 else float("inf")
    status = "PASS" if dc_ratio <= 1.0 else "FAIL"

    return {
        "Mu": round(Mu_kip_ft, 4),
        "Mu_Sd": round(Mu_Sd, 4),
        "Sd": Sd,
        "Mn": round(Mn, 4),
        "phi_Mn": round(phi_Mn, 4),
        "As": round(As, 4),
        "d": round(d, 4),
        "a": round(a, 4),
        "dc_ratio": round(dc_ratio, 4),
        "status": status,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TASK 3 — MINIMUM REINFORCEMENT CHECK (ACI 350-20 / EM 1110-2-2104)
# ══════════════════════════════════════════════════════════════════════════════

def min_rebar_check(As_provided, thickness_in, cover_in, db_in, fc_psi,
                    fy_psi, phi_f=PHI_F):
    """
    Minimum reinforcement check per ACI 350-20 Sec. 7.6 and 9.6.

    Two criteria:
      1. Shrinkage & temperature: As_shrinkage = 0.0018 * b * h (ACI 350-20 Sec. 24.4)
      2. Cracking moment capacity: phi*Mn(As_mcr) >= 1.2 * Mcr (ACI 350-20 Sec. 9.6.1)

    Parameters
    ----------
    As_provided  : float – Provided steel area per foot of width (in^2/ft).
    thickness_in : float – Section thickness (inches).
    cover_in     : float – Clear cover (inches).
    db_in        : float – Bar diameter (inches).
    fc_psi       : float – Concrete compressive strength (psi).
    fy_psi       : float – Rebar yield strength (psi).
    phi_f        : float – Flexural reduction factor (default 0.90).

    Returns
    -------
    dict with As_provided, As_shrinkage, As_mcr, As_min, Mcr_kip_ft, status.
    """
    b = 12.0  # 1-ft strip
    h = thickness_in
    d = h - cover_in - db_in - 0.5 * db_in

    # --- Criterion 1: shrinkage & temperature ---
    As_shrinkage = 0.0018 * b * h

    # --- Criterion 2: 1.2 * Mcr ---
    fr = 7.5 * LAMBDA_C * math.sqrt(fc_psi)        # modulus of rupture (psi)
    Ig = b * h ** 3 / 12.0                           # gross moment of inertia (in^4)
    yt = h / 2.0                                     # distance to extreme fiber (in)
    Mcr = fr * Ig / yt                               # cracking moment (lb-in)

    # Target moment the steel must resist: 1.2 * Mcr (lb-in)
    target = 1.2 * Mcr

    # Iterative solve for As_mcr:
    #   phi_f * As * fy * (d - a/2) >= target
    #   a = As * fy / (0.85 * fc * b)
    # Initial guess: ignore a/2
    As_guess = target / (phi_f * fy_psi * d)

    # One refinement using the computed stress-block depth
    a_guess = As_guess * fy_psi / (0.85 * fc_psi * b)
    As_mcr = target / (phi_f * fy_psi * (d - a_guess / 2.0))

    # Governing minimum
    As_min = max(As_shrinkage, As_mcr)

    Mcr_kip_ft = Mcr / 12000.0  # lb-in -> kip-ft

    status = "PASS" if As_provided >= As_min else "FAIL"

    return {
        "As_provided": round(As_provided, 4),
        "As_shrinkage": round(As_shrinkage, 4),
        "As_mcr": round(As_mcr, 4),
        "As_min": round(As_min, 4),
        "Mcr_kip_ft": round(Mcr_kip_ft, 4),
        "status": status,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TASK 4 — CRACK WIDTH CHECK (Frosch model, ACI 350-20 Sec. 24.3)
# ══════════════════════════════════════════════════════════════════════════════

def crack_width_check(Ms_kip_ft, thickness_in, cover_in, db_in, Ab_in2,
                      spacing_in, fy_psi, fc_psi, Es_ksi=ES,
                      exposure="Normal"):
    """
    Crack-width serviceability check per ACI 350-20 Sec. 24.3.

    Uses the Frosch model (direct crack width calculation):
      w = 2 * (fs / Es) * beta * sqrt(dc^2 + (s/2)^2)

    Where:
      beta = h / (h - kd)  (strain gradient amplification factor)
      dc   = cover to center of nearest bar
      s    = bar spacing

    Limits per ACI 350-20 Table 24.3.1:
      Normal exposure:  w_max = 0.010 in
      Severe exposure:  w_max = 0.004 in

    Also computes legacy Z-factor (ACI 350-06) for reference.

    Parameters
    ----------
    Ms_kip_ft    : float – Service-level moment (kip-ft).
    thickness_in : float – Section thickness (inches).
    cover_in     : float – Clear cover (inches).
    db_in        : float – Bar diameter (inches).
    Ab_in2       : float – Single bar area (in^2).
    spacing_in   : float – Bar spacing (inches).
    fy_psi       : float – Rebar yield strength (psi).
    fc_psi       : float – Concrete compressive strength (psi).
    Es_ksi       : float – Steel elastic modulus (ksi, default 29 000).
    exposure     : str   – Exposure category per ACI 350-20 Sec. 4.3.

    Returns
    -------
    dict with w_calc, w_max, Ms_kip_ft, fs_ksi, dc, beta, spacing_in,
         Zs, Zs_limit, n, k, j, exposure, status.
    """
    b = 12.0
    h = thickness_in
    d = h - cover_in - db_in - 0.5 * db_in
    if d <= 0:
        d = h * 0.8

    # Steel area per foot of width
    As = Ab_in2 * (b / spacing_in)

    # Modular ratio
    Ec_psi = 57000.0 * math.sqrt(fc_psi)      # psi
    Ec_ksi = Ec_psi / 1000.0                    # ksi
    n = Es_ksi / Ec_ksi

    # Cracked-section parameters (elastic, transformed)
    rho = As / (b * d)
    k = math.sqrt(2.0 * rho * n + (rho * n) ** 2) - rho * n
    j = 1.0 - k / 3.0

    # Service stress in steel (work in lb-in then convert)
    Ms_lb_in = Ms_kip_ft * 12000.0              # kip-ft -> lb-in
    fs_psi = Ms_lb_in / (As * j * d) if (As * j * d) > 0 else 0.0
    fs_ksi = fs_psi / 1000.0

    # ── ACI 350-20 Sec. 24.3: Frosch crack width model ──
    dc = cover_in + db_in / 2.0
    kd = k * d  # neutral axis depth
    beta = h / (h - kd) if (h - kd) > 0 else 1.0  # strain gradient factor

    # Crack width: w = 2 * (fs/Es) * beta * sqrt(dc^2 + (s/2)^2)
    w_calc = 2.0 * (fs_ksi / Es_ksi) * beta * math.sqrt(dc ** 2 + (spacing_in / 2.0) ** 2)

    # Limit per ACI 350-20 Table 24.3.1
    w_max = CRACK_WIDTH_LIMITS.get(exposure, 0.010)

    # ── Legacy Z-factor (ACI 350-06 reference) ──
    A = 2.0 * dc * spacing_in
    Zs = fs_ksi * (dc * A) ** (1.0 / 3.0)
    Zs_limit = ZS_LIMIT_SEVERE if exposure == "Severe" else ZS_LIMIT_NORMAL

    status = "PASS" if w_calc <= w_max else "FAIL"

    return {
        "w_calc": round(w_calc, 6),
        "w_max": w_max,
        "Ms_kip_ft": round(Ms_kip_ft, 4),
        "fs_ksi": round(fs_ksi, 4),
        "dc": round(dc, 4),
        "beta": round(beta, 4),
        "spacing_in": round(spacing_in, 4),
        "Zs": round(Zs, 4),
        "Zs_limit": round(Zs_limit, 4),
        "n": round(n, 4),
        "k": round(k, 4),
        "j": round(j, 4),
        "exposure": exposure,
        "status": status,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TASK 5 — STABILITY CHECKS (EM 1110-2-2100)
# ══════════════════════════════════════════════════════════════════════════════

def stability_checks(H, B_base, T_base, T_stem, toe_length, gamma_soil,
                     gamma_w, diff_head, K0, Ka, Kp, phi_deg, bearing_cap):
    """
    Global stability checks per EM 1110-2-2100.

    Parameters
    ----------
    H           : float – Wall height (ft).
    B_base      : float – Base slab width (ft).
    T_base      : float – Base slab thickness (ft).
    T_stem      : float – Stem thickness (ft).
    toe_length  : float – Toe length from front face of base to stem (ft).
    gamma_soil  : float – Soil unit weight (pcf or kcf — auto-detected).
    gamma_w     : float – Water unit weight (same unit system as soil).
    diff_head   : float – Differential water head (ft).
    K0          : float – At-rest earth pressure coefficient.
    Ka          : float – Active earth pressure coefficient.
    Kp          : float – Passive earth pressure coefficient.
    phi_deg     : float – Internal friction angle of soil (degrees).
    bearing_cap : float – Allowable bearing capacity (ksf).

    Returns
    -------
    dict with fos_sliding, fos_overturning, q_max, dc_bearing,
         resultant_location, eccentricity, kern, forces.
    """
    gamma_c = 0.150   # concrete unit weight (kcf)

    # --- Lateral forces (kip/ft of wall run) ---
    Pw = gamma_w * diff_head ** 2 / 2.0          # hydrostatic (triangular)
    Pe = K0 * gamma_soil * H ** 2 / 2.0          # at-rest earth pressure

    # --- Vertical forces (kip/ft of wall run) ---
    W_slab = gamma_c * B_base * T_base
    W_stem = gamma_c * T_stem * H
    W = W_slab + W_stem                          # total self-weight

    # --- Overturning moments about toe (kip-ft/ft) ---
    Mo = Pw * diff_head / 3.0 + Pe * H / 3.0     # driving (overturning)

    # --- Resisting moments about toe (kip-ft/ft) ---
    Mr = W_slab * B_base / 2.0 + W_stem * toe_length

    # --- Factor of safety: overturning ---
    fos_overturning = Mr / Mo if Mo > 0 else float("inf")

    # --- Factor of safety: sliding (friction only, no passive) ---
    H_lateral = Pw + Pe                           # total horizontal force
    fos_sliding = (W * math.tan(math.radians(phi_deg))) / H_lateral \
        if H_lateral > 0 else float("inf")

    # --- Resultant location & bearing pressure ---
    # Distance from toe to resultant of vertical forces
    resultant_location = (Mr - Mo) / W if W > 0 else B_base / 2.0
    eccentricity = B_base / 2.0 - resultant_location
    kern = B_base / 6.0

    # Meyerhof / trapezoidal bearing pressure
    if abs(eccentricity) <= kern:
        # Resultant within kern — trapezoidal
        q_max = (W / B_base) * (1.0 + 6.0 * eccentricity / B_base)
    else:
        # Resultant outside kern — triangular (partial contact)
        q_max = (2.0 * W) / (3.0 * resultant_location) \
            if resultant_location > 0 else float("inf")

    dc_bearing = q_max / bearing_cap if bearing_cap > 0 else float("inf")

    forces = {
        "Pw": round(Pw, 4),
        "Pe": round(Pe, 4),
        "W": round(W, 4),
        "W_slab": round(W_slab, 4),
        "W_stem": round(W_stem, 4),
        "Mo": round(Mo, 4),
        "Mr": round(Mr, 4),
    }

    # Resultant location description (EM 2100 Table 3-5)
    if abs(eccentricity) <= kern:
        resultant_desc = "Within Kern (100% base in compression)"
    elif abs(eccentricity) <= B_base / 2.0:
        resultant_desc = "Outside Kern but Within Base"
    else:
        resultant_desc = "Outside Base — FAILS Overturning"

    return {
        "fos_sliding": round(fos_sliding, 4),
        "fos_overturning": round(fos_overturning, 4),
        "q_max": round(q_max, 4),
        "dc_bearing": round(dc_bearing, 4),
        "resultant_location": resultant_desc,
        "resultant_distance": round(resultant_location, 4),
        "eccentricity": round(eccentricity, 4),
        "kern": round(kern, 4),
        "forces": forces,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TASK 6 & 7 — RUN ALL CHECKS (orchestrator)
# ══════════════════════════════════════════════════════════════════════════════

def _envelope_stresses(summary, load_cases):
    """
    Envelope max/min across all load cases for the 8 stress keys.
    Also tracks the governing load case ID for each max/min.

    Parameters
    ----------
    summary    : dict – {lc: {"Max SQX": ..., "Min SQX": ..., ...}}
    load_cases : list – list of load-case IDs to envelope over.

    Returns
    -------
    dict – {"Max SQX": val, "Min SQX": val, ...,
            "Gov Max SQX": lc_id, "Gov Min SQX": lc_id, ...}
    """
    stress_keys = ["SQX", "SQY", "MX", "MY", "MXY", "SX", "SY", "SXY"]
    gov = {}
    for k in stress_keys:
        max_val = -float("inf")
        max_lc = None
        min_val = float("inf")
        min_lc = None
        for lc in load_cases:
            if lc not in summary:
                continue
            v_max = summary[lc].get(f"Max {k}", 0.0)
            v_min = summary[lc].get(f"Min {k}", 0.0)
            if v_max > max_val:
                max_val = v_max
                max_lc = lc
            if v_min < min_val:
                min_val = v_min
                min_lc = lc
        gov[f"Max {k}"] = max_val if max_val != -float("inf") else 0.0
        gov[f"Min {k}"] = min_val if min_val != float("inf") else 0.0
        gov[f"Gov Max {k}"] = max_lc
        gov[f"Gov Min {k}"] = min_lc
    return gov


def _run_group_checks(gov, thickness_in, fc_psi, fy_ksi, rebar_cfg,
                      exposure="Normal"):
    """
    Run shear, flexure (4 faces), min-rebar, and crack-width checks for one
    structural group (stem or base).

    Parameters
    ----------
    gov          : dict – Enveloped stresses from _envelope_stresses.
    thickness_in : float – Member thickness in inches (STAAD base units).
    fc_psi       : float – Concrete strength in psi.
    fy_ksi       : float – Rebar yield strength in ksi.
    rebar_cfg    : dict – Rebar configuration (size, spacing, cover_pos,
                          cover_neg).
    exposure     : str  – ACI 350-20 Sec. 4.3 exposure category.

    Returns
    -------
    dict – All check results for this group.
    """
    fy_psi = fy_ksi * 1000.0

    bar_size = rebar_cfg.get("size", DEFAULT_REBAR["size"])
    spacing_in = rebar_cfg.get("spacing", DEFAULT_REBAR["spacing"])
    cover_pos = rebar_cfg.get("cover_pos", DEFAULT_REBAR["cover_pos"])
    cover_neg = rebar_cfg.get("cover_neg", DEFAULT_REBAR["cover_neg"])

    db_in, Ab_in2 = REBAR_DB[bar_size]

    # ── Shear ──
    # COM API returns SQX/SQY in base units (kip/in^2 = ksi) regardless of SetInputUnits.
    # Vu = SQX(ksi) * thickness(in) * b(in=12 for 1-ft strip) = kip
    sqx_ksi = max(abs(gov["Max SQX"]), abs(gov["Min SQX"]))
    sqy_ksi = max(abs(gov["Max SQY"]), abs(gov["Min SQY"]))
    sq_gov_ksi = max(sqx_ksi, sqy_ksi)
    Vu_kip = sq_gov_ksi * thickness_in * 12.0  # ksi * in * in = kip

    # Determine governing shear LC
    gov_shear_lc = gov.get("Gov Max SQX") or gov.get("Gov Min SQX")

    shear = shear_check(
        thickness_in=thickness_in,
        cover_in=cover_pos,
        db_in=db_in,
        fc_psi=fc_psi,
        Vu_kip=Vu_kip,
        exposure=exposure,
    )
    shear["gov_lc"] = gov_shear_lc

    # ── Flexure: 4 directions (Mx+, Mx-, My+, My-) ──
    # STAAD returns plate moments in kip-ft/ft — directly usable as kip-ft per ft width.

    flexure_mx_pos = flexural_check(
        Mu_kip_ft=gov["Max MX"],
        thickness_in=thickness_in,
        cover_in=cover_pos,
        db_in=db_in,
        Ab_in2=Ab_in2,
        spacing_in=spacing_in,
        fy_psi=fy_psi,
        fc_psi=fc_psi,
        exposure=exposure,
    )
    flexure_mx_pos["gov_lc"] = gov.get("Gov Max MX")

    flexure_mx_neg = flexural_check(
        Mu_kip_ft=gov["Min MX"],
        thickness_in=thickness_in,
        cover_in=cover_neg,
        db_in=db_in,
        Ab_in2=Ab_in2,
        spacing_in=spacing_in,
        fy_psi=fy_psi,
        fc_psi=fc_psi,
        exposure=exposure,
    )
    flexure_mx_neg["gov_lc"] = gov.get("Gov Min MX")

    flexure_my_pos = flexural_check(
        Mu_kip_ft=gov["Max MY"],
        thickness_in=thickness_in,
        cover_in=cover_pos,
        db_in=db_in,
        Ab_in2=Ab_in2,
        spacing_in=spacing_in,
        fy_psi=fy_psi,
        fc_psi=fc_psi,
        exposure=exposure,
    )
    flexure_my_pos["gov_lc"] = gov.get("Gov Max MY")

    flexure_my_neg = flexural_check(
        Mu_kip_ft=gov["Min MY"],
        thickness_in=thickness_in,
        cover_in=cover_neg,
        db_in=db_in,
        Ab_in2=Ab_in2,
        spacing_in=spacing_in,
        fy_psi=fy_psi,
        fc_psi=fc_psi,
        exposure=exposure,
    )
    flexure_my_neg["gov_lc"] = gov.get("Gov Min MY")

    # ── Minimum reinforcement ──
    As_provided = Ab_in2 * (12.0 / spacing_in)

    min_rebar = min_rebar_check(
        As_provided=As_provided,
        thickness_in=thickness_in,
        cover_in=cover_pos,
        db_in=db_in,
        fc_psi=fc_psi,
        fy_psi=fy_psi,
    )

    # ── Crack width: service moments Mx and My ──
    # Use absolute governing moment for crack check (service level ~ max absolute)
    Ms_mx = max(abs(gov["Max MX"]), abs(gov["Min MX"]))
    Ms_my = max(abs(gov["Max MY"]), abs(gov["Min MY"]))

    crack_mx = crack_width_check(
        Ms_kip_ft=Ms_mx,
        thickness_in=thickness_in,
        cover_in=cover_pos,
        db_in=db_in,
        Ab_in2=Ab_in2,
        spacing_in=spacing_in,
        fy_psi=fy_psi,
        fc_psi=fc_psi,
        exposure=exposure,
    )

    crack_my = crack_width_check(
        Ms_kip_ft=Ms_my,
        thickness_in=thickness_in,
        cover_in=cover_pos,
        db_in=db_in,
        Ab_in2=Ab_in2,
        spacing_in=spacing_in,
        fy_psi=fy_psi,
        fc_psi=fc_psi,
        exposure=exposure,
    )

    return {
        "shear": shear,
        "flexure_mx_pos": flexure_mx_pos,
        "flexure_mx_neg": flexure_mx_neg,
        "flexure_my_pos": flexure_my_pos,
        "flexure_my_neg": flexure_my_neg,
        "min_rebar": min_rebar,
        "crack_mx": crack_mx,
        "crack_my": crack_my,
        "exposure": exposure,
        "rebar": {
            "size": bar_size,
            "db_in": db_in,
            "Ab_in2": Ab_in2,
            "spacing_in": spacing_in,
            "cover_pos": cover_pos,
            "cover_neg": cover_neg,
            "As_provided": round(As_provided, 4),
        },
        "governing_stresses": gov,
    }


def run_all_checks(stress_results, session_state, rebar_config=None,
                    rebar_stem=None, rebar_base=None):
    """
    Master orchestrator: runs every design check for both structural groups
    (STEMWALL and BASESLAB) and global stability.

    Per ACI 350-20:
      - Sd (sanitary durability factor) applied to demands (Sec. 9.2.6)
      - Crack width via Frosch model (Sec. 24.3)
      - Exposure category from session state (Sec. 4.3)

    Parameters
    ----------
    stress_results : dict
        {"stem": {..., "summary": {lc: {"Max SQX": ..., ...}}, "load_cases": [...]},
         "base": {..., "summary": {lc: {...}}, "load_cases": [...]}}

    session_state : dict-like
        Keys used:
            fc           – concrete strength (psi)
            fy           – rebar yield strength (ksi)
            stemThick    – stem thickness (ft)
            baseThick    – base slab thickness (ft)
            wallHeight   – wall height (ft)
            baseWidth    – base slab width (ft)
            toeLength    – toe length (ft)
            soilUnitWt   – soil unit weight (pcf)
            diffHead     – differential water head (ft)
            k0           – at-rest earth pressure coefficient
            ka           – active earth pressure coefficient
            kp           – passive earth pressure coefficient  (optional)
            frictionAngle – soil friction angle (degrees)
            bearingCap   – allowable bearing capacity (ksf)
            exposure     – ACI 350-20 exposure category (optional, default "Normal")

    rebar_config : dict or None
        Optional override for rebar parameters.  If None, DEFAULT_REBAR is
        used for both groups.  May also be a dict with keys "stem" and "base"
        for per-group config.

    Returns
    -------
    dict – {"STEMWALL": {...}, "BASESLAB": {...}, "stability": {...}}
    """
    s = session_state
    fc_psi = s["fc"]
    fy_ksi = s["fy"]
    exposure = s.get("exposure", "Normal")  # ACI 350-20 Sec. 4.3

    # Resolve rebar configuration per group
    if rebar_stem is None and rebar_base is None:
        if rebar_config is None:
            rebar_stem = dict(DEFAULT_REBAR)
            rebar_base = dict(DEFAULT_REBAR)
        elif "stem" in rebar_config and "base" in rebar_config:
            rebar_stem = rebar_config["stem"]
            rebar_base = rebar_config["base"]
        else:
            rebar_stem = dict(rebar_config)
            rebar_base = dict(rebar_config)
    else:
        rebar_stem = rebar_stem or dict(DEFAULT_REBAR)
        rebar_base = rebar_base or dict(DEFAULT_REBAR)

    results = {}

    # ── STEMWALL ──
    stem_data = stress_results["stem"]
    stem_lcs = stem_data["load_cases"]
    stem_summary = stem_data["summary"]
    stem_gov = _envelope_stresses(stem_summary, stem_lcs)

    results["STEMWALL"] = _run_group_checks(
        gov=stem_gov,
        thickness_in=s["stemThick"] * 12.0,  # UI is in feet, convert to inches
        fc_psi=fc_psi,
        fy_ksi=fy_ksi,
        rebar_cfg=rebar_stem,
        exposure=exposure,
    )

    # ── BASESLAB ──
    base_data = stress_results["base"]
    base_lcs = base_data["load_cases"]
    base_summary = base_data["summary"]
    base_gov = _envelope_stresses(base_summary, base_lcs)

    results["BASESLAB"] = _run_group_checks(
        gov=base_gov,
        thickness_in=s["baseThick"] * 12.0,  # UI is in feet, convert to inches
        fc_psi=fc_psi,
        fy_ksi=fy_ksi,
        rebar_cfg=rebar_base,
        exposure=exposure,
    )

    # ── STABILITY ──
    # Soil unit weight: session stores in pcf; stability_checks expects kcf
    gamma_soil_kcf = s["soilUnitWt"] / 1000.0
    gamma_w = 0.0624  # fresh water (kcf)

    # UI values are in feet (matching STAAD units). Stability calcs use feet.
    results["stability"] = stability_checks(
        H=s["wallHeight"],
        B_base=s["baseWidth"],
        T_base=s["baseThick"],
        T_stem=s["stemThick"],
        toe_length=s["toeLength"],
        gamma_soil=gamma_soil_kcf,
        gamma_w=gamma_w,
        diff_head=s["diffHead"],
        K0=s["k0"],
        Ka=s["ka"],
        Kp=s.get("kp", 3.0),
        phi_deg=s["frictionAngle"],
        bearing_cap=s["bearingCap"],
    )

    return results
