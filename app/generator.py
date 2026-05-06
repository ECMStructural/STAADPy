"""
generator.py
Retaining wall generator using OpenSTAADPy.
Creates nodes, plates, supports, and loads in a running STAAD.Pro instance.
"""

import sys
import os
import time

# Add parent directory so we can import generator from streamlit_app
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import comtypes
comtypes.CoInitialize()

from openstaadpy import os_analytical


class RetainingWallGenerator:
    """Generates a retaining wall (stem + base slab) as plate elements in STAAD.Pro."""

    def __init__(self, file_path=None):
        self._file_path = file_path
        self._staad = None
        self._result = None
        self._next_node_id = 1
        self._next_plate_id = 1

    def _new_connection(self):
        """Create a fresh COM connection to STAAD.Pro."""
        comtypes.CoInitialize()
        fp = self._file_path
        self._staad = os_analytical.connect(fp) if fp else os_analytical.connect()

    def connect(self):
        """Connect (or reconnect) to a running STAAD.Pro instance."""
        self._new_connection()
        return {
            "file": self._staad.GetSTAADFile(),
            "lengthUnit": self._staad.GetInputUnitForLength(),
            "forceUnit": self._staad.GetInputUnitForForce(),
        }

    def check_connection(self):
        """Check if STAAD.Pro is reachable."""
        try:
            # Test existing connection first
            if self._staad is not None:
                try:
                    self._staad.GetSTAADFile()
                except Exception:
                    self._staad = None

            if self._staad is None:
                self._new_connection()

            return {
                "connected": True,
                "file": self._staad.GetSTAADFile(),
                "lengthUnit": self._staad.GetInputUnitForLength(),
                "forceUnit": self._staad.GetInputUnitForForce(),
            }
        except Exception as e:
            self._staad = None
            return {"connected": False, "error": str(e)}

    def create_and_open_new_file(self, folder_path: str, file_name: str) -> dict:
        """
        Launch STAAD.Pro and create a new .STD file at the specified location.
        Call wait_and_connect() after this to connect and open the file.

        Sequence:
            1. Create .STD file on disk with English units (FT, KIP)
            2. Launch Bentley.Staad.exe
            3. Caller uses wait_and_connect() to connect and open the file
        """
        import subprocess

        if not os.path.isdir(folder_path):
            os.makedirs(folder_path, exist_ok=True)

        if not file_name.upper().endswith('.STD'):
            file_name += '.STD'
        file_path = os.path.join(folder_path, file_name)

        # Create minimal STAAD .STD file — English units (FT, KIP)
        std_content = (
            "STAAD SPACE\n"
            "START JOB INFORMATION\n"
            "END JOB INFORMATION\n"
            "INPUT WIDTH 79\n"
            "UNIT FT KIP\n"
            "FINISH\n"
        )
        with open(file_path, 'w') as f:
            f.write(std_content)

        # Launch STAAD.Pro executable
        staad_exe = (
            r"C:\Program Files\Bentley\Engineering"
            r"\STAAD.Pro 2024\STAAD\Bentley.Staad.exe"
        )
        if not os.path.isfile(staad_exe):
            raise FileNotFoundError(f"STAAD.Pro not found at: {staad_exe}")
        subprocess.Popen([staad_exe])

        self._file_path = file_path
        self._staad = None  # reset stale connection
        return {"file_path": file_path, "status": "launching"}

    def wait_and_connect(self, max_wait_sec: int = 30) -> dict:
        """
        Wait for STAAD.Pro to finish loading, connect via COM,
        and open the new file if one was created.
        Retries every second up to max_wait_sec.
        """
        file_to_open = self._file_path

        for _ in range(max_wait_sec):
            try:
                comtypes.CoInitialize()
                self._staad = os_analytical.connect()
                # Open the .STD file only if not already loaded in STAAD
                if file_to_open and os.path.isfile(file_to_open):
                    try:
                        current_file = self._staad.GetSTAADFile(bFullPath=True)
                    except Exception:
                        current_file = ""
                    target = os.path.normcase(os.path.abspath(file_to_open))
                    current = os.path.normcase(os.path.abspath(current_file)) if current_file else ""
                    if target != current:
                        self._staad.OpenSTAADFile(file_to_open)
                self._file_path = None  # clear to prevent re-opening
                return {
                    "connected": True,
                    "file": self._staad.GetSTAADFile(),
                    "lengthUnit": self._staad.GetInputUnitForLength(),
                    "forceUnit": self._staad.GetInputUnitForForce(),
                }
            except Exception:
                time.sleep(1)
        return {"connected": False, "error": f"STAAD.Pro not ready after {max_wait_sec}s"}

    def reset(self):
        """Reset generation state. Keeps COM connection alive."""
        self._result = None
        self._next_node_id = 1
        self._next_plate_id = 1

    # ------------------------------------------------------------------
    # GEOMETRY
    # ------------------------------------------------------------------

    def generate_geometry(self, geo_params):
        """
        Create retaining wall plate mesh.

        geo_params keys:
            wallHeight, stemThick, baseWidth, baseThick,
            toeLength, heelLength, meshSize, runLength
        """
        if self._staad is None:
            self.connect()

        # Set STAAD units to Feet and Kip (lengthUnit=1=Feet, forceUnit=0=Kip)
        self._staad.SetInputUnits(1, 0)

        g = geo_params
        wall_height = g["wallHeight"]
        base_width = g["baseWidth"]
        toe_length = g["toeLength"]
        run_length = max(g.get("runLength", 1.0), g["meshSize"])
        ms = max(0.25, g["meshSize"])

        # Grid divisions
        nx = max(2, round(base_width / ms) + 1)
        nz = max(2, round(run_length / ms) + 1)
        ny = max(2, round(wall_height / ms) + 1)
        dx = base_width / (nx - 1)
        dz = run_length / (nz - 1)
        dy = wall_height / (ny - 1)

        stem_ix = min(round(toe_length / dx), nx - 1)

        geo = self._staad.Geometry
        nodes = []
        elements = []

        # ── BASE SLAB NODES (Y = 0) ──
        base_map = {}  # (ix, iz) -> node_id
        for ix in range(nx):
            for iz in range(nz):
                x = round(ix * dx, 4)
                z = round(iz * dz, 4)
                nid = self._next_node_id
                try:
                    geo.CreateNode(nid, x, 0.0, z)
                except Exception as e:
                    raise RuntimeError(f"Failed to create base node {nid} at ({x}, 0.0, {z}): {e}")
                self._next_node_id += 1
                base_map[(ix, iz)] = nid
                nodes.append({"id": nid, "x": x, "y": 0.0, "z": z, "part": "base"})

        # ── STEM NODES (X = toe_length) ──
        stem_map = {}  # (iy, iz) -> node_id
        for iz in range(nz):
            stem_map[(0, iz)] = base_map[(stem_ix, iz)]

        for iy in range(1, ny):
            for iz in range(nz):
                x = round(stem_ix * dx, 4)
                y = round(iy * dy, 4)
                z = round(iz * dz, 4)
                nid = self._next_node_id
                try:
                    geo.CreateNode(nid, x, y, z)
                except Exception as e:
                    raise RuntimeError(f"Failed to create stem node {nid} at ({x}, {y}, {z}): {e}")
                self._next_node_id += 1
                stem_map[(iy, iz)] = nid
                nodes.append({"id": nid, "x": x, "y": y, "z": z, "part": "stem"})

        # ── BASE PLATES ──
        base_plates = []
        for ix in range(nx - 1):
            for iz in range(nz - 1):
                n1 = base_map[(ix, iz)]
                n2 = base_map[(ix + 1, iz)]
                n3 = base_map[(ix + 1, iz + 1)]
                n4 = base_map[(ix, iz + 1)]
                pid = self._next_plate_id
                try:
                    geo.CreatePlate(pid, n1, n2, n3, n4)
                except Exception as e:
                    raise RuntimeError(f"Failed to create base plate {pid} (nodes {n1},{n2},{n3},{n4}): {e}")
                self._next_plate_id += 1
                base_plates.append(pid)
                elements.append({
                    "id": pid, "n1": n1, "n2": n2, "n3": n3, "n4": n4,
                    "type": "PLATE", "group": "base",
                })

        # ── STEM PLATES ──
        stem_plates = []
        for iy in range(ny - 1):
            for iz in range(nz - 1):
                n1 = stem_map[(iy, iz)]
                n2 = stem_map[(iy + 1, iz)]
                n3 = stem_map[(iy + 1, iz + 1)]
                n4 = stem_map[(iy, iz + 1)]
                pid = self._next_plate_id
                try:
                    geo.CreatePlate(pid, n1, n2, n3, n4)
                except Exception as e:
                    raise RuntimeError(f"Failed to create stem plate {pid} (nodes {n1},{n2},{n3},{n4}): {e}")
                self._next_plate_id += 1
                stem_plates.append(pid)
                elements.append({
                    "id": pid, "n1": n1, "n2": n2, "n3": n3, "n4": n4,
                    "type": "PLATE", "group": "stem",
                })

        # ── GROUPS — create then explicitly assign plates ──
        group_status = {}
        for group_name, plate_ids in [("BASE_SLAB", base_plates), ("STEM_WALL", stem_plates)]:
            try:
                # Select plates and create the group
                geo.ClearPlateSelection()
                geo.SelectMultiplePlates(plate_ids)
                ret = geo.CreateGroup(3, group_name)

                if ret == -7001:
                    # Group already exists — replace its entities
                    geo.UpdateGroup(group_name, 0, plate_ids)
                    group_status[group_name] = f"updated ({len(plate_ids)} plates)"
                elif ret == 0:
                    group_status[group_name] = f"created ({len(plate_ids)} plates)"
                else:
                    # Fallback: try UpdateGroup with flag=2 (add)
                    geo.UpdateGroup(group_name, 2, plate_ids)
                    group_status[group_name] = f"assigned ({len(plate_ids)} plates)"
            except Exception as e:
                group_status[group_name] = f"error: {e}"

        try:
            geo.ClearPlateSelection()
        except Exception:
            pass

        # Material assigned via .STD file (COM double-converts units)

        # Refresh view
        try:
            self._staad.View.RefreshView()
            self._staad.View.ZoomExtentsMainView()
        except Exception:
            pass

        self._result = {
            "nodes": nodes,
            "elements": elements,
            "base_plates": base_plates,
            "stem_plates": stem_plates,
            "base_map": base_map,
            "stem_map": stem_map,
            "stem_ix": stem_ix,
            "nx": nx, "ny": ny, "nz": nz,
            "dx": dx, "dy": dy, "dz": dz,
            "wall_height": wall_height,
            "run_length": run_length,
            "groups": group_status,
            "totalNodes": len(nodes) + (nz),  # shared row already counted
            "totalPlates": len(base_plates) + len(stem_plates),
            "stemThick": g.get("stemThick", 1.5),
            "baseThick": g.get("baseThick", 2.0),
        }
        return self._result

    # ------------------------------------------------------------------
    # SUPPORTS
    # ------------------------------------------------------------------

    def _node_tributary_area(self, ix, iz):
        """Compute tributary area for a base node at grid position (ix, iz)."""
        nx = self._result["nx"]
        nz = self._result["nz"]
        dx = self._result["dx"]
        dz = self._result["dz"]

        # Half-width contribution at edges, full at interior
        tx = dx / 2 if (ix == 0 or ix == nx - 1) else dx
        tz = dz / 2 if (iz == 0 or iz == nz - 1) else dz
        return tx * tz

    def apply_supports(self, support_config):
        """
        Apply supports to all base slab nodes.

        support_config = {
            "type": "fixed" | "pinned" | "plate_mat",
            "direction": 2,         # plate_mat only: 1=X, 2=Y, 3=Z
            "subgrade": 100.0,      # plate_mat only: subgrade modulus (force/length^3)
        }
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")
        if isinstance(support_config, str):
            support_config = {"type": support_config}

        sup = self._staad.Support
        base_map = self._result["base_map"]
        sup_type = support_config.get("type", "fixed")
        count = 0

        if sup_type == "fixed":
            sup_id = sup.CreateSupportFixed()
            for (ix, iz), nid in base_map.items():
                sup.AssignSupportToNode(nid, sup_id)
                count += 1
            return {"supportType": "Fixed", "nodeCount": count}

        elif sup_type == "pinned":
            sup_id = sup.CreateSupportPinned()
            for (ix, iz), nid in base_map.items():
                sup.AssignSupportToNode(nid, sup_id)
                count += 1
            return {"supportType": "Pinned", "nodeCount": count}

        elif sup_type == "plate_mat":
            direction = support_config.get("direction", 2)  # default Y
            subgrade = support_config.get("subgrade", 100.0)

            # Plate Mat Foundation: spring constant per node = subgrade * tributary area
            # Each node gets a unique spring value based on its tributary area.
            # We group nodes by tributary area to minimise support definitions.

            # Gather (tributary_area -> [node_ids]) mapping
            area_to_nodes = {}
            for (ix, iz), nid in base_map.items():
                trib_area = round(self._node_tributary_area(ix, iz), 6)
                area_to_nodes.setdefault(trib_area, []).append(nid)

            for trib_area, node_ids in area_to_nodes.items():
                k_spring = subgrade * trib_area

                # Build spring array: [KFX, KFY, KFZ, KMX, KMY, KMZ]
                springs = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
                # direction: 1=X, 2=Y, 3=Z
                springs[direction - 1] = k_spring

                # Create spring support via CreateSupportFixedBut
                # Release spec: 0=fixed, 1=released, -1=spring
                release = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0]  # start all released (floats for openstaadpy)
                release[direction - 1] = -1.0                # spring in the specified direction

                sup_id = sup.CreateSupportFixedBut(release, springs)

                for nid in node_ids:
                    sup.AssignSupportToNode(nid, sup_id)
                    count += 1

            dir_names = {1: "X", 2: "Y", 3: "Z"}
            return {
                "supportType": f"Plate Mat (Dir {dir_names.get(direction, '?')}, Subgrade={subgrade})",
                "nodeCount": count,
                "springGroups": len(area_to_nodes),
            }

        else:
            raise ValueError(f"Unknown support type: {sup_type}")

    # ------------------------------------------------------------------
    # LOADS
    # ------------------------------------------------------------------

    def _tributary_factor(self, i, n):
        """Tributary factor: 0.5 for edge, 1.0 for interior."""
        if i == 0 or i == n - 1:
            return 0.5
        return 1.0

    def create_selfweight_load(self):
        """Load case: self-weight in -Y. Per EM 1110-2-2100 Sec. 2-4."""
        load = self._staad.Load
        try:
            lc = load.CreateNewPrimaryLoad("SELF WEIGHT")
            load.SetLoadActive(lc)
            load.AddSelfWeightInXYZ(2, -1.0)
        except Exception as e:
            raise RuntimeError(f"Failed to create self-weight load case: {e}")
        return {"loadCase": lc, "title": "SELF WEIGHT"}

    def create_earth_pressure_load(self, geotech, load_title="EARTH PRESSURE AT-REST"):
        """
        Earth pressure on stem wall (K * gamma * (H - y)).
        Applied as nodal loads in -X direction.
        Per EM 1110-2-2502 Sec. 3-2: lateral earth pressure.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        K = geotech.get("k0", 0.5)
        gamma_s = geotech["soilUnitWt"] / 1000.0  # pcf to kcf (kip/ft^3)
        H = self._result["wall_height"]
        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        try:
            lc = load.CreateNewPrimaryLoad(load_title)
            load.SetLoadActive(lc)
        except Exception as e:
            raise RuntimeError(f"Failed to create load case '{load_title}': {e}")

        total_force = 0.0
        for iy in range(ny):
            y = iy * dy
            p = K * gamma_s * (H - y)
            if p <= 0:
                continue
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p * ty * tz
                nid = stem_map[(iy, iz)]
                try:
                    load.AddNodalLoad([nid], -force, 0.0, 0.0, 0.0, 0.0, 0.0)
                except Exception as e:
                    raise RuntimeError(f"Failed to add nodal load on node {nid} for '{load_title}': {e}")
                total_force += force

        return {"loadCase": lc, "title": load_title, "totalForce": round(total_force, 2)}

    def create_active_pressure_load(self, geotech):
        """Earth pressure using Ka coefficient."""
        gt = dict(geotech)
        gt["k0"] = gt.get("ka", 0.33)
        return self.create_earth_pressure_load(gt, load_title="EARTH PRESSURE ACTIVE")

    def create_hydrostatic_load(self, hydraulic, geotech):
        """
        Hydrostatic pressure on stem wall.
        p(y) = gamma_w * max(0, water_level - y)
        Per EM 1110-2-2502 Sec. 3-4: hydrostatic loading.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        water_level = min(hydraulic.get("diffHead", 0), self._result["wall_height"])
        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        # Water unit weight in kcf (model is ft/kip)
        gamma_w = 0.0624  # kip/ft^3 (62.4 pcf)

        load = self._staad.Load
        try:
            lc = load.CreateNewPrimaryLoad("HYDROSTATIC")
            load.SetLoadActive(lc)
        except Exception as e:
            raise RuntimeError(f"Failed to create HYDROSTATIC load case: {e}")

        total_force = 0.0
        for iy in range(ny):
            y = iy * dy
            depth_below_water = water_level - y
            if depth_below_water <= 0:
                continue
            p = gamma_w * depth_below_water
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p * ty * tz
                nid = stem_map[(iy, iz)]
                try:
                    load.AddNodalLoad([nid], force, 0.0, 0.0, 0.0, 0.0, 0.0)
                except Exception as e:
                    raise RuntimeError(f"Failed to add hydrostatic load on node {nid}: {e}")
                total_force += force

        return {"loadCase": lc, "title": "HYDROSTATIC", "totalForce": round(total_force, 2)}

    def create_uplift_load(self, hydraulic, geotech):
        """Uplift / buoyancy on base slab (uniform upward pressure).
        Per EM 1110-2-2502 Sec. 3-4: uplift due to hydrostatic head."""
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        gamma_w = 0.0624  # kip/ft^3 (62.4 pcf)

        head = hydraulic.get("diffHead", 0)
        p = gamma_w * head

        nx = self._result["nx"]
        nz = self._result["nz"]
        dx = self._result["dx"]
        dz = self._result["dz"]
        base_map = self._result["base_map"]

        load = self._staad.Load
        try:
            lc = load.CreateNewPrimaryLoad("UPLIFT BUOYANCY")
            load.SetLoadActive(lc)
        except Exception as e:
            raise RuntimeError(f"Failed to create UPLIFT BUOYANCY load case: {e}")

        total_force = 0.0
        for ix in range(nx):
            tx = self._tributary_factor(ix, nx) * dx
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p * tx * tz
                nid = base_map[(ix, iz)]
                try:
                    load.AddNodalLoad([nid], 0.0, force, 0.0, 0.0, 0.0, 0.0)
                except Exception as e:
                    raise RuntimeError(f"Failed to add uplift load on node {nid}: {e}")
                total_force += force

        return {"loadCase": lc, "title": "UPLIFT BUOYANCY", "totalForce": round(total_force, 2)}

    def create_seismic_load_x(self, coefficient=0.15, pga=None):
        """
        Seismic horizontal load (pseudo-static in X).
        Per EM 1110-2-2100 Sec. 3-6: kh = (2/3) * PGA when PGA is provided.
        Per ASCE 7-22 Sec. 11.4: site-adjusted seismic coefficient.
        """
        if pga is not None:
            coefficient = (2.0 / 3.0) * pga  # EM 2100 Sec. 3-6
        load = self._staad.Load
        try:
            lc = load.CreateNewPrimaryLoad("SEISMIC HORIZONTAL")
            load.SetLoadActive(lc)
            load.AddSelfWeightInXYZ(1, coefficient)
        except Exception as e:
            raise RuntimeError(f"Failed to create SEISMIC HORIZONTAL load (kh={coefficient}): {e}")
        return {"loadCase": lc, "title": "SEISMIC HORIZONTAL", "kh": round(coefficient, 4)}

    def create_seismic_load_y(self, coefficient=-0.10, pga=None):
        """
        Seismic vertical load (pseudo-static in Y).
        Per EM 1110-2-2100 Sec. 3-6: kv = kh / 2 when PGA is provided.
        Per ASCE 7-22 Sec. 12.4.2: vertical seismic effect.
        """
        if pga is not None:
            coefficient = -((2.0 / 3.0) * pga) / 2.0  # EM 2100 Sec. 3-6
        load = self._staad.Load
        try:
            lc = load.CreateNewPrimaryLoad("SEISMIC VERTICAL")
            load.SetLoadActive(lc)
            load.AddSelfWeightInXYZ(2, coefficient)
        except Exception as e:
            raise RuntimeError(f"Failed to create SEISMIC VERTICAL load (kv={coefficient}): {e}")
        return {"loadCase": lc, "title": "SEISMIC VERTICAL", "kv": round(coefficient, 4)}

    def create_surcharge_on_heel(self, surcharge_pressure):
        """Uniform vertical surcharge on heel portion of base."""
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        stem_ix = self._result["stem_ix"]
        nx = self._result["nx"]
        nz = self._result["nz"]
        dx = self._result["dx"]
        dz = self._result["dz"]
        base_map = self._result["base_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("SURCHARGE ON HEEL")
        load.SetLoadActive(lc)

        total_force = 0.0
        for ix in range(stem_ix, nx):
            tx = self._tributary_factor(ix - stem_ix, nx - stem_ix) * dx
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = surcharge_pressure * tx * tz
                nid = base_map[(ix, iz)]
                load.AddNodalLoad([nid], 0.0, -force, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {"loadCase": lc, "title": "SURCHARGE ON HEEL", "totalForce": round(total_force, 2)}

    # ------------------------------------------------------------------
    # ADDITIONAL LOAD CASES (EM 1110-2-2502 / EM 1110-2-2100)
    # ------------------------------------------------------------------

    def create_silt_pressure(self, geotech):
        """
        Silt/sediment pressure on stem wall — EM 1110-2-2502 Sec. 3-3.
        p(y) = K0_silt * gamma_silt * (H_silt - y) applied as -X nodal loads
        on the heel (earth) side of the stem.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        gamma_silt_pcf = geotech.get("siltUnitWt", 85.0)  # pcf default for submerged silt
        gamma_silt = gamma_silt_pcf / 1000.0  # pcf -> kcf
        K0_silt = geotech.get("k0Silt", 0.5)
        H_silt_ft = geotech.get("siltDepth", 0.0)  # depth of silt from base

        H = self._result["wall_height"]
        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("SILT PRESSURE")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            y = iy * dy
            depth_in_silt = H_silt_ft - y  # silt measured from base up
            if depth_in_silt <= 0:
                continue
            p = K0_silt * gamma_silt * depth_in_silt
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p * ty * tz
                nid = stem_map[(iy, iz)]
                load.AddNodalLoad([nid], -force, 0.0, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {"loadCase": lc, "title": "SILT PRESSURE", "totalForce": round(total_force, 2)}

    def create_surcharge_live_load(self, surcharge_psf=250.0):
        """
        Uniform surcharge live load on backfill — EM 1110-2-2104 Table 2-5.
        Applied as equivalent horizontal pressure on stem: p = Ka * q_surcharge.
        Default 250 psf per ASCE 7 for highway HL-93 equivalent.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        q_ksf = surcharge_psf / 1000.0  # psf -> ksf
        ka = 0.33  # use active coefficient for surcharge
        p_uniform = ka * q_ksf  # uniform horizontal pressure (ksf)

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("SURCHARGE LIVE LOAD")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p_uniform * ty * tz
                nid = stem_map[(iy, iz)]
                load.AddNodalLoad([nid], -force, 0.0, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {"loadCase": lc, "title": "SURCHARGE LIVE LOAD", "totalForce": round(total_force, 2)}

    def create_wave_load(self, hydraulic):
        """
        Wave load on stem wall — EM 1110-2-2502 Sec. 3-4.
        Simplified: wave pressure = gamma_w * Hw applied at SWL over wave height.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        gamma_w = 0.0624  # kip/ft^3
        Hw_ft = hydraulic.get("waveHeight", 0.0)
        water_level = min(hydraulic.get("diffHead", 0), self._result["wall_height"])

        if Hw_ft <= 0 or water_level <= 0:
            load = self._staad.Load
            lc = load.CreateNewPrimaryLoad("WAVE LOAD")
            load.SetLoadActive(lc)
            return {"loadCase": lc, "title": "WAVE LOAD", "totalForce": 0.0}

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        # Wave pressure zone: from water_level to water_level + Hw (capped at wall top)
        wave_top = min(water_level + Hw_ft, self._result["wall_height"])
        p_wave = gamma_w * Hw_ft  # peak wave pressure (ksf)

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("WAVE LOAD")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            y = iy * dy
            if y < water_level or y >= wave_top:
                continue
            # Linear decay from peak at SWL to zero at wave top
            frac = 1.0 - (y - water_level) / Hw_ft if Hw_ft > 0 else 0.0
            p = p_wave * max(0.0, frac)
            if p <= 0:
                continue
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p * ty * tz
                if force <= 0:
                    continue
                nid = stem_map[(iy, iz)]
                load.AddNodalLoad([nid], force, 0.0, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {"loadCase": lc, "title": "WAVE LOAD", "totalForce": round(total_force, 2)}

    def create_hydrodynamic_seismic(self, hydraulic, kh=0.10):
        """
        Hydrodynamic seismic pressure — EM 1110-2-2100 Sec. 3-6.
        Westergaard added-mass: p(y) = (7/8) * kh * gamma_w * sqrt(H_w * y)
        Applied on wet face of stem wall (+X direction).
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        import math as _math
        gamma_w = 0.0624  # kip/ft^3
        water_level = min(hydraulic.get("diffHead", 0), self._result["wall_height"])

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("HYDRODYNAMIC SEISMIC")
        load.SetLoadActive(lc)

        total_force = 0.0
        if water_level > 0 and kh > 0:
            for iy in range(ny):
                y = iy * dy
                depth_below_water = water_level - y
                if depth_below_water <= 0:
                    continue
                # Westergaard: p = (7/8) * kh * gamma_w * sqrt(H_w * depth)
                p = (7.0 / 8.0) * kh * gamma_w * _math.sqrt(water_level * depth_below_water)
                ty = self._tributary_factor(iy, ny) * dy
                for iz in range(nz):
                    tz = self._tributary_factor(iz, nz) * dz
                    force = p * ty * tz
                    nid = stem_map[(iy, iz)]
                    load.AddNodalLoad([nid], force, 0.0, 0.0, 0.0, 0.0, 0.0)
                    total_force += force

        return {"loadCase": lc, "title": "HYDRODYNAMIC SEISMIC", "totalForce": round(total_force, 2)}

    def create_mononobe_okabe(self, geotech, kh=0.10, kv=0.05):
        """
        Mononobe-Okabe dynamic earth pressure increment — EM 1110-2-2100 Sec. 3-6.
        Computes Ka_seismic and applies the INCREMENTAL pressure (Ka_seismic - Ka_static)
        on stem wall as -X nodal loads.

        Ka_seismic per M-O equation:
        Ka_ae = cos²(phi - theta - psi) /
                [cos(psi) * cos²(theta) * cos(delta + theta + psi) *
                 (1 + sqrt(sin(phi+delta)*sin(phi-psi-beta) /
                           (cos(delta+theta+psi)*cos(beta-theta))))²]
        where psi = atan(kh / (1 - kv))
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        import math as _math
        phi_deg = geotech.get("frictionAngle", 30.0)
        delta_deg = phi_deg * 2.0 / 3.0  # wall-soil friction ~ 2/3 phi
        beta_deg = 0.0   # backfill slope angle (horizontal)
        theta_deg = 0.0  # wall face inclination (vertical)

        phi = _math.radians(phi_deg)
        delta = _math.radians(delta_deg)
        beta = _math.radians(beta_deg)
        theta = _math.radians(theta_deg)
        psi = _math.atan(kh / max(1.0 - kv, 0.01))

        # M-O active coefficient
        num = _math.cos(phi - theta - psi) ** 2
        sin_term = _math.sin(phi + delta) * _math.sin(phi - psi - beta)
        cos_term = _math.cos(delta + theta + psi) * _math.cos(beta - theta)
        if cos_term > 0 and sin_term >= 0:
            sqrt_term = _math.sqrt(sin_term / cos_term)
        else:
            sqrt_term = 0.0
        denom = _math.cos(psi) * (_math.cos(theta) ** 2) * _math.cos(delta + theta + psi) * (1.0 + sqrt_term) ** 2
        Ka_ae = num / max(denom, 0.001)

        Ka_static = geotech.get("ka", 0.33)
        delta_Ka = max(Ka_ae - Ka_static, 0.0)  # incremental coefficient

        gamma_s = geotech["soilUnitWt"] / 1000.0  # pcf -> kcf
        H = self._result["wall_height"]
        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("MONONOBE-OKABE ACTIVE")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            y = iy * dy
            p = delta_Ka * gamma_s * (H - y)
            if p <= 0:
                continue
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p * ty * tz
                nid = stem_map[(iy, iz)]
                load.AddNodalLoad([nid], -force, 0.0, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {
            "loadCase": lc, "title": "MONONOBE-OKABE ACTIVE",
            "totalForce": round(total_force, 2),
            "Ka_ae": round(Ka_ae, 4), "Ka_static": Ka_static,
            "delta_Ka": round(delta_Ka, 4),
        }

    def create_debris_impact(self, impact_force_kips=10.0, impact_height_ft=None):
        """
        Debris/ice impact load — EM 1110-2-2502 Sec. 3-5.
        Point load applied at impact height on stem wall (+X direction).
        Default 10 kips per FEMA P-55 for floating debris.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        water_level = self._result["wall_height"]  # default: at top
        if impact_height_ft is not None:
            impact_y = min(impact_height_ft, self._result["wall_height"])
        else:
            impact_y = water_level * 0.75  # 3/4 of wall height default

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        # Find closest row to impact height
        closest_iy = min(range(ny), key=lambda iy: abs(iy * dy - impact_y))
        mid_iz = nz // 2  # apply at center of run length

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("DEBRIS IMPACT")
        load.SetLoadActive(lc)

        # Distribute impact force across nodes at the impact row (center 3 nodes)
        impact_nodes = []
        for iz in range(max(0, mid_iz - 1), min(nz, mid_iz + 2)):
            if (closest_iy, iz) in stem_map:
                impact_nodes.append(stem_map[(closest_iy, iz)])

        force_per_node = impact_force_kips / max(len(impact_nodes), 1)
        for nid in impact_nodes:
            load.AddNodalLoad([nid], force_per_node, 0.0, 0.0, 0.0, 0.0, 0.0)

        return {
            "loadCase": lc, "title": "DEBRIS IMPACT",
            "totalForce": round(impact_force_kips, 2),
            "impactHeight": round(closest_iy * dy, 2),
        }

    def create_wind_load(self, wind_speed_mph=90.0, exposure="C"):
        """
        Wind load on exposed wall face — ASCE 7 Ch. 27-30.
        Simplified: p_wind = 0.00256 * Kz * Kd * V^2 * G * Cp (psf)
        Applied as +X horizontal pressure on stem above water.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        # ASCE 7 simplified wind parameters
        Kz = {"B": 0.70, "C": 0.85, "D": 1.03}.get(exposure, 0.85)
        Kd = 0.85  # directionality factor for walls
        G = 0.85   # gust factor
        Cp = 0.80  # pressure coefficient for solid wall

        p_psf = 0.00256 * Kz * Kd * (wind_speed_mph ** 2) * G * Cp
        p_ksf = p_psf / 1000.0

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("WIND LOAD")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p_ksf * ty * tz
                nid = stem_map[(iy, iz)]
                load.AddNodalLoad([nid], force, 0.0, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {
            "loadCase": lc, "title": "WIND LOAD",
            "totalForce": round(total_force, 2),
            "p_psf": round(p_psf, 1),
        }

    def create_temperature_shrinkage(self, delta_T_F=30.0):
        """
        Temperature / shrinkage equivalent load — ACI 350-20 Sec. 6.3.
        Models restrained thermal strain as equivalent nodal forces on stem.
        delta_T_F: temperature differential in Fahrenheit.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        import math as _math
        alpha = 5.5e-6  # coefficient of thermal expansion (1/degF) for concrete
        fc_psi = self._result.get("fc_psi", 4000.0)
        E_psi = 57000.0 * _math.sqrt(fc_psi)
        E_ksf = E_psi * 144.0 / 1000.0  # psi -> ksf

        stem_thick_ft = self._result.get("stemThick", 1.5)
        # Equivalent restrained thermal stress: sigma = E * alpha * deltaT
        # Applied as in-plane force per unit width: N = sigma * thickness
        sigma_ksf = E_ksf * alpha * delta_T_F
        N_klf = sigma_ksf * stem_thick_ft  # kip per linear foot of wall height

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("TEMPERATURE/SHRINKAGE")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                # Apply as horizontal force in Z (along wall length — restrained direction)
                force = N_klf * ty  # force per node row
                nid = stem_map[(iy, iz)]
                # Edge vs interior node tributary in Z
                f_node = force * (self._tributary_factor(iz, nz) * dz) / (nz * dz) * nz
                load.AddNodalLoad([nid], 0.0, 0.0, f_node, 0.0, 0.0, 0.0)
                total_force += abs(f_node)

        return {
            "loadCase": lc, "title": "TEMPERATURE/SHRINKAGE",
            "totalForce": round(total_force, 2),
            "sigma_ksf": round(sigma_ksf, 2),
        }

    def create_passive_earth_pressure(self, geotech):
        """
        Passive earth pressure on toe side — EM 1110-2-2100 Sec. 3-5.
        Stabilizing force: p(y) = Kp * gamma_s * y (from ground surface down).
        Applied as +X nodal loads on toe-side of base slab nodes at stem face.
        Note: This is a STABILIZING load used in sliding resistance checks.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        Kp = geotech.get("kp", 3.0)
        gamma_s = geotech["soilUnitWt"] / 1000.0  # pcf -> kcf
        base_thick_ft = self._result.get("baseThick", 2.0)
        key_depth_ft = geotech.get("keyDepth", 0.0)
        embedment_ft = base_thick_ft + key_depth_ft  # total embedment depth

        nz = self._result["nz"]
        dz = self._result["dz"]
        stem_ix = self._result["stem_ix"]
        base_map = self._result["base_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("PASSIVE EARTH PRESSURE")
        load.SetLoadActive(lc)

        # Average passive pressure over embedment depth
        p_avg = Kp * gamma_s * embedment_ft / 2.0  # ksf (triangular avg)
        total_force = 0.0

        # Apply on toe-side nodes at stem face (ix = 0 to stem_ix)
        for ix in range(stem_ix + 1):
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                tx = self._tributary_factor(ix, stem_ix + 1) * self._result["dx"]
                # Only apply at the toe edge (ix = 0)
                if ix == 0:
                    force = p_avg * embedment_ft * tz  # total passive per unit run
                    nid = base_map[(ix, iz)]
                    load.AddNodalLoad([nid], force, 0.0, 0.0, 0.0, 0.0, 0.0)
                    total_force += force

        return {
            "loadCase": lc, "title": "PASSIVE EARTH PRESSURE",
            "totalForce": round(total_force, 2),
            "Kp": Kp, "embedment_ft": embedment_ft,
        }

    # ------------------------------------------------------------------
    # ASCE 7 LOAD CASES
    # ------------------------------------------------------------------

    def create_snow_load(self, snow_params):
        """
        Snow load on horizontal surfaces — ASCE 7 Ch. 7.
        pf = 0.7 * Ce * Ct * Is * pg  (flat roof snow load, ASCE 7 Eq. 7.3-1)
        Applied as uniform downward pressure on base slab heel and wall top.

        snow_params keys:
            pg: ground snow load (psf)
            Ce: exposure factor (Table 7.3-1, default 1.0)
            Ct: thermal factor (Table 7.3-2, default 1.0)
            Is: importance factor (Table 1.5-2, default 1.0)
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        pg_psf = snow_params.get("pg", 0.0)
        Ce = snow_params.get("Ce", 1.0)
        Ct = snow_params.get("Ct", 1.0)
        Is = snow_params.get("Is", 1.0)

        # ASCE 7 Eq. 7.3-1: flat roof snow load
        pf_psf = 0.7 * Ce * Ct * Is * pg_psf
        pf_ksf = pf_psf / 1000.0  # psf -> ksf

        # Apply on heel portion of base slab (exposed horizontal surface behind wall)
        stem_ix = self._result["stem_ix"]
        nx = self._result["nx"]
        nz = self._result["nz"]
        dx = self._result["dx"]
        dz = self._result["dz"]
        base_map = self._result["base_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("SNOW LOAD")
        load.SetLoadActive(lc)

        total_force = 0.0
        for ix in range(stem_ix, nx):
            tx = self._tributary_factor(ix - stem_ix, nx - stem_ix) * dx
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = pf_ksf * tx * tz
                nid = base_map[(ix, iz)]
                load.AddNodalLoad([nid], 0.0, -force, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {
            "loadCase": lc, "title": "SNOW LOAD",
            "totalForce": round(total_force, 2),
            "pf_psf": round(pf_psf, 1), "pg_psf": pg_psf,
        }

    def create_rain_load(self, rain_depth_in=2.0):
        """
        Rain / ponding load on horizontal surfaces — ASCE 7 Ch. 8.
        R = 5.2 * ds  (psf, where ds = depth of water in inches, ASCE 7 Eq. 8.3-1)
        Applied as uniform downward pressure on base slab heel.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        # ASCE 7 Eq. 8.3-1: R = 5.2 * ds (psf)
        R_psf = 5.2 * rain_depth_in
        R_ksf = R_psf / 1000.0

        stem_ix = self._result["stem_ix"]
        nx = self._result["nx"]
        nz = self._result["nz"]
        dx = self._result["dx"]
        dz = self._result["dz"]
        base_map = self._result["base_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("RAIN LOAD")
        load.SetLoadActive(lc)

        total_force = 0.0
        for ix in range(stem_ix, nx):
            tx = self._tributary_factor(ix - stem_ix, nx - stem_ix) * dx
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = R_ksf * tx * tz
                nid = base_map[(ix, iz)]
                load.AddNodalLoad([nid], 0.0, -force, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {
            "loadCase": lc, "title": "RAIN LOAD",
            "totalForce": round(total_force, 2),
            "R_psf": round(R_psf, 1),
        }

    def create_ice_load(self, ice_thickness_in=0.5, ice_density_pcf=56.0):
        """
        Atmospheric ice load — ASCE 7 Ch. 10.
        Applied as uniform weight on exposed stem wall surfaces.
        Weight per unit area = ice_density * ice_thickness.
        """
        if self._result is None:
            raise RuntimeError("Generate geometry first")

        t_ice_ft = ice_thickness_in / 12.0  # in -> ft
        gamma_ice = ice_density_pcf / 1000.0  # pcf -> kcf
        p_ice_ksf = gamma_ice * t_ice_ft  # ksf

        ny = self._result["ny"]
        nz = self._result["nz"]
        dy = self._result["dy"]
        dz = self._result["dz"]
        stem_map = self._result["stem_map"]

        load = self._staad.Load
        lc = load.CreateNewPrimaryLoad("ICE LOAD")
        load.SetLoadActive(lc)

        total_force = 0.0
        for iy in range(ny):
            ty = self._tributary_factor(iy, ny) * dy
            for iz in range(nz):
                tz = self._tributary_factor(iz, nz) * dz
                force = p_ice_ksf * ty * tz
                nid = stem_map[(iy, iz)]
                # Ice weight acts downward (-Y) on stem face
                load.AddNodalLoad([nid], 0.0, -force, 0.0, 0.0, 0.0, 0.0)
                total_force += force

        return {
            "loadCase": lc, "title": "ICE LOAD",
            "totalForce": round(total_force, 2),
            "p_psf": round(p_ice_ksf * 1000.0, 1),
        }

    # ------------------------------------------------------------------
    # STAAD COMMAND TEXT GENERATORS
    # ------------------------------------------------------------------

    @staticmethod
    def _build_node_ranges(node_ids):
        """Compress [1,2,3,5,6,10] into [(1,3),(5,6),(10,10)]."""
        if not node_ids:
            return []
        ids = sorted(set(node_ids))
        ranges, start, prev = [], ids[0], ids[0]
        for nid in ids[1:]:
            if nid == prev + 1:
                prev = nid
            else:
                ranges.append((start, prev))
                start = prev = nid
        ranges.append((start, prev))
        return ranges

    def _support_command_text(self, support_config):
        """Build the STAAD SUPPORTS command block for all support types.
        Uses BASE_SLAB group to restrict supports to base slab nodes only."""
        sup_type = support_config.get("type", "fixed")

        if sup_type == "fixed":
            return "SUPPORTS\nBASE_SLAB FIXED"
        elif sup_type == "pinned":
            return "SUPPORTS\nBASE_SLAB PINNED"
        elif sup_type == "plate_mat":
            direction = {1: "X", 2: "Y", 3: "Z"}.get(support_config.get("direction", 2), "Y")
            subgrade = support_config.get("subgrade", 100.0)
            return (
                f"SUPPORTS\n"
                f"BASE_SLAB PLATE MAT DIR {direction} SUBGRADE {subgrade}"
            )
        else:
            return "SUPPORTS\nBASE_SLAB FIXED"

    # ------------------------------------------------------------------
    # WRITE COMMANDS INTO .STD FILE
    # ------------------------------------------------------------------

    def _write_to_std_file(self, support_config=None, combo_data=None):
        """
        Save model, insert element properties, supports, and
        load combinations directly into the .STD file, then reopen in STAAD.
        """
        # 1. Save current model and get file path
        self._staad.SaveModel(True)
        file_path = self._staad.GetSTAADFile(bFullPath=True)

        # 2. Read .STD file (shared read — STAAD keeps file open)
        with open(file_path, "r", errors="ignore") as f:
            lines = f.read().split("\n")

        # 3. Build insertion texts
        # Element property (plate thickness by group)
        stem_thick = self._result.get("stemThick", 1.5)
        base_thick = self._result.get("baseThick", 2.0)
        elem_prop_text = (
            "ELEMENT PROPERTY\n"
            f"STEM_WALL THICKNESS {stem_thick}\n"
            f"BASE_SLAB THICKNESS {base_thick}"
        )

        # Material definition in FEET/KIP units — computed from f'c
        import math as _math
        fc_psi = self._result.get("fc_psi", 4000.0)
        nu = 0.17
        E_psi = 57000.0 * _math.sqrt(fc_psi)
        E_ksf = E_psi * 144.0 / 1000.0     # psi -> ksf
        G_ksf = E_ksf / (2.0 * (1.0 + nu))
        FCU_ksf = fc_psi * 144.0 / 1000.0  # psi -> ksf
        material_text = (
            "DEFINE MATERIAL START\n"
            "ISOTROPIC CONCRETE\n"
            f"E {E_ksf:.1f}\n"
            f"POISSON {nu}\n"
            "DENSITY 0.15\n"
            "ALPHA 5.5e-06\n"
            "DAMP 0.05\n"
            f"G {G_ksf:.1f}\n"
            "TYPE CONCRETE\n"
            f"STRENGTH FCU {FCU_ksf:.1f}\n"
            "END DEFINE MATERIAL\n"
            "CONSTANTS\n"
            "MATERIAL CONCRETE ALL"
        )

        support_text = ""
        if support_config:
            support_text = self._support_command_text(support_config)

        combo_text = ""
        if combo_data:
            combo_text = combo_data["staad_text"]

        # 4. Single-pass rebuild — strip and replace key sections
        result = []
        inserted_props = False
        inserted_support = False
        inserted_combo = False
        in_material_block = False

        for line in lines:
            upper = line.strip().upper()

            # Skip existing DEFINE MATERIAL ... END DEFINE MATERIAL block
            if upper.startswith("DEFINE MATERIAL"):
                in_material_block = True
                continue
            if in_material_block:
                if upper.startswith("END DEFINE MATERIAL"):
                    in_material_block = False
                continue

            # Skip existing CONSTANTS, MATERIAL, ELEMENT PROPERTY lines
            if upper.startswith("CONSTANTS") or upper.startswith("MATERIAL "):
                continue
            if upper.startswith("ELEMENT PROPERTY") or upper.startswith("STEM_WALL THICKNESS") or upper.startswith("BASE_SLAB THICKNESS"):
                continue

            # Skip existing SUPPORTS
            if upper.startswith("SUPPORTS") or upper.startswith("BASE_SLAB FIXED") or upper.startswith("BASE_SLAB PINNED") or upper.startswith("BASE_SLAB PLATE"):
                continue

            # Insert our blocks before the first LOAD command
            if not inserted_props and upper.startswith("LOAD "):
                result.append("")
                result.append(elem_prop_text)
                result.append("")
                result.append(material_text)
                result.append("")
                if support_text:
                    result.append(support_text)
                    result.append("")
                inserted_props = True
                inserted_support = True

            # Skip PERFORM ANALYSIS / FINISH — we append at end
            if upper.startswith("PERFORM ANALYSIS"):
                if combo_text and not inserted_combo:
                    result.append("")
                    result.append(combo_text)
                    result.append("")
                    inserted_combo = True
                continue
            if upper == "FINISH":
                continue

            result.append(line)

        # Append anything not yet inserted
        if not inserted_props:
            result.append("")
            result.append(elem_prop_text)
            result.append("")
            result.append(material_text)
            if support_text:
                result.append("")
                result.append(support_text)
        if combo_text and not inserted_combo:
            result.append("")
            result.append(combo_text)

        # Always end with PERFORM ANALYSIS + FINISH
        result.append("")
        result.append("PERFORM ANALYSIS")
        result.append("FINISH")

        # 5. Close file, wait for lock release, write, and reopen
        self._staad.CloseSTAADFile()

        # Retry write — STAAD may hold the lock briefly after close
        modified = "\n".join(result)
        for attempt in range(10):
            try:
                with open(file_path, "w", errors="ignore") as f:
                    f.write(modified)
                break
            except PermissionError:
                time.sleep(0.5)
        else:
            raise RuntimeError(f"Cannot write to {file_path} — file still locked")

        # 6. Reopen the modified file in the same STAAD instance
        self._staad.OpenSTAADFile(file_path)

        return {
            "file_modified": True,
            "file_path": file_path,
            "support_inserted": bool(support_text),
            "combos_inserted": bool(combo_text),
        }

    @staticmethod
    def generate_usace_combinations(load_case_map):
        """
        Generate STAAD load combination commands per USACE EM 1110-2-2104,
        EM 1110-2-2502, EM 1110-2-2100, and ASCE 7.

        load_case_map: dict mapping load type to STAAD load case number.
            Keys: "D", "Hs", "E0", "U", "Ea", "EQ_X", "EQ_Y",
                  "Silt", "Q", "Wave", "Hd", "MO", "Im", "W"
        """
        D    = load_case_map.get("D", 1)
        Hs   = load_case_map.get("Hs", 2)
        E0   = load_case_map.get("E0", 3)
        U    = load_case_map.get("U", 4)
        Ea   = load_case_map.get("Ea", 5)
        EQ_X = load_case_map.get("EQ_X", 6)
        EQ_Y = load_case_map.get("EQ_Y", 7)
        Silt = load_case_map.get("Silt")
        Q    = load_case_map.get("Q")
        Wave = load_case_map.get("Wave")
        Hd   = load_case_map.get("Hd")
        MO   = load_case_map.get("MO")
        Im   = load_case_map.get("Im")
        W    = load_case_map.get("W")
        S    = load_case_map.get("S")
        R    = load_case_map.get("R")
        Di   = load_case_map.get("Di")

        combos = [
            # ── EM 1110-2-2104 Table 2-5: Usual/Unusual/Extreme (Service) ──
            {
                "id": 101, "name": "Usual",
                "category": "Usual",
                "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0},
                "ref": "EM 1110-2-2104 Table 2-5, Case I",
            },
            {
                "id": 102, "name": "Unusual - Flood",
                "category": "Unusual",
                "factors": {D: 1.0, Hs: 1.3, Ea: 1.0, U: 1.0},
                "ref": "EM 1110-2-2104 Table 2-5, Case IIa",
            },
            {
                "id": 103, "name": "Unusual - Seismic",
                "category": "Unusual",
                "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0, EQ_X: 1.0, EQ_Y: 0.67},
                "ref": "EM 1110-2-2104 Table 2-5, Case IIb; ASCE 7-22 Sec. 12.4.2",
            },
            {
                "id": 104, "name": "Extreme - Max Flood",
                "category": "Extreme",
                "factors": {D: 1.0, Hs: 1.5, Ea: 1.3, U: 1.3},
                "ref": "EM 1110-2-2104 Table 2-5, Case IIIa",
            },
            {
                "id": 105, "name": "Extreme - MCE Seismic",
                "category": "Extreme",
                "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0, EQ_X: 1.5, EQ_Y: 1.0},
                "ref": "EM 1110-2-2104 Table 2-5, Case IIIb; EM 1110-2-2100 Sec. 3-6",
            },
            # ── EM 1110-2-2104 Table 2-6: Strength Design (LRFD) ──
            {
                "id": 106, "name": "Strength I (1.4D + 1.7Hs)",
                "category": "Strength",
                "factors": {D: 1.4, Hs: 1.7, Ea: 1.4, U: 1.0},
                "ref": "EM 1110-2-2104 Table 2-6, Load Case 1; ASCE 7-22 Eq. 2.3.2-1",
            },
            {
                "id": 107, "name": "Strength II",
                "category": "Strength",
                "factors": {D: 1.2, Hs: 1.4, Ea: 1.4, U: 1.0},
                "ref": "EM 1110-2-2104 Table 2-6, Load Case 2; ASCE 7-22 Eq. 2.3.2-2",
            },
            {
                "id": 108, "name": "Extreme Event I",
                "category": "Strength",
                "factors": {D: 1.25, Hs: 1.0, Ea: 1.0, U: 1.0, EQ_X: 1.0},
                "ref": "EM 1110-2-2104 Table 2-6, Load Case 5; ASCE 7-22 Eq. 2.3.6-1",
            },
            {
                "id": 109, "name": "Service I",
                "category": "Service",
                "factors": {D: 1.0, Hs: 1.0, Ea: 1.0, U: 1.0},
                "ref": "EM 1110-2-2104 Table 2-5, Case I (unfactored for serviceability)",
            },
            {
                "id": 110, "name": "Construction",
                "category": "Construction",
                "factors": {D: 1.2, Ea: 1.4},
                "ref": "EM 1110-2-2104 Table 2-6, Load Case 2 (no water during construction)",
            },
        ]

        # ── NEW: EM 1110-2-2502 / EM 1110-2-2100 additional combos ──
        # Only include combos for load cases that were actually generated
        if Silt is not None:
            combos.append({
                "id": 111, "name": "Usual + Silt",
                "category": "Usual",
                "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0, Silt: 1.0},
            })

        if Q is not None:
            combos.append({
                "id": 112, "name": "Usual + Surcharge",
                "category": "Usual",
                "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0, Q: 1.0},
            })

        # Seismic + Flood — EM 1110-2-2100 Table 3-2
        if Hd is not None:
            combos.append({
                "id": 113, "name": "Unusual - Seismic + Flood",
                "category": "Unusual",
                "factors": {D: 1.0, Hs: 1.3, E0: 1.0, U: 1.0,
                            EQ_X: 1.0, EQ_Y: 0.67, Hd: 1.0},
            })

        # MCE + Flood + Mononobe-Okabe — EM 1110-2-2100 Sec. 3-6
        if Hd is not None and MO is not None:
            combos.append({
                "id": 114, "name": "Extreme - MCE + Flood",
                "category": "Extreme",
                "factors": {D: 1.0, Hs: 1.5, MO: 1.0, U: 1.3,
                            EQ_X: 1.5, Hd: 1.0},
            })

        # Debris impact — EM 1110-2-2502 Sec. 3-5
        if Im is not None:
            combos.append({
                "id": 115, "name": "Unusual - Debris Impact",
                "category": "Unusual",
                "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0, Im: 1.0},
            })

        # Construction dewatered — EM 1110-2-2104
        if Q is not None:
            combos.append({
                "id": 116, "name": "Construction - Dewatered",
                "category": "Construction",
                "factors": {D: 1.2, Ea: 1.4, Q: 1.0},
            })

        # Wind-dominant — ASCE 7 Strength III
        if W is not None:
            combos.append({
                "id": 117, "name": "Strength III (Wind)",
                "category": "Strength",
                "factors": {D: 1.2, Hs: 1.0, Ea: 1.0, U: 1.0, W: 1.0},
            })

        # Dead-dominant — ASCE 7 Strength IV
        combos.append({
            "id": 118, "name": "Strength IV (Dead)",
            "category": "Strength",
            "factors": {D: 1.4, E0: 1.4},
        })

        # Seismic + wind — ASCE 7 Strength V
        if W is not None:
            combos.append({
                "id": 119, "name": "Strength V",
                "category": "Strength",
                "factors": {D: 1.2, Hs: 1.0, Ea: 1.0, U: 1.0,
                            EQ_X: 1.0, W: 0.5},
            })

        # Impact at strength — ASCE 7 Extreme Event II
        if Im is not None:
            combos.append({
                "id": 120, "name": "Extreme Event II",
                "category": "Strength",
                "factors": {D: 1.25, Hs: 1.0, Ea: 1.0, U: 1.0, Im: 1.0},
            })

        # ── EM 1110-2-2100 Table 3-2: Stability combos with required FOS ──
        combos.append({
            "id": 121, "name": "Stability - Usual",
            "category": "Stability-Usual",
            "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0},
        })
        combos.append({
            "id": 122, "name": "Stability - Unusual",
            "category": "Stability-Unusual",
            "factors": {D: 1.0, Hs: 1.3, Ea: 1.0, U: 1.0},
        })
        combos.append({
            "id": 123, "name": "Stability - Extreme",
            "category": "Stability-Extreme",
            "factors": {D: 1.0, Hs: 1.0, E0: 1.0, U: 1.0, EQ_X: 1.5, EQ_Y: 1.0},
        })

        # ── ASCE 7 Sec. 2.3: Strength Design Combinations ──

        # ASCE 7 Combo 3: 1.2D + 1.6S + 0.5W — Snow dominant
        if S is not None:
            combo_factors = {D: 1.2, Ea: 1.0, U: 1.0, S: 1.6}
            if W is not None:
                combo_factors[W] = 0.5
            combos.append({
                "id": 124, "name": "ASCE 7 Combo 3 (1.2D + 1.6S)",
                "category": "Strength",
                "factors": combo_factors,
            })

        # ASCE 7 Combo 4: 1.2D + 1.0W + 0.5S — Wind + Snow
        if W is not None and S is not None:
            combos.append({
                "id": 125, "name": "ASCE 7 Combo 4 (1.2D + 1.0W + 0.5S)",
                "category": "Strength",
                "factors": {D: 1.2, Hs: 1.0, Ea: 1.0, U: 1.0, W: 1.0, S: 0.5},
            })

        # ASCE 7 Combo 5: 1.2D + 1.0E + 0.2S — Seismic + Snow
        if S is not None:
            combos.append({
                "id": 126, "name": "ASCE 7 Combo 5 (1.2D + 1.0E + 0.2S)",
                "category": "Strength",
                "factors": {D: 1.2, Hs: 1.0, Ea: 1.0, U: 1.0,
                            EQ_X: 1.0, S: 0.2},
            })

        # ASCE 7 Combo 6: 0.9D + 1.0W — Minimum dead + wind (uplift/overturning)
        if W is not None:
            combos.append({
                "id": 127, "name": "ASCE 7 Combo 6 (0.9D + 1.0W)",
                "category": "Strength",
                "factors": {D: 0.9, W: 1.0},
            })

        # ASCE 7 Combo 7: 0.9D + 1.0E — Minimum dead + seismic (overturning)
        combos.append({
            "id": 128, "name": "ASCE 7 Combo 7 (0.9D + 1.0E)",
            "category": "Strength",
            "factors": {D: 0.9, EQ_X: 1.0},
        })

        # 0.9D + 1.6H (earth) — ASCE 7 Sec. 2.3.6 lateral earth pressure
        combos.append({
            "id": 129, "name": "ASCE 7 (0.9D + 1.6H)",
            "category": "Strength",
            "factors": {D: 0.9, Ea: 1.6, U: 1.0},
        })

        # Rain load combinations — ASCE 7 Ch. 8
        if R is not None:
            combos.append({
                "id": 130, "name": "ASCE 7 (1.2D + 1.6R)",
                "category": "Strength",
                "factors": {D: 1.2, Ea: 1.0, U: 1.0, R: 1.6},
            })

        # Ice load combination — ASCE 7 Ch. 10
        if Di is not None:
            combo_factors = {D: 1.2, Ea: 1.0, U: 1.0, Di: 1.0}
            if W is not None:
                combo_factors[W] = 0.5
            combos.append({
                "id": 131, "name": "ASCE 7 (1.2D + 1.0Di + 0.5W)",
                "category": "Strength",
                "factors": combo_factors,
            })

        # Snow + Rain combined — ASCE 7 alternate
        if S is not None and R is not None:
            combos.append({
                "id": 132, "name": "ASCE 7 (1.2D + 1.6S + 0.5R)",
                "category": "Strength",
                "factors": {D: 1.2, Ea: 1.0, U: 1.0, S: 1.6, R: 0.5},
            })

        lines = ["***--- LOAD COMBINATIONS (USACE EM 1110-2-2104 / EM 2502 / EM 2100 / ASCE 7) ---***", ""]
        combo_table = []

        for c in combos:
            # Filter out None-valued load cases from factors
            active_factors = {lc: f for lc, f in c["factors"].items() if lc is not None}
            lines.append(f"LOAD COMBINATION {c['id']}")
            lines.append(f"*** {c['name']} ({c['category']})")
            factor_parts = []
            for lc, f in active_factors.items():
                factor_parts.append(f"{lc} {f}")
            lines.append("  " + "  ".join(factor_parts))
            lines.append("")

            combo_table.append({
                "id": c["id"],
                "name": c["name"],
                "category": c["category"],
                "factors": {str(lc): f for lc, f in active_factors.items()},
            })

        return {
            "staad_text": "\n".join(lines),
            "combinations": combo_table,
            "count": len(combos),
        }

    # ------------------------------------------------------------------
    # FULL GENERATION
    # ------------------------------------------------------------------

    def generate_full_model(self, params):
        """
        Generate complete retaining wall model: geometry + supports + loads.
        Plate Mat support and load combinations are written directly into the
        .STD file (the OpenSTAAD COM API has no methods for these).

        params = {
            "geometry": { wallHeight, baseWidth, toeLength, meshSize, runLength, ... },
            "geotechnical": { bearingCap, ka, k0, soilUnitWt, frictionAngle, ... },
            "hydraulic": { diffHead, waveHeight, ... },
            "code": { ... },
            "support": { "type": "fixed"|"pinned"|"plate_mat", "direction": 2, "subgrade": 100 },
        }
        """
        geo_params = params["geometry"]
        geotech = params["geotechnical"]
        hydraulic = params["hydraulic"]
        support_config = params.get("support", {"type": "fixed"})
        sup_type = support_config.get("type", "fixed")

        # 1. Geometry (via OpenSTAAD)
        geo_result = self.generate_geometry(geo_params)

        # Store f'c for material definition in .STD file
        fc_psi = params.get("code", {}).get("fc", 4000.0)
        self._result["fc_psi"] = fc_psi

        # 2. Supports — written directly into .STD file (not via COM)
        dir_names = {1: "X", 2: "Y", 3: "Z"}
        if sup_type == "plate_mat":
            d = support_config.get("direction", 2)
            s = support_config.get("subgrade", 100.0)
            sup_result = {
                "supportType": f"Elastic Footing (Dir {dir_names.get(d, 'Y')}, Subgrade={s})",
                "nodeCount": len(self._result["base_map"]),
            }
        else:
            sup_result = {
                "supportType": sup_type.capitalize(),
                "nodeCount": len(self._result["base_map"]),
            }

        # 3. Load cases (via OpenSTAAD)
        # ── Core 7 load cases (always generated) ──
        pga = params.get("seismic", {}).get("pga")
        kh = (2.0 / 3.0) * pga if pga else 0.10

        loads = []
        loads.append(self.create_selfweight_load())                         # LC 1: D
        loads.append(self.create_hydrostatic_load(hydraulic, geotech))      # LC 2: Hs
        loads.append(self.create_earth_pressure_load(geotech))              # LC 3: E0
        loads.append(self.create_uplift_load(hydraulic, geotech))           # LC 4: U
        loads.append(self.create_active_pressure_load(geotech))             # LC 5: Ea
        loads.append(self.create_seismic_load_x(pga=pga))                   # LC 6: EQ_X
        loads.append(self.create_seismic_load_y(pga=pga))                   # LC 7: EQ_Y

        # 4. Build load case map for combinations
        lc_map = {
            "D":    loads[0].get("loadCase", 1),
            "Hs":   loads[1].get("loadCase", 2),
            "E0":   loads[2].get("loadCase", 3),
            "U":    loads[3].get("loadCase", 4),
            "Ea":   loads[4].get("loadCase", 5),
            "EQ_X": loads[5].get("loadCase", 6),
            "EQ_Y": loads[6].get("loadCase", 7),
        }

        # ── Optional load cases (generated based on input parameters) ──
        # LC 8: Surcharge on heel (existing)
        surcharge_psf = geotech.get("surchargeOnHeel", 0.0)
        if surcharge_psf > 0:
            lc8 = self.create_surcharge_on_heel(surcharge_psf / 1000.0)  # psf -> ksf
            loads.append(lc8)

        # LC 9: Silt pressure — EM 1110-2-2502 Sec. 3-3
        silt_depth = geotech.get("siltDepth", 0.0)
        if silt_depth > 0:
            lc9 = self.create_silt_pressure(geotech)
            loads.append(lc9)
            lc_map["Silt"] = lc9["loadCase"]

        # LC 10: Surcharge live load — EM 1110-2-2104 Table 2-5
        surcharge_live_psf = params.get("loads", {}).get("surchargeLive", 0.0)
        if surcharge_live_psf > 0:
            lc10 = self.create_surcharge_live_load(surcharge_live_psf)
            loads.append(lc10)
            lc_map["Q"] = lc10["loadCase"]

        # LC 11: Wave load — EM 1110-2-2502 Sec. 3-4
        wave_height = hydraulic.get("waveHeight", 0.0)
        if wave_height > 0:
            lc11 = self.create_wave_load(hydraulic)
            loads.append(lc11)
            lc_map["Wave"] = lc11["loadCase"]

        # LC 12: Hydrodynamic seismic — EM 1110-2-2100 Sec. 3-6
        if hydraulic.get("diffHead", 0) > 0 and kh > 0:
            lc12 = self.create_hydrodynamic_seismic(hydraulic, kh=kh)
            loads.append(lc12)
            lc_map["Hd"] = lc12["loadCase"]

        # LC 13: Mononobe-Okabe — EM 1110-2-2100 Sec. 3-6
        kv = kh / 2.0
        if kh > 0:
            lc13 = self.create_mononobe_okabe(geotech, kh=kh, kv=kv)
            loads.append(lc13)
            lc_map["MO"] = lc13["loadCase"]

        # LC 14: Debris/ice impact — EM 1110-2-2502 Sec. 3-5
        impact_force = params.get("loads", {}).get("debrisImpact", 0.0)
        if impact_force > 0:
            lc14 = self.create_debris_impact(impact_force)
            loads.append(lc14)
            lc_map["Im"] = lc14["loadCase"]

        # LC 15: Wind load — ASCE 7 Ch. 27-30
        wind_speed = params.get("loads", {}).get("windSpeed", 0.0)
        if wind_speed > 0:
            exposure = params.get("loads", {}).get("windExposure", "C")
            lc15 = self.create_wind_load(wind_speed, exposure)
            loads.append(lc15)
            lc_map["W"] = lc15["loadCase"]

        # LC 16: Temperature/shrinkage — ACI 350-20 Sec. 6.3
        delta_T = params.get("loads", {}).get("deltaT", 0.0)
        if delta_T > 0:
            lc16 = self.create_temperature_shrinkage(delta_T)
            loads.append(lc16)

        # LC 17: Snow load — ASCE 7 Ch. 7
        snow_pg = params.get("loads", {}).get("snowGround", 0.0)
        if snow_pg > 0:
            snow_params = {
                "pg": snow_pg,
                "Ce": params.get("loads", {}).get("snowCe", 1.0),
                "Ct": params.get("loads", {}).get("snowCt", 1.0),
                "Is": params.get("loads", {}).get("snowIs", 1.0),
            }
            lc_snow = self.create_snow_load(snow_params)
            loads.append(lc_snow)
            lc_map["S"] = lc_snow["loadCase"]

        # LC 18: Rain load — ASCE 7 Ch. 8
        rain_depth = params.get("loads", {}).get("rainDepth", 0.0)
        if rain_depth > 0:
            lc_rain = self.create_rain_load(rain_depth)
            loads.append(lc_rain)
            lc_map["R"] = lc_rain["loadCase"]

        # LC 19: Ice load — ASCE 7 Ch. 10
        ice_thick = params.get("loads", {}).get("iceThickness", 0.0)
        if ice_thick > 0:
            lc_ice = self.create_ice_load(ice_thick)
            loads.append(lc_ice)
            lc_map["Di"] = lc_ice["loadCase"]

        # LC 20: Passive earth pressure — EM 1110-2-2100 Sec. 3-5
        geotech_with_key = dict(geotech)
        geotech_with_key["keyDepth"] = geo_params.get("keyDepth", 0.0)
        lc17 = self.create_passive_earth_pressure(geotech_with_key)
        loads.append(lc17)

        # 5. Build load combination data (USACE EM 1110-2-2104 / 2502 / 2100)
        combos = self.generate_usace_combinations(lc_map)

        # 5. Write Supports + Combinations into the .STD file
        #    (Save → Close → modify file → Reopen in STAAD)
        file_result = self._write_to_std_file(support_config, combos)

        return {
            "geometry": {
                "totalNodes": geo_result["totalNodes"],
                "totalPlates": geo_result["totalPlates"],
                "basePlates": len(geo_result["base_plates"]),
                "stemPlates": len(geo_result["stem_plates"]),
                "groups": geo_result["groups"],
                "mesh": {
                    "nx": geo_result["nx"],
                    "ny": geo_result["ny"],
                    "nz": geo_result["nz"],
                    "dx": round(geo_result["dx"], 4),
                    "dy": round(geo_result["dy"], 4),
                    "dz": round(geo_result["dz"], 4),
                },
            },
            "supports": sup_result,
            "loads": loads,
            "combinations": combos,
            "file_write": file_result,
            "nodes": geo_result["nodes"],
            "elements": geo_result["elements"],
        }

    # ------------------------------------------------------------------
    # ANALYSIS
    # ------------------------------------------------------------------

    def run_analysis(self):
        """Run STAAD analysis and wait for completion."""
        if self._staad is None:
            self.connect()
        # AnalyzeEx(silent=1, hidden=0, waitTillComplete=1) — blocks until done
        ret = self._staad.AnalyzeEx(1, 0, 1)
        status = self._staad.GetAnalysisStatus()
        return status

    def get_load_combination_numbers(self):
        """Get actual load combination case numbers from STAAD."""
        if self._staad is None:
            self.connect()
        try:
            lcs = self._staad.Load.GetLoadCombinationCaseNumbers()
            return sorted(list(lcs))
        except Exception:
            return []

    def get_results(self, load_case=1):
        """Get support reactions and basic results."""
        if self._staad is None:
            self.connect()

        try:
            output = self._staad.Output
        except Exception:
            return {"error": "Cannot get output — run analysis first"}

        base_map = self._result["base_map"] if self._result else {}
        reactions = {}
        for (ix, iz), nid in base_map.items():
            try:
                r = output.GetSupportReactions(nid, load_case)
                reactions[nid] = {
                    "FX": round(r[0], 3), "FY": round(r[1], 3), "FZ": round(r[2], 3),
                    "MX": round(r[3], 3), "MY": round(r[4], 3), "MZ": round(r[5], 3),
                }
            except Exception:
                pass

        return {
            "loadCase": load_case,
            "reactions": reactions,
            "reactionCount": len(reactions),
        }

    # ------------------------------------------------------------------
    # PLATE STRESS EXTRACTION
    # ------------------------------------------------------------------

    def get_group_plates(self, group_name):
        """Get list of plate IDs belonging to a STAAD group."""
        if self._staad is None:
            self.connect()
        return self._staad.Geometry.GetGroupEntities(group_name)

    def select_group(self, group_name):
        """Select a plate group in STAAD."""
        if self._staad is None:
            self.connect()
        geo = self._staad.Geometry
        geo.ClearPlateSelection()
        plates = geo.GetGroupEntities(group_name)
        geo.SelectMultiplePlates(plates)
        return plates

    def _get_plate_stresses_direct(self, plate_no, load_case):
        """
        Direct COM call to GetAllPlateCenterStressesAndMoments with
        correct buffer size (8 values). The openstaadpy wrapper has a bug
        that allocates only 7 elements.
        """
        from openstaadpy.os_analytical.openStaadHelper import (
            make_safe_array_double, make_variant_vt_ref,
        )
        from comtypes import automation
        vt = make_safe_array_double(8)
        ref = make_variant_vt_ref(vt, automation.VT_ARRAY | automation.VT_R8)
        self._staad.Output._output.GetAllPlateCenterStressesAndMoments(
            plate_no, load_case, ref
        )
        return list(ref[0])

    def extract_plate_stresses(self, group_name, load_cases):
        """
        Select a group and extract plate center stresses & moments
        for all plates across load cases.

        Returns 8 values per plate: SQX, SQY, MX, MY, MXY, SX, SY, SXY
        """
        if self._staad is None:
            self.connect()

        # Select the group first
        plates = self.select_group(group_name)

        stress_keys = ["SQX", "SQY", "MX", "MY", "MXY", "SX", "SY", "SXY"]
        stresses = {}
        summary = {}

        for lc in load_cases:
            lc_vals = {k: [] for k in stress_keys}

            first_error = None
            for pid in plates:
                try:
                    r = self._get_plate_stresses_direct(pid, lc)
                    s = {k: round(r[i], 4) for i, k in enumerate(stress_keys)}
                    stresses.setdefault(pid, {})[lc] = s
                    for k in stress_keys:
                        lc_vals[k].append(s[k])
                except Exception as e:
                    if first_error is None:
                        first_error = f"Plate {pid}, LC {lc}: {e}"
                    zero = {k: 0.0 for k in stress_keys}
                    stresses.setdefault(pid, {})[lc] = zero

            summary[lc] = {}
            for k in stress_keys:
                vals = lc_vals[k]
                if vals:
                    summary[lc][f"Max {k}"] = round(max(vals), 4)
                    summary[lc][f"Min {k}"] = round(min(vals), 4)
                else:
                    summary[lc][f"Max {k}"] = 0.0
                    summary[lc][f"Min {k}"] = 0.0

        return {
            "group": group_name,
            "plates": plates,
            "load_cases": load_cases,
            "stress_keys": stress_keys,
            "stresses": stresses,
            "summary": summary,
            "first_error": first_error,
        }
