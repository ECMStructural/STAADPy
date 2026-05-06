"""
capture_plate_stress.py
Captures plate stress contour diagrams from a running STAAD.Pro instance
and saves them as JPG image files.

Stress Types captured: Mx, My, SQx, SQy
Contour Type: Normal Fill
View: Front view (best for wall structures)

Prerequisites:
  - STAAD.Pro must be running with a model loaded and analyzed
  - openstaadpy package installed

Usage:
  python app/capture_plate_stress.py
  python app/capture_plate_stress.py --load-case 8
  python app/capture_plate_stress.py --load-case 8 --output ./stress_images

Process:
  1. Connects to running STAAD.Pro via OpenSTAAD COM API
  2. Switches to post-processing mode, plate stress page
  3. Enables plate stress contour (Normal Fill)
  4. For each stress type (Mx, My, SQx, SQy):
     - Sets the stress type via COM or interactive prompt
     - Sets the load case and front view orientation
     - Exports the view as a JPG image
"""

import sys
import os
import time
import argparse

# --- COM Initialization ---------------------------------------------
import comtypes
comtypes.CoInitialize()

# Add parent directory so openstaadpy is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from openstaadpy import os_analytical


# --- Constants ------------------------------------------------------

# Stress types to capture (order matches STAAD.Pro dropdown)
STRESS_TYPES_ALL = {
    "SX": 0, "SY": 1, "SXY": 2,
    "MX": 3, "MY": 4, "MXY": 5,
    "SQX": 6, "SQY": 7,
    "VONMISES": 8,
}

# The 4 stress types we want for the report
TARGET_STRESS_TYPES = ["MX", "MY", "SQX", "SQY"]

# OpenSTAAD View diagram mode IDs (from osview.py SetDiagramMode docs)
DIAGRAM_PLATE_STRESS = 21

# Interface modes
MODE_POST_PROCESSING = 5  # SetInterfaceMode value for post-processing

# SetModeSectionPage parameters for Plate Stress page
SECTION_PLATE_RESULTS = 7   # Plate Results section
PAGE_PLATE_STRESS = 22      # Plate Stress sub-page

# Export format: 0=bmp, 1=jpg, 2=tga, 3=tif
EXPORT_JPG = 1
EXPORT_EXT = {0: ".bmp", 1: ".jpg", 2: ".tga", 3: ".tif"}


# --- STAAD Connection -----------------------------------------------

def connect_staad():
    """Connect to a running STAAD.Pro instance via OpenSTAAD COM API."""
    try:
        staad = os_analytical.connect()
    except Exception as e:
        print(f"ERROR: Cannot connect to STAAD.Pro -{e}")
        print("Make sure STAAD.Pro is running with a model open.")
        sys.exit(1)

    file_path = staad.GetSTAADFile(bFullPath=True)
    folder = staad.GetSTAADFileFolder()
    version = staad.GetApplicationVersion()

    print(f"Connected to STAAD.Pro {version}")
    print(f"  File  : {file_path}")
    print(f"  Folder: {folder}")

    # Verify analysis is complete
    status = staad.GetAnalysisStatus()
    print(f"  Analysis: {status['ReturnString']}")
    if status["ReturnValue"] not in (2, 3):
        print("WARNING: Analysis may not be complete. Stress results might be unavailable.")

    return staad, folder


# --- View Setup -----------------------------------------------------

def switch_to_plate_stress_page(staad):
    """Navigate STAAD.Pro to Post-Processing > Plate Results > Plate Stress."""
    print("\nSetting up plate stress view...")

    # 1. Switch to post-processing mode (only if not already there)
    #    GetInterfaceMode: 0=Pre-processing, 1=Post-processing
    #    SetInterfaceMode: 0=Pre-processing, 5=Post-processing
    #    IMPORTANT: calling SetInterfaceMode(5) when already in post-processing
    #    can hang/block, so only call it when in pre-processing mode.
    current_mode = staad.View.GetInterfaceMode()
    if current_mode != 1:
        staad.View.SetInterfaceMode(MODE_POST_PROCESSING)
        time.sleep(1.5)
        print("  [OK] Switched to post-processing mode")
    else:
        print("  [OK] Already in post-processing mode")

    # 2. Ensure the graphical structure view (Window 1) is active,
    #    not a results table window.
    staad.View.SetActiveWindow(1)
    time.sleep(0.5)
    print("  [OK] Graphical view active")

    # 3. Enable plate stress contour diagram
    staad.View.SetDiagramMode(DIAGRAM_PLATE_STRESS, True, True)
    time.sleep(0.5)
    print("  [OK] Plate stress contour enabled")


def set_load_case_active(staad, lc_no):
    """Set the active load case for the contour display."""
    staad.Load.SetLoadActive(lc_no)
    time.sleep(0.3)
    staad.View.RefreshView()
    time.sleep(0.3)


def set_front_view(staad):
    """Set front view -best orientation for retaining/flood wall models."""
    staad.View.ShowFront()
    time.sleep(0.5)


def export_view_to_image(staad, folder_path, file_name, fmt=EXPORT_JPG):
    """
    Export the current STAAD.Pro view as an image file.

    Returns the full file path on success, None on failure.
    """
    result = staad.View.ExportView(folder_path, file_name, fmt, True)
    ext = EXPORT_EXT.get(fmt, ".jpg")
    full_path = os.path.join(folder_path, file_name + ext)

    if result == 1:
        print(f"  [OK] Exported: {full_path}")
        return full_path
    else:
        error_map = {
            -1: "Generic Error",
            -100: "Invalid Argument (check folder exists)",
            -1003: "File already exists (overwrite=False)",
        }
        err_msg = error_map.get(result, f"Unknown error code {result}")
        print(f"  [FAIL] Export failed: {err_msg}")
        return None


# --- Stress Type Selection -------------------------------------------

def try_com_stress_type(staad, stress_type):
    """
    Attempt to set the plate stress type via undocumented COM methods.
    The OpenSTAAD Python wrapper does not expose a direct method for this,
    but the underlying COM interface might support it.

    Returns True if a COM method worked, False otherwise.
    """
    view_com = staad.View._view  # Raw COM view object
    code = STRESS_TYPES_ALL.get(stress_type, 3)

    # Try potential COM method names that STAAD.Pro might expose
    candidates = [
        ("SetPlateStressType", [code]),
        ("SetPlateStressMode", [code]),
        ("SetStressType", [code]),
        ("SetPlateResultOption", [code]),
        ("SetContourType", [code, 0]),
    ]
    for method_name, args in candidates:
        try:
            view_com._FlagAsMethod(method_name)
            getattr(view_com, method_name)(*args)
            time.sleep(0.3)
            staad.View.RefreshView()
            time.sleep(0.3)
            return True
        except (comtypes.COMError, AttributeError, Exception):
            continue

    return False


def discover_com_methods(staad):
    """
    Probe the View COM object for plate-stress-related methods.
    Tests potential method names to find what's available.
    """
    print("\n--- COM Method Discovery (View) ---")
    view_com = staad.View._view

    # 1. Try to load the STAAD type library for full method enumeration
    try:
        from comtypes.client import GetModule
        import winreg
        # Look for STAAD.Pro type library in registry
        key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"StaadPro.OpenSTAAD\CLSID")
        clsid = winreg.QueryValue(key, "")
        key.close()
        print(f"  STAAD CLSID: {clsid}")

        tlb_key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{clsid}\TypeLib")
        tlb_id = winreg.QueryValue(tlb_key, "")
        tlb_key.close()
        print(f"  TypeLib ID: {tlb_id}")
    except Exception as e:
        print(f"  Registry lookup: {e}")

    # 2. Probe specific method names on the View COM object
    print("\n  Probing potential plate stress methods on View COM:")
    candidates = [
        "SetPlateStressType", "SetPlateStressMode", "SetStressType",
        "SetResultType", "SetPlateResultType", "SetPlateResultOption",
        "SetContourType", "SetContourMode", "SetPlateContourType",
        "SetStressContourType", "SetPlateStressContour",
        "SetPlateStressOption", "SetPlateResultStressType",
        "SelectPlateStressType", "ChangePlateStressType",
        "SetDiagramOption", "SetDiagramType",
        "SetPlateStress", "SetResultStressType",
    ]
    for name in candidates:
        try:
            view_com._FlagAsMethod(name)
            # Try calling with a test value (MX=3)
            getattr(view_com, name)(3)
            print(f"    [FOUND] {name}(3) -- SUCCESS!")
            time.sleep(0.3)
        except comtypes.COMError as e:
            hr = e.args[0] if e.args else "?"
            # DISP_E_MEMBERNOTFOUND = -2147352573 = 0x80020003
            if isinstance(hr, int) and hr == -2147352573:
                print(f"    [    ] {name} -- not found")
            else:
                # Method exists but call failed (wrong args, etc.)
                print(f"    [MAYBE] {name} -- COM error: {hr}")
        except Exception as e:
            print(f"    [    ] {name} -- {type(e).__name__}: {e}")

    # 3. Also probe the Output COM object
    print("\n  Probing Output COM for plate stress methods:")
    out_com = staad.Output._output
    out_candidates = [
        "SetPlateStressType", "SetResultType",
        "GetPlateStressType", "GetResultType",
    ]
    for name in out_candidates:
        try:
            out_com._FlagAsMethod(name)
            getattr(out_com, name)(3)
            print(f"    [FOUND] {name}(3) -- SUCCESS!")
        except comtypes.COMError as e:
            hr = e.args[0] if e.args else "?"
            if isinstance(hr, int) and hr == -2147352573:
                print(f"    [    ] {name} -- not found")
            else:
                print(f"    [MAYBE] {name} -- COM error: {hr}")
        except Exception as e:
            print(f"    [    ] {name} -- {type(e).__name__}: {e}")


# --- Main Capture Logic ----------------------------------------------

def capture_stress_diagrams(staad, staad_folder, load_case_no,
                            output_folder=None, stress_types=None,
                            interactive=False, discover=False):
    """
    Capture plate stress contour diagrams from STAAD.Pro.

    Parameters
    ----------
    staad : OSRoot
        Connected OpenSTAAD object.
    staad_folder : str
        STAAD model working folder.
    load_case_no : int
        Load case number for contour display.
    output_folder : str, optional
        Where to save images. Defaults to <staad_folder>/stress_diagrams.
    stress_types : list of str, optional
        Which stress types to capture. Defaults to [MX, MY, SQX, SQY].
    interactive : bool
        If True, prompt user to change stress type manually in STAAD.
    discover : bool
        If True, enumerate COM methods before capturing.
    """
    if stress_types is None:
        stress_types = TARGET_STRESS_TYPES

    if output_folder is None:
        output_folder = os.path.join(staad_folder, "stress_diagrams")
    os.makedirs(output_folder, exist_ok=True)
    print(f"\nOutput folder: {output_folder}")

    # Optional: discover what COM methods exist
    if discover:
        discover_com_methods(staad)

    # Setup view
    switch_to_plate_stress_page(staad)
    set_load_case_active(staad, load_case_no)
    set_front_view(staad)

    # Try COM-based stress type selection with the first type
    com_works = try_com_stress_type(staad, stress_types[0])
    if com_works:
        print(f"\n  COM stress type selection works!")
    else:
        print(f"\n  COM stress type selection not available.")
        if not interactive:
            print("  Use --interactive flag to manually change stress types in STAAD.Pro.")
            interactive = True  # Auto-switch to interactive mode

    exported_files = []

    for stress_type in stress_types:
        print(f"\n{'='*50}")
        print(f"Capturing: {stress_type}  (Load Case {load_case_no})")
        print(f"{'='*50}")

        if com_works:
            # Automated: set stress type via COM
            try_com_stress_type(staad, stress_type)
        else:
            # Interactive: ask user to change in STAAD.Pro GUI
            print(f"\n  >> In STAAD.Pro, change the plate stress type to: {stress_type}")
            print(f"  >> Also set contour type to: Normal Fill")
            input(f"  >> Press ENTER here when ready to export...")

        # Ensure correct view and refresh
        set_front_view(staad)
        time.sleep(0.5)
        staad.View.RefreshView()
        time.sleep(0.5)

        # Export
        file_name = f"PlateStress_{stress_type}_LC{load_case_no}"
        path = export_view_to_image(staad, output_folder, file_name)
        if path:
            exported_files.append(path)

    # Summary
    print(f"\n{'='*50}")
    print(f"CAPTURE COMPLETE")
    print(f"{'='*50}")
    print(f"  Images exported: {len(exported_files)} / {len(stress_types)}")
    print(f"  Output folder  : {output_folder}")
    for f in exported_files:
        print(f"    - {os.path.basename(f)}")

    return exported_files


# --- CLI Entry Point -------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Capture plate stress contour diagrams from STAAD.Pro",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python app/capture_plate_stress.py --load-case 8
  python app/capture_plate_stress.py --load-case 8 --interactive
  python app/capture_plate_stress.py --load-case 8 --output ./images
  python app/capture_plate_stress.py --discover
        """,
    )
    parser.add_argument(
        "--load-case", type=int, default=8,
        help="Load case number for contour display (default: 8)",
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output folder (default: <STAAD folder>/stress_diagrams)",
    )
    parser.add_argument(
        "--stress-types", type=str, nargs="+",
        default=TARGET_STRESS_TYPES,
        choices=list(STRESS_TYPES_ALL.keys()),
        help="Stress types to capture (default: MX MY SQX SQY)",
    )
    parser.add_argument(
        "--interactive", action="store_true",
        help="Prompt user to manually change stress type in STAAD.Pro GUI",
    )
    parser.add_argument(
        "--discover", action="store_true",
        help="Enumerate available COM methods on the View object (diagnostic)",
    )
    args = parser.parse_args()

    # Connect
    staad, folder = connect_staad()

    # Discovery-only mode: enumerate COM methods and exit
    if args.discover:
        discover_com_methods(staad)
        print("\nDiscovery complete.")
        return 0

    # Capture
    exported = capture_stress_diagrams(
        staad=staad,
        staad_folder=folder,
        load_case_no=args.load_case,
        output_folder=args.output,
        stress_types=args.stress_types,
        interactive=args.interactive,
    )

    print("\nDone!")
    return 0 if exported else 1


if __name__ == "__main__":
    sys.exit(main())
