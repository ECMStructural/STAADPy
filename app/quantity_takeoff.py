"""
quantity_takeoff.py
Bill of Quantities (BOQ) and cost estimation for retaining/flood walls.

Computes concrete, rebar, formwork, earthwork, and miscellaneous quantities
with configurable unit costs and optional Excel export.
"""

import math
from dataclasses import dataclass, field

from design_checks import REBAR_DB


# ══════════════════════════════════════════════════════════════════════════════
# UNIT COSTS
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class BOQUnitCosts:
    """Configurable unit costs for all BOQ line items."""
    # Concrete
    concrete_4000_per_cy: float = 800.0     # $/CY for 4000 psi
    concrete_lean_per_cy: float = 400.0     # $/CY for lean/mud mat
    # Reinforcement
    rebar_grade60_per_ton: float = 2500.0   # $/ton
    # Formwork
    formwork_wall_per_sf: float = 18.0      # $/SF (vertical faces)
    formwork_slab_per_sf: float = 12.0      # $/SF (horizontal, simpler)
    # Earthwork
    excavation_per_cy: float = 25.0         # $/CY
    backfill_per_cy: float = 35.0           # $/CY (compacted granular)
    disposal_per_cy: float = 20.0           # $/CY
    # Miscellaneous
    waterstop_per_lf: float = 15.0          # $/LF (PVC center-bulb)
    joint_sealant_per_lf: float = 8.0       # $/LF
    drain_pipe_per_lf: float = 12.0         # $/LF
    filter_fabric_per_sy: float = 5.0       # $/SY


# ══════════════════════════════════════════════════════════════════════════════
# CONCRETE QUANTITIES
# ══════════════════════════════════════════════════════════════════════════════

def compute_concrete(wall_height_ft: float, stem_thick_ft: float,
                     base_width_ft: float, base_thick_ft: float,
                     wall_length_ft: float,
                     key_depth_ft: float = 0.0, key_width_ft: float = 0.0,
                     mudmat_thick_ft: float = 0.25,
                     waste_pct: float = 0.05) -> dict:
    """
    Compute concrete volumes by element.

    Returns dict with volumes in CF and CY, plus waste allowance.
    """
    H = wall_height_ft
    L = wall_length_ft

    stem_cf = stem_thick_ft * H * L
    base_cf = base_width_ft * base_thick_ft * L
    key_cf = key_width_ft * key_depth_ft * L if key_depth_ft > 0 else 0.0
    mudmat_cf = base_width_ft * mudmat_thick_ft * L

    structural_cf = stem_cf + base_cf + key_cf
    structural_cy = structural_cf / 27.0
    mudmat_cy = mudmat_cf / 27.0
    waste_cy = structural_cy * waste_pct

    return {
        "stem_cf": round(stem_cf, 1),
        "stem_cy": round(stem_cf / 27.0, 2),
        "base_cf": round(base_cf, 1),
        "base_cy": round(base_cf / 27.0, 2),
        "key_cf": round(key_cf, 1),
        "key_cy": round(key_cf / 27.0, 2),
        "mudmat_cf": round(mudmat_cf, 1),
        "mudmat_cy": round(mudmat_cy, 2),
        "structural_cf": round(structural_cf, 1),
        "structural_cy": round(structural_cy, 2),
        "waste_cy": round(waste_cy, 2),
        "total_cy": round(structural_cy + mudmat_cy + waste_cy, 2),
    }


# ══════════════════════════════════════════════════════════════════════════════
# REINFORCEMENT QUANTITIES
# ══════════════════════════════════════════════════════════════════════════════

def _bar_weight_plf(bar_size: int) -> float:
    """Weight per linear foot: w = 3.4 * db^2 (lb/ft)."""
    db = REBAR_DB[bar_size][0]
    return 3.4 * db ** 2


def compute_rebar(rebar_schedule: list[dict],
                  waste_pct: float = 0.03) -> dict:
    """
    Compute rebar quantities from a schedule (output of generate_rebar_schedule).

    Returns weight by bar size, total weight, tons, and waste.
    """
    by_size = {}
    total_lb = 0.0

    for item in rebar_schedule:
        size_str = item["size"]  # e.g. "#6"
        wt = item["weight_lb"]
        total_lb += wt
        by_size[size_str] = by_size.get(size_str, 0.0) + wt

    waste_lb = total_lb * waste_pct
    total_with_waste = total_lb + waste_lb

    return {
        "by_size": {k: round(v, 1) for k, v in sorted(by_size.items())},
        "schedule": rebar_schedule,
        "net_lb": round(total_lb, 1),
        "waste_lb": round(waste_lb, 1),
        "total_lb": round(total_with_waste, 1),
        "total_tons": round(total_with_waste / 2000.0, 3),
        "steel_ratio_lb_per_cy": None,  # set after concrete is computed
    }


# ══════════════════════════════════════════════════════════════════════════════
# FORMWORK QUANTITIES
# ══════════════════════════════════════════════════════════════════════════════

def compute_formwork(wall_height_ft: float, base_width_ft: float,
                     base_thick_ft: float, wall_length_ft: float,
                     key_depth_ft: float = 0.0,
                     key_width_ft: float = 0.0) -> dict:
    """
    Compute formwork areas (contact area, SF).
    """
    L = wall_length_ft

    stem_water_face = wall_height_ft * L
    stem_earth_face = wall_height_ft * L
    base_side_1 = base_thick_ft * L
    base_side_2 = base_thick_ft * L
    base_ends = base_thick_ft * base_width_ft * 2  # two ends

    key_form = 0.0
    if key_depth_ft > 0:
        key_form = (key_width_ft + 2 * key_depth_ft) * L

    stem_total = stem_water_face + stem_earth_face
    base_total = base_side_1 + base_side_2 + base_ends
    total = stem_total + base_total + key_form

    return {
        "stem_water_face_sf": round(stem_water_face, 1),
        "stem_earth_face_sf": round(stem_earth_face, 1),
        "stem_total_sf": round(stem_total, 1),
        "base_sides_sf": round(base_side_1 + base_side_2, 1),
        "base_ends_sf": round(base_ends, 1),
        "base_total_sf": round(base_total, 1),
        "key_sf": round(key_form, 1),
        "total_sf": round(total, 1),
    }


# ══════════════════════════════════════════════════════════════════════════════
# EARTHWORK QUANTITIES
# ══════════════════════════════════════════════════════════════════════════════

def compute_earthwork(base_width_ft: float, base_thick_ft: float,
                      wall_length_ft: float, wall_height_ft: float,
                      stem_thick_ft: float,
                      key_depth_ft: float = 0.0,
                      work_space_ft: float = 2.0,
                      mudmat_thick_ft: float = 0.25) -> dict:
    """
    Compute excavation, backfill, compaction, and disposal volumes.

    work_space_ft: clearance on each side for formwork access (ft).
    """
    L = wall_length_ft
    B = base_width_ft

    # Excavation depth: base thickness + mudmat + key
    exc_depth = base_thick_ft + mudmat_thick_ft + key_depth_ft
    # Excavation width: base + work space both sides
    exc_width = B + 2 * work_space_ft

    excavation_cf = exc_width * exc_depth * L
    excavation_cy = excavation_cf / 27.0

    # Concrete volume in ground (base + key)
    concrete_in_ground_cf = (B * base_thick_ft + B * mudmat_thick_ft) * L
    if key_depth_ft > 0:
        key_w = min(stem_thick_ft, base_width_ft * 0.15)
        concrete_in_ground_cf += key_w * key_depth_ft * L

    # Backfill: excavation minus concrete minus soil under retained height
    # Heel backfill (behind wall)
    heel_length = B - stem_thick_ft - (B * 0.3)  # approximate toe
    backfill_behind_cf = heel_length * wall_height_ft * L * 0.5  # triangular
    backfill_around_cf = excavation_cf - concrete_in_ground_cf
    total_backfill_cf = backfill_around_cf

    backfill_cy = total_backfill_cf / 27.0
    compaction_cy = backfill_cy  # same volume, compacted

    # Disposal: excess excavation not used as backfill
    disposal_cy = max(0, excavation_cy - backfill_cy - concrete_in_ground_cf / 27.0)

    return {
        "excavation_cf": round(excavation_cf, 1),
        "excavation_cy": round(excavation_cy, 2),
        "backfill_cf": round(total_backfill_cf, 1),
        "backfill_cy": round(backfill_cy, 2),
        "compaction_cy": round(compaction_cy, 2),
        "disposal_cy": round(disposal_cy, 2),
    }


# ══════════════════════════════════════════════════════════════════════════════
# MISCELLANEOUS QUANTITIES
# ══════════════════════════════════════════════════════════════════════════════

def compute_misc(wall_length_ft: float, wall_height_ft: float,
                 joint_spacing_ft: float = 30.0,
                 weep_hole_spacing_ft: float = 10.0,
                 weep_pipe_length_ft: float = 2.0) -> dict:
    """
    Compute miscellaneous quantities: waterstop, sealant, drainage, filter fabric.
    """
    L = wall_length_ft
    H = wall_height_ft

    # Construction joints (horizontal + vertical)
    n_vertical_joints = max(0, math.ceil(L / joint_spacing_ft) - 1)
    horiz_joint_lf = L  # one horizontal joint at base-stem interface
    vert_joint_lf = n_vertical_joints * (H + 2.0)  # height + into base

    waterstop_lf = horiz_joint_lf + vert_joint_lf
    sealant_lf = waterstop_lf  # sealant at same joints

    # Weep holes
    n_weep_holes = max(1, math.ceil(L / weep_hole_spacing_ft))
    drain_pipe_lf = n_weep_holes * weep_pipe_length_ft

    # Filter fabric (behind wall, heel side)
    filter_area_sf = H * L
    filter_sy = filter_area_sf / 9.0

    return {
        "waterstop_lf": round(waterstop_lf, 1),
        "joint_sealant_lf": round(sealant_lf, 1),
        "n_construction_joints": n_vertical_joints + 1,
        "n_weep_holes": n_weep_holes,
        "drain_pipe_lf": round(drain_pipe_lf, 1),
        "filter_fabric_sf": round(filter_area_sf, 1),
        "filter_fabric_sy": round(filter_sy, 1),
    }


# ══════════════════════════════════════════════════════════════════════════════
# COST SUMMARY
# ══════════════════════════════════════════════════════════════════════════════

def compute_cost_summary(concrete: dict, rebar: dict, formwork: dict,
                         earthwork: dict, misc: dict,
                         unit_costs: BOQUnitCosts = None) -> dict:
    """
    Compute itemized cost summary from all quantity categories.

    Returns dict with line items, subtotals, and grand total.
    """
    if unit_costs is None:
        unit_costs = BOQUnitCosts()

    uc = unit_costs
    items = []

    # Concrete
    items.append({
        "category": "Concrete",
        "item": "Structural Concrete (4000 psi)",
        "qty": concrete["structural_cy"] + concrete["waste_cy"],
        "unit": "CY",
        "unit_cost": uc.concrete_4000_per_cy,
        "total": round((concrete["structural_cy"] + concrete["waste_cy"])
                       * uc.concrete_4000_per_cy, 2),
    })
    if concrete["mudmat_cy"] > 0:
        items.append({
            "category": "Concrete",
            "item": "Lean Concrete (Mud Mat)",
            "qty": concrete["mudmat_cy"],
            "unit": "CY",
            "unit_cost": uc.concrete_lean_per_cy,
            "total": round(concrete["mudmat_cy"] * uc.concrete_lean_per_cy, 2),
        })

    # Rebar
    items.append({
        "category": "Reinforcement",
        "item": "Rebar Grade 60 (incl. waste)",
        "qty": rebar["total_tons"],
        "unit": "ton",
        "unit_cost": uc.rebar_grade60_per_ton,
        "total": round(rebar["total_tons"] * uc.rebar_grade60_per_ton, 2),
    })

    # Formwork
    items.append({
        "category": "Formwork",
        "item": "Wall Formwork (stem)",
        "qty": formwork["stem_total_sf"],
        "unit": "SF",
        "unit_cost": uc.formwork_wall_per_sf,
        "total": round(formwork["stem_total_sf"] * uc.formwork_wall_per_sf, 2),
    })
    items.append({
        "category": "Formwork",
        "item": "Slab Formwork (base edges)",
        "qty": formwork["base_total_sf"],
        "unit": "SF",
        "unit_cost": uc.formwork_slab_per_sf,
        "total": round(formwork["base_total_sf"] * uc.formwork_slab_per_sf, 2),
    })

    # Earthwork
    items.append({
        "category": "Earthwork",
        "item": "Excavation",
        "qty": earthwork["excavation_cy"],
        "unit": "CY",
        "unit_cost": uc.excavation_per_cy,
        "total": round(earthwork["excavation_cy"] * uc.excavation_per_cy, 2),
    })
    items.append({
        "category": "Earthwork",
        "item": "Compacted Backfill",
        "qty": earthwork["backfill_cy"],
        "unit": "CY",
        "unit_cost": uc.backfill_per_cy,
        "total": round(earthwork["backfill_cy"] * uc.backfill_per_cy, 2),
    })
    if earthwork["disposal_cy"] > 0:
        items.append({
            "category": "Earthwork",
            "item": "Spoil Disposal",
            "qty": earthwork["disposal_cy"],
            "unit": "CY",
            "unit_cost": uc.disposal_per_cy,
            "total": round(earthwork["disposal_cy"] * uc.disposal_per_cy, 2),
        })

    # Misc
    items.append({
        "category": "Miscellaneous",
        "item": "Waterstop (PVC center-bulb)",
        "qty": misc["waterstop_lf"],
        "unit": "LF",
        "unit_cost": uc.waterstop_per_lf,
        "total": round(misc["waterstop_lf"] * uc.waterstop_per_lf, 2),
    })
    items.append({
        "category": "Miscellaneous",
        "item": "Joint Sealant",
        "qty": misc["joint_sealant_lf"],
        "unit": "LF",
        "unit_cost": uc.joint_sealant_per_lf,
        "total": round(misc["joint_sealant_lf"] * uc.joint_sealant_per_lf, 2),
    })
    items.append({
        "category": "Miscellaneous",
        "item": "Drain Pipe (weep holes)",
        "qty": misc["drain_pipe_lf"],
        "unit": "LF",
        "unit_cost": uc.drain_pipe_per_lf,
        "total": round(misc["drain_pipe_lf"] * uc.drain_pipe_per_lf, 2),
    })
    items.append({
        "category": "Miscellaneous",
        "item": "Filter Fabric",
        "qty": misc["filter_fabric_sy"],
        "unit": "SY",
        "unit_cost": uc.filter_fabric_per_sy,
        "total": round(misc["filter_fabric_sy"] * uc.filter_fabric_per_sy, 2),
    })

    # Subtotals by category
    subtotals = {}
    for item in items:
        cat = item["category"]
        subtotals[cat] = subtotals.get(cat, 0.0) + item["total"]

    grand_total = sum(item["total"] for item in items)

    return {
        "items": items,
        "subtotals": {k: round(v, 2) for k, v in subtotals.items()},
        "grand_total": round(grand_total, 2),
        "cost_per_lf": None,  # set by caller with wall_length
    }


# ══════════════════════════════════════════════════════════════════════════════
# FULL BOQ COMPUTATION
# ══════════════════════════════════════════════════════════════════════════════

def compute_full_boq(wall_height_ft: float, stem_thick_ft: float,
                     base_width_ft: float, base_thick_ft: float,
                     toe_length_ft: float, wall_length_ft: float,
                     key_depth_ft: float = 0.0, key_width_ft: float = 0.0,
                     rebar_schedule: list[dict] = None,
                     unit_costs: BOQUnitCosts = None) -> dict:
    """
    Master function: compute all quantities and cost summary.

    Parameters
    ----------
    rebar_schedule : output of rebar_diagrams.generate_rebar_schedule()
    unit_costs : configurable unit costs (defaults if None)

    Returns dict with all categories + cost summary.
    """
    L = wall_length_ft

    concrete = compute_concrete(
        wall_height_ft, stem_thick_ft, base_width_ft, base_thick_ft,
        L, key_depth_ft, key_width_ft,
    )

    rebar = {"net_lb": 0, "total_lb": 0, "total_tons": 0,
             "waste_lb": 0, "by_size": {}, "schedule": []}
    if rebar_schedule:
        rebar = compute_rebar(rebar_schedule)
        # Steel ratio
        if concrete["structural_cy"] > 0:
            rebar["steel_ratio_lb_per_cy"] = round(
                rebar["net_lb"] / concrete["structural_cy"], 1)

    formwork = compute_formwork(
        wall_height_ft, base_width_ft, base_thick_ft, L,
        key_depth_ft, key_width_ft,
    )

    earthwork = compute_earthwork(
        base_width_ft, base_thick_ft, L, wall_height_ft,
        stem_thick_ft, key_depth_ft,
    )

    misc = compute_misc(L, wall_height_ft)

    cost = compute_cost_summary(concrete, rebar, formwork, earthwork, misc,
                                unit_costs)
    cost["cost_per_lf"] = round(cost["grand_total"] / L, 2) if L > 0 else 0.0

    return {
        "concrete": concrete,
        "rebar": rebar,
        "formwork": formwork,
        "earthwork": earthwork,
        "misc": misc,
        "cost_summary": cost,
        "wall_length_ft": L,
    }
