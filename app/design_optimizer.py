"""
design_optimizer.py
Design optimization engine for retaining/flood wall sections.

Optimizes stem thickness, base proportions, and rebar selection to minimize
cost while satisfying all structural checks per ACI 350-06, EM 1110-2-2104,
and EM 1110-2-2100.
"""

import math
from dataclasses import dataclass, field

from design_checks import (
    REBAR_DB, shear_check, flexural_check, min_rebar_check,
    crack_width_check, stability_checks, PHI_F, PHI_S,
)


# ══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class WallConfig:
    """A single wall configuration candidate for optimization."""
    wall_height_ft: float
    stem_thick_ft: float
    base_width_ft: float
    base_thick_ft: float
    toe_length_ft: float
    heel_length_ft: float
    key_depth_ft: float = 0.0
    key_width_ft: float = 0.0


@dataclass
class RebarConfig:
    """Rebar specification for one element face."""
    bar_size: int = 6
    spacing_in: float = 9.0
    cover_in: float = 3.0

    @property
    def db_in(self) -> float:
        return REBAR_DB[self.bar_size][0]

    @property
    def Ab_in2(self) -> float:
        return REBAR_DB[self.bar_size][1]

    @property
    def As_per_ft(self) -> float:
        """Steel area per foot of width (in2/ft)."""
        return self.Ab_in2 * 12.0 / self.spacing_in


@dataclass
class UnitCosts:
    """Unit costs for BOQ pricing."""
    concrete_per_cy: float = 800.0    # $/CY
    rebar_per_ton: float = 2500.0     # $/ton
    formwork_per_sf: float = 15.0     # $/SF


@dataclass
class OptimizationResult:
    """Result of a single optimization iteration."""
    config: WallConfig
    rebar_stem: RebarConfig
    rebar_base: RebarConfig
    checks_pass: bool = False
    dc_max: float = float("inf")
    fos_sliding: float = 0.0
    fos_overturning: float = 0.0
    dc_bearing: float = float("inf")
    concrete_cy: float = 0.0
    rebar_tons: float = 0.0
    formwork_sf: float = 0.0
    total_cost: float = float("inf")
    details: dict = field(default_factory=dict)


# ══════════════════════════════════════════════════════════════════════════════
# REBAR SELECTION
# ══════════════════════════════════════════════════════════════════════════════

def select_rebar_for_moment(Mu_kip_ft: float, thickness_in: float,
                            fc_psi: float, fy_ksi: float,
                            cover_in: float = 3.0,
                            target_dc: float = 0.90) -> RebarConfig:
    """
    Select minimum rebar (bar size + spacing) that satisfies flexure.
    Iterates from smallest to largest bar, tightest to widest spacing.

    Per ACI 350-06 Sec. 10.2/10.3.
    """
    fy_psi = fy_ksi * 1000.0
    Mu = abs(Mu_kip_ft)
    if Mu < 0.01:
        return RebarConfig(bar_size=4, spacing_in=12.0, cover_in=cover_in)

    # Candidate bar sizes and spacings
    bar_sizes = [4, 5, 6, 7, 8, 9, 10, 11]
    spacings = [4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 12.0]

    best = None
    best_cost_proxy = float("inf")

    for size in bar_sizes:
        db, Ab = REBAR_DB[size]
        for sp in spacings:
            As = Ab * 12.0 / sp  # in2 per ft
            d = thickness_in - cover_in - db / 2.0
            if d <= 0:
                continue

            # ACI flexural capacity: a = As*fy / (0.85*f'c*b)
            b = 12.0  # 1-ft strip
            a = As * fy_psi / (0.85 * fc_psi * b)
            Mn = As * fy_psi * (d - a / 2.0) / 12000.0  # kip-ft
            phi_Mn = PHI_F * Mn

            if phi_Mn <= 0:
                continue

            dc = Mu / phi_Mn
            if dc <= 1.0:
                # Cost proxy: weight per ft of wall = As * bar_weight_per_in2
                weight_proxy = As * db  # rough proxy
                if weight_proxy < best_cost_proxy:
                    best_cost_proxy = weight_proxy
                    best = RebarConfig(bar_size=size, spacing_in=sp,
                                       cover_in=cover_in)

    if best is None:
        # Fallback: largest bar, tightest spacing
        return RebarConfig(bar_size=11, spacing_in=4.0, cover_in=cover_in)
    return best


def select_rebar_for_crack_control(Ms_kip_ft: float, thickness_in: float,
                                    fc_psi: float, fy_ksi: float,
                                    cover_in: float = 3.0,
                                    Zs_limit: float = 115.0) -> RebarConfig:
    """
    Select rebar that satisfies ACI 350-06 Sec. 10.6.4 crack width (Z-factor).
    """
    fy_psi = fy_ksi * 1000.0
    Ms = abs(Ms_kip_ft)
    if Ms < 0.01:
        return RebarConfig(bar_size=4, spacing_in=12.0, cover_in=cover_in)

    bar_sizes = [4, 5, 6, 7, 8, 9, 10, 11]
    spacings = [4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 12.0]

    for size in bar_sizes:
        db, Ab = REBAR_DB[size]
        for sp in spacings:
            result = crack_width_check(
                Ms_kip_ft=Ms, thickness_in=thickness_in,
                cover_in=cover_in, db_in=db, Ab_in2=Ab,
                spacing_in=sp, fy_psi=fy_psi, fc_psi=fc_psi,
            )
            if result["status"] == "PASS":
                return RebarConfig(bar_size=size, spacing_in=sp,
                                    cover_in=cover_in)

    return RebarConfig(bar_size=11, spacing_in=4.0, cover_in=cover_in)


def select_optimal_rebar(Mu_kip_ft: float, Ms_kip_ft: float,
                          Vu_kip: float, thickness_in: float,
                          fc_psi: float, fy_ksi: float,
                          cover_in: float = 3.0) -> RebarConfig:
    """
    Select rebar satisfying flexure, shear, crack width, and min steel.
    Returns the governing (most demanding) configuration.
    """
    # Get candidates from each check
    rebar_flex = select_rebar_for_moment(Mu_kip_ft, thickness_in,
                                          fc_psi, fy_ksi, cover_in)
    rebar_crack = select_rebar_for_crack_control(Ms_kip_ft, thickness_in,
                                                   fc_psi, fy_ksi, cover_in)

    # Min rebar per ACI 350-06 Sec. 7.12: As_min = 0.0018 * b * h
    As_min = 0.0018 * 12.0 * thickness_in  # in2 per ft
    rebar_min = RebarConfig(bar_size=4, spacing_in=12.0, cover_in=cover_in)
    for size in [4, 5, 6]:
        _, Ab = REBAR_DB[size]
        sp = Ab * 12.0 / As_min if As_min > 0 else 12.0
        sp = min(max(round(sp, 0), 4.0), 12.0)
        if Ab * 12.0 / sp >= As_min:
            rebar_min = RebarConfig(bar_size=size, spacing_in=sp,
                                     cover_in=cover_in)
            break

    # Return the one with highest As (most conservative / governing)
    candidates = [rebar_flex, rebar_crack, rebar_min]
    return max(candidates, key=lambda r: r.As_per_ft)


# ══════════════════════════════════════════════════════════════════════════════
# QUANTITY CALCULATIONS
# ══════════════════════════════════════════════════════════════════════════════

def compute_quantities(config: WallConfig, rebar_stem: RebarConfig,
                       rebar_base: RebarConfig,
                       run_length_ft: float = 1.0) -> dict:
    """
    Compute concrete volume, rebar weight, and formwork area per unit run.

    Returns quantities for 1 ft of wall run (multiply by wall length for total).
    """
    H = config.wall_height_ft
    t_stem = config.stem_thick_ft
    B = config.base_width_ft
    t_base = config.base_thick_ft
    key_d = config.key_depth_ft
    key_w = config.key_width_ft

    # ── Concrete (CF per ft of run) ──
    stem_vol = t_stem * H * run_length_ft
    base_vol = B * t_base * run_length_ft
    key_vol = key_w * key_d * run_length_ft if key_d > 0 and key_w > 0 else 0.0
    total_cf = stem_vol + base_vol + key_vol
    total_cy = total_cf / 27.0

    # ── Rebar weight (lb per ft of run) ──
    # Bar weight per linear foot: w = 3.4 * db^2 (lb/ft, approximate)
    def bar_weight_plf(rebar: RebarConfig) -> float:
        return 3.4 * rebar.db_in ** 2

    # Stem vertical bars (primary flexural, both faces)
    n_stem_bars = math.ceil(run_length_ft * 12.0 / rebar_stem.spacing_in)
    stem_bar_len_ft = H + 2.0  # development length allowance
    stem_vert_wt = 2 * n_stem_bars * stem_bar_len_ft * bar_weight_plf(rebar_stem)

    # Stem horizontal bars (temp/shrinkage, both faces)
    n_stem_horiz = math.ceil(H * 12.0 / 12.0)  # #4 @ 12" typical
    stem_horiz_len_ft = run_length_ft + 1.0
    stem_horiz_wt = 2 * n_stem_horiz * stem_horiz_len_ft * 3.4 * 0.5 ** 2  # #4

    # Base bottom bars (primary, heel region)
    n_base_bars = math.ceil(run_length_ft * 12.0 / rebar_base.spacing_in)
    base_bar_len_ft = B + 2.0
    base_bot_wt = n_base_bars * base_bar_len_ft * bar_weight_plf(rebar_base)

    # Base top bars (toe region — negative moment)
    base_top_wt = n_base_bars * base_bar_len_ft * bar_weight_plf(rebar_base) * 0.6

    # Dowels (stem-to-base connection)
    dowel_len_ft = 4.0  # typical embedment + hook
    dowel_wt = n_stem_bars * dowel_len_ft * bar_weight_plf(rebar_stem)

    total_rebar_lb = (stem_vert_wt + stem_horiz_wt + base_bot_wt +
                      base_top_wt + dowel_wt)
    total_rebar_tons = total_rebar_lb / 2000.0

    # ── Formwork (SF per ft of run) ──
    stem_form = 2 * H * run_length_ft  # both faces
    base_edges = 2 * t_base * run_length_ft  # both sides
    key_form = (key_w + 2 * key_d) * run_length_ft if key_d > 0 else 0.0
    total_form = stem_form + base_edges + key_form

    return {
        "concrete_cf": round(total_cf, 2),
        "concrete_cy": round(total_cy, 3),
        "rebar_lb": round(total_rebar_lb, 1),
        "rebar_tons": round(total_rebar_tons, 4),
        "formwork_sf": round(total_form, 1),
        "breakdown": {
            "stem_concrete_cf": round(stem_vol, 2),
            "base_concrete_cf": round(base_vol, 2),
            "key_concrete_cf": round(key_vol, 2),
            "stem_rebar_lb": round(stem_vert_wt + stem_horiz_wt, 1),
            "base_rebar_lb": round(base_bot_wt + base_top_wt, 1),
            "dowel_rebar_lb": round(dowel_wt, 1),
        },
    }


def compute_cost(quantities: dict, unit_costs: UnitCosts) -> float:
    """Compute total cost from quantities and unit costs."""
    cost_concrete = quantities["concrete_cy"] * unit_costs.concrete_per_cy
    cost_rebar = quantities["rebar_tons"] * unit_costs.rebar_per_ton
    cost_form = quantities["formwork_sf"] * unit_costs.formwork_per_sf
    return round(cost_concrete + cost_rebar + cost_form, 2)


# ══════════════════════════════════════════════════════════════════════════════
# SECTION CHECK (standalone, no STAAD needed)
# ══════════════════════════════════════════════════════════════════════════════

def check_section(config: WallConfig, rebar_stem: RebarConfig,
                  rebar_base: RebarConfig, geotech: dict,
                  hydraulic: dict, fc_psi: float,
                  fy_ksi: float) -> dict:
    """
    Run all design checks for a wall configuration using hand-calc demands.
    Does NOT require STAAD — computes forces from statics.

    Returns dict with pass/fail status and all check results.
    """
    H = config.wall_height_ft
    B = config.base_width_ft
    t_stem_in = config.stem_thick_ft * 12.0
    t_base_in = config.base_thick_ft * 12.0
    toe = config.toe_length_ft

    gamma_s_pcf = geotech.get("soilUnitWt", 118.0)
    gamma_s = gamma_s_pcf / 1000.0  # kcf
    gamma_w = 0.0624  # kcf
    K0 = geotech.get("k0", 0.5)
    Ka = geotech.get("ka", 0.33)
    Kp = geotech.get("kp", 3.0)
    phi_deg = geotech.get("frictionAngle", 30.0)
    bearing_cap = geotech.get("bearingCap", 3.0)
    diff_head = hydraulic.get("diffHead", 0.0)

    # ── Hand-calc demands at stem base (1-ft strip) ──
    # Hydrostatic moment at base: M = gamma_w * h^3 / 6
    h_w = min(diff_head, H)
    Mu_hydro = gamma_w * h_w ** 3 / 6.0  # kip-ft/ft
    # Earth pressure moment at base: M = K0 * gamma_s * H^3 / 6
    Mu_earth = K0 * gamma_s * H ** 3 / 6.0
    Mu_stem = max(Mu_hydro, Mu_earth) * 1.4  # factored (approx)
    Ms_stem = max(Mu_hydro, Mu_earth)  # service

    # Shear at stem base: V = gamma_w * h^2 / 2 or K0 * gamma_s * H^2 / 2
    Vu_stem = max(gamma_w * h_w ** 2 / 2.0,
                  K0 * gamma_s * H ** 2 / 2.0) * 1.4

    # ── Stem checks ──
    stem_shear = shear_check(t_stem_in, rebar_stem.cover_in,
                              rebar_stem.db_in, fc_psi, Vu_stem)
    stem_flex = flexural_check(Mu_stem, t_stem_in, rebar_stem.cover_in,
                                rebar_stem.db_in, rebar_stem.Ab_in2,
                                rebar_stem.spacing_in,
                                fy_ksi * 1000.0, fc_psi)
    stem_crack = crack_width_check(Ms_stem, t_stem_in, rebar_stem.cover_in,
                                    rebar_stem.db_in, rebar_stem.Ab_in2,
                                    rebar_stem.spacing_in,
                                    fy_ksi * 1000.0, fc_psi)
    stem_minAs = min_rebar_check(rebar_stem.As_per_ft, t_stem_in,
                                  rebar_stem.cover_in, rebar_stem.db_in,
                                  fc_psi, fy_ksi * 1000.0)

    # ── Base slab demands (simplified) ──
    # Bearing pressure creates moment in base; approximate
    Mu_base = Mu_stem * 0.5 * 1.2  # rough estimate
    Ms_base = Mu_base / 1.4
    Vu_base = Vu_stem * 0.4

    base_shear = shear_check(t_base_in, rebar_base.cover_in,
                              rebar_base.db_in, fc_psi, Vu_base)
    base_flex = flexural_check(Mu_base, t_base_in, rebar_base.cover_in,
                                rebar_base.db_in, rebar_base.Ab_in2,
                                rebar_base.spacing_in,
                                fy_ksi * 1000.0, fc_psi)

    # ── Stability (enhanced: includes soil backfill weight on heel) ──
    gamma_c = 0.150  # kcf
    heel = config.heel_length_ft
    t_base = config.base_thick_ft
    t_stem = config.stem_thick_ft

    # Vertical forces (kip per ft of wall run)
    W_slab = gamma_c * B * t_base
    W_stem = gamma_c * t_stem * H
    W_soil_heel = gamma_s * heel * H  # backfill soil on heel
    W_water_on_heel = gamma_w * min(diff_head, H) * heel * 0.5  # submerged reduction
    W_soil_eff = W_soil_heel - W_water_on_heel  # effective soil weight
    W_total = W_slab + W_stem + W_soil_eff

    # Lateral forces (kip per ft)
    hw = min(diff_head, H)
    Pw = gamma_w * hw ** 2 / 2.0                   # hydrostatic
    # For sliding: use Ka (active) since wall movement reduces to active state
    # For overturning: use K0 (at-rest) for conservative structural design
    Pe_K0 = K0 * gamma_s * H ** 2 / 2.0            # at-rest (for overturning)
    Pe_Ka = Ka * gamma_s * H ** 2 / 2.0            # active (for sliding)
    H_lateral_slide = Pw + Pe_Ka
    H_lateral_ot = Pw + Pe_K0

    # Uplift — triangular seepage: full head at toe, zero at heel (with drainage)
    U_uplift = gamma_w * hw * B / 2.0
    W_net = max(W_total - U_uplift, 0.01)

    # Passive resistance on toe side (EM 1110-2-2100 Sec. 3-5)
    key_d = config.key_depth_ft
    embedment = t_base + key_d
    Pp = 0.5 * Kp * gamma_s * embedment ** 2  # passive earth pressure

    # Resisting moment about toe (kip-ft/ft)
    Mr = (W_slab * B / 2.0 +
          W_stem * toe +
          W_soil_eff * (toe + t_stem + heel / 2.0))

    # Overturning moment about toe (kip-ft/ft) — uses K0 (conservative)
    Mo = Pw * hw / 3.0 + Pe_K0 * H / 3.0

    fos_overturning = round(Mr / Mo, 4) if Mo > 0 else float("inf")

    # Sliding: friction + passive — uses Ka (active state, EM 1110-2-2100 Sec. 3-7)
    R_friction = W_net * math.tan(math.radians(phi_deg))
    R_total = R_friction + Pp
    fos_sliding = round(R_total / H_lateral_slide, 4) \
        if H_lateral_slide > 0 else float("inf")

    # Bearing pressure
    resultant_loc = (Mr - Mo) / W_net if W_net > 0 else B / 2.0
    ecc = B / 2.0 - resultant_loc
    kern = B / 6.0
    if abs(ecc) <= kern:
        q_max = (W_net / B) * (1.0 + 6.0 * ecc / B)
    else:
        q_max = (2.0 * W_net) / (3.0 * resultant_loc) \
            if resultant_loc > 0 else float("inf")

    dc_bearing = round(q_max / bearing_cap, 4) if bearing_cap > 0 else float("inf")

    stab = {
        "fos_sliding": fos_sliding,
        "fos_overturning": fos_overturning,
        "q_max": round(q_max, 4),
        "dc_bearing": dc_bearing,
        "eccentricity": round(ecc, 4),
        "kern": round(kern, 4),
        "forces": {
            "W_total": round(W_total, 4), "W_net": round(W_net, 4),
            "W_soil_heel": round(W_soil_eff, 4),
            "Pw": round(Pw, 4), "Pe_K0": round(Pe_K0, 4), "Pe_Ka": round(Pe_Ka, 4),
            "Mr": round(Mr, 4), "Mo": round(Mo, 4),
        },
    }

    # ── Evaluate pass/fail ──
    dc_values = [
        stem_shear["dc_ratio"], stem_flex["dc_ratio"],
        base_shear["dc_ratio"], base_flex["dc_ratio"],
        dc_bearing,
    ]
    dc_max = max(dc_values)

    # EM 2100 Table 3-2: Usual FOS requirements
    fos_slide_ok = fos_sliding >= 1.5
    fos_ot_ok = fos_overturning >= 1.5
    dc_ok = dc_max <= 1.0
    crack_ok = stem_crack["status"] == "PASS"
    min_as_ok = stem_minAs["status"] == "PASS"

    all_pass = dc_ok and fos_slide_ok and fos_ot_ok and crack_ok and min_as_ok

    return {
        "passes": all_pass,
        "dc_max": round(dc_max, 4),
        "fos_sliding": fos_sliding,
        "fos_overturning": fos_overturning,
        "dc_bearing": dc_bearing,
        "stem_shear": stem_shear,
        "stem_flex": stem_flex,
        "stem_crack": stem_crack,
        "stem_minAs": stem_minAs,
        "base_shear": base_shear,
        "base_flex": base_flex,
        "stability": stab,
    }


# ══════════════════════════════════════════════════════════════════════════════
# PARAMETRIC OPTIMIZER
# ══════════════════════════════════════════════════════════════════════════════

def optimize_wall(wall_height_ft: float, geotech: dict, hydraulic: dict,
                  fc_psi: float = 4000.0, fy_ksi: float = 60.0,
                  unit_costs: UnitCosts = None,
                  run_length_ft: float = 1.0) -> dict:
    """
    Parametric sweep to find the lowest-cost wall configuration that passes
    all structural and stability checks.

    Sweeps over:
    - stem_thick:  8" to 36" in 2" increments
    - base_width:  0.5H to 0.9H in 0.5 ft increments
    - toe_ratio:   0.25 to 0.40 of base width in 0.05 increments

    For each geometry candidate, optimal rebar is auto-selected.

    Returns dict with optimal config, all iterations, and convergence data.
    """
    if unit_costs is None:
        unit_costs = UnitCosts()

    H = wall_height_ft

    # Sweep ranges
    stem_thicknesses_in = list(range(10, 42, 2))  # 10" to 40"
    base_width_ratios = [r / 100.0 for r in range(50, 105, 5)]  # 0.50H to 1.00H
    toe_ratios = [0.20, 0.25, 0.30, 0.33, 0.35, 0.40]
    key_depths_ft = [0.0, 1.0, 1.5, 2.0, 2.5]  # shear key options

    best = None
    iterations = []
    iter_count = 0

    # Pre-compute demands (constant for a given wall height + loads)
    gamma_s = geotech.get("soilUnitWt", 118.0) / 1000.0
    gamma_w = 0.0624
    K0 = geotech.get("k0", 0.5)
    h_w = min(hydraulic.get("diffHead", 0), H)

    Mu_stem = max(gamma_w * h_w ** 3 / 6.0,
                  K0 * gamma_s * H ** 3 / 6.0) * 1.6  # factored (conservative)
    Ms_stem = Mu_stem / 1.6  # service
    Vu_stem = max(gamma_w * h_w ** 2 / 2.0,
                  K0 * gamma_s * H ** 2 / 2.0) * 1.6

    for t_stem_in in stem_thicknesses_in:
        t_stem_ft = t_stem_in / 12.0

        # Auto-select rebar for this stem thickness
        rebar_stem = select_optimal_rebar(
            Mu_stem, Ms_stem, Vu_stem, t_stem_in, fc_psi, fy_ksi,
        )

        for bw_ratio in base_width_ratios:
            B = round(bw_ratio * H, 1)
            if B < 2.0 * t_stem_ft:
                continue

            # Base thickness: H/10 minimum, round to 0.5 ft
            t_base_ft = max(1.0, round(H / 10.0 * 2) / 2)

            # Base rebar
            rebar_base = select_optimal_rebar(
                Mu_stem * 0.5, Ms_stem * 0.5, Vu_stem * 0.4,
                t_base_ft * 12.0, fc_psi, fy_ksi,
            )

            for toe_ratio in toe_ratios:
                toe = round(toe_ratio * B, 1)
                for key_d in key_depths_ft:
                    heel = round(B - toe - t_stem_ft, 1)
                    if heel < 0.5:
                        continue

                    config = WallConfig(
                        wall_height_ft=H, stem_thick_ft=t_stem_ft,
                        base_width_ft=B, base_thick_ft=t_base_ft,
                        toe_length_ft=toe, heel_length_ft=heel,
                        key_depth_ft=key_d, key_width_ft=min(key_d, t_stem_ft),
                    )

                    # Check all criteria
                    checks = check_section(config, rebar_stem, rebar_base,
                                           geotech, hydraulic, fc_psi, fy_ksi)

                    # Compute quantities and cost
                    qtys = compute_quantities(config, rebar_stem, rebar_base,
                                              run_length_ft)
                    cost = compute_cost(qtys, unit_costs)

                    result = OptimizationResult(
                        config=config,
                        rebar_stem=rebar_stem,
                        rebar_base=rebar_base,
                        checks_pass=checks["passes"],
                        dc_max=checks["dc_max"],
                        fos_sliding=checks["fos_sliding"],
                        fos_overturning=checks["fos_overturning"],
                        dc_bearing=checks["dc_bearing"],
                        concrete_cy=qtys["concrete_cy"],
                        rebar_tons=qtys["rebar_tons"],
                        formwork_sf=qtys["formwork_sf"],
                        total_cost=cost,
                        details=checks,
                    )

                    iter_count += 1
                    iterations.append({
                        "iter": iter_count,
                        "stem_in": t_stem_in,
                        "base_ft": B,
                        "toe_ft": toe,
                        "key_ft": key_d,
                        "passes": checks["passes"],
                        "dc_max": checks["dc_max"],
                        "fos_slide": checks["fos_sliding"],
                        "cost": cost,
                    })

                    if checks["passes"]:
                        if best is None or cost < best.total_cost:
                            best = result

    # Summary
    passing = [i for i in iterations if i["passes"]]

    return {
        "optimal": best,
        "iterations": iterations,
        "total_iterations": iter_count,
        "passing_count": len(passing),
        "summary": {
            "wall_height_ft": H,
            "optimal_stem_in": best.config.stem_thick_ft * 12.0 if best else None,
            "optimal_base_ft": best.config.base_width_ft if best else None,
            "optimal_toe_ft": best.config.toe_length_ft if best else None,
            "optimal_cost": best.total_cost if best else None,
            "stem_rebar": f"#{best.rebar_stem.bar_size} @ {best.rebar_stem.spacing_in}\" O.C." if best else None,
            "base_rebar": f"#{best.rebar_base.bar_size} @ {best.rebar_base.spacing_in}\" O.C." if best else None,
            "dc_max": best.dc_max if best else None,
            "fos_sliding": best.fos_sliding if best else None,
            "fos_overturning": best.fos_overturning if best else None,
        },
    }
