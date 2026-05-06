"""
capture_structure_views.py
Captures structure views from a running STAAD.Pro instance and saves them
as image files using the OpenSTAADPy API.

Views captured:
  1. Whole Structure (isometric) - filled plates
  2. Whole Structure (front)     - filled plates
  3. Rendering approximation     - perspective + filled plates, isometric

Prerequisites:
  - STAAD.Pro must be running with a model loaded
  - openstaadpy package installed (pip install openstaadpy)
  - Pillow, pywin32 installed

Usage:
  python app/capture_structure_views.py
  python app/capture_structure_views.py --output C:\\path\\to\\folder
  python app/capture_structure_views.py --views structure_isometric rendering_isometric

OpenSTAADPy API Methods Used (from osview.py reference):
  - OpenView(name, windowOptions)        : Opens a saved/built-in view
  - SetInterfaceMode(mode)               : Switch interface mode (0=preprocessing)
  - SetActiveWindow(id)                   : Set active graphic window (IDs start at 1)
  - ShowIsometric() / ShowFront()        : View orientation (auto-refresh + zoom)
  - SetDiagramMode(id, show, refresh)    : Controls display overlays
      ID 13 = Perspective, ID 15 = Fill Plates & Solids
  - ZoomExtentsMainView()                : Zoom to fit
  - ExportView(folder, name, fmt, overwrite) : Saves view to image file
      fmt: 0=bmp, 1=jpg, 2=tga, 3=tif
  - CopyPicture()                        : Copies view to clipboard (returns xDim, yDim)
  - RefreshView()                        : Forces view redraw
  - ShowApplication()                    : Brings STAAD.Pro to foreground (OSRoot method)
  - GetMainWindowHandle()                : Returns the main window handle (OSRoot method)
"""

import sys
import os
import time
import argparse
import ctypes

# --- COM Initialization -------------------------------------------------
import comtypes
comtypes.CoInitialize()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from openstaadpy import os_analytical

import win32gui
import win32con
from PIL import ImageGrab


# --- Constants ----------------------------------------------------------

DEFAULT_OUTPUT = r"C:\Users\Edison\Desktop\EM_App_Development\STAADPy"

# SetDiagramMode IDs (from OSView.SetDiagramMode documentation)
DIAGRAM_LOAD = 0
DIAGRAM_DISPLACEMENT = 1
DIAGRAM_SHRINK = 12
DIAGRAM_PERSPECTIVE = 13
DIAGRAM_HIDE_STRUCTURE = 14
DIAGRAM_FILL_PLATES = 15
DIAGRAM_HIDE_PLATES = 16
DIAGRAM_PLATE_STRESS = 21

# ExportView format codes
EXPORT_BMP = 0
EXPORT_JPG = 1

# View configurations
VIEW_CONFIGS = {
    "structure_isometric": {
        "description": "Whole Structure - Isometric View",
        "orientation": "isometric",
        "diagrams_on": [DIAGRAM_FILL_PLATES],
    },
    "structure_front": {
        "description": "Whole Structure - Front View",
        "orientation": "front",
        "diagrams_on": [DIAGRAM_FILL_PLATES],
    },
    "rendering_isometric": {
        "description": "Rendered View - Isometric (Perspective + Fill Plates)",
        "orientation": "isometric",
        "diagrams_on": [DIAGRAM_PERSPECTIVE, DIAGRAM_FILL_PLATES],
    },
}


# --- STAAD Connection ---------------------------------------------------

def connect_staad():
    """Connect to a running STAAD.Pro instance via OpenSTAAD COM API."""
    try:
        staad = os_analytical.connect()
    except Exception as e:
        print(f"ERROR: Cannot connect to STAAD.Pro - {e}")
        print("Make sure STAAD.Pro is running with a model open.")
        sys.exit(1)

    file_path = staad.GetSTAADFile(bFullPath=True)
    version = staad.GetApplicationVersion()
    print(f"Connected to STAAD.Pro {version}")
    print(f"  File: {file_path}")
    return staad


# --- Window Management --------------------------------------------------

def bring_staad_to_foreground(staad):
    """
    Bring STAAD.Pro window to foreground using the official API method,
    then force a Windows-level repaint.

    STAAD's OpenGL viewport only renders when the window is physically
    visible. Both ExportView and CopyPicture read from this buffer.
    """
    # Use official COM API to bring to foreground
    staad.ShowApplication()
    time.sleep(0.5)

    # Get the actual window handle from COM API
    hwnd = staad.GetMainWindowHandle()
    if not hwnd:
        print("  [WARN] GetMainWindowHandle returned 0")
        return

    # Maximize the window to ensure full viewport
    win32gui.ShowWindow(hwnd, win32con.SW_SHOWMAXIMIZED)
    time.sleep(0.5)

    # Force foreground
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(ctypes.c_ulong(-1))
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass

    # Force a repaint cycle for the OpenGL viewport
    try:
        ctypes.windll.user32.InvalidateRect(hwnd, None, True)
        ctypes.windll.user32.UpdateWindow(hwnd)
    except Exception:
        pass

    time.sleep(2.0)
    print("  [OK] STAAD.Pro brought to foreground")


def minimize_console():
    """Minimize our console window so it doesn't cover STAAD."""
    console_hwnd = ctypes.windll.kernel32.GetConsoleWindow()
    if console_hwnd:
        win32gui.ShowWindow(console_hwnd, win32con.SW_MINIMIZE)
        time.sleep(0.3)


def restore_console():
    """Restore our console window after captures are done."""
    console_hwnd = ctypes.windll.kernel32.GetConsoleWindow()
    if console_hwnd:
        win32gui.ShowWindow(console_hwnd, win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(console_hwnd)
        except Exception:
            pass


# --- Diagram Helpers ----------------------------------------------------

def clear_diagrams(staad):
    """Turn off common diagram overlays for a clean starting point.

    Note: OSView.SetDiagramMode wrapper already calls RefreshView +
    ZoomExtentsMainView after each call, so we use the raw COM object
    to avoid repeated refreshes. We refresh once at the end.
    """
    raw_view = staad.View._view
    for did in [DIAGRAM_LOAD, DIAGRAM_DISPLACEMENT, DIAGRAM_SHRINK,
                DIAGRAM_PERSPECTIVE, DIAGRAM_HIDE_STRUCTURE,
                DIAGRAM_FILL_PLATES, DIAGRAM_HIDE_PLATES, DIAGRAM_PLATE_STRESS]:
        try:
            raw_view.SetDiagramMode(did, False, False)
        except Exception:
            pass
    # Single refresh at the end
    staad.View.RefreshView()
    time.sleep(0.3)


# --- Image Capture Methods ----------------------------------------------

def capture_via_export_view(staad, output_folder, file_name):
    """
    ExportView() saves the active view directly to a file.

    Per documentation:
      ExportView(FileLocation, FileName, FileFormat, Overwrite)
      FileFormat: 0=bmp, 1=jpg, 2=tga, 3=tif
      Returns: 1=success, -1=error, -100=invalid arg, -1003=file exists
    """
    result = staad.View.ExportView(output_folder, file_name, EXPORT_JPG, True)

    if result == 1:
        full_path = os.path.join(output_folder, file_name + ".jpg")
        if os.path.exists(full_path) and os.path.getsize(full_path) > 1000:
            print(f"  [OK] ExportView saved: {full_path}")
            return full_path
        else:
            print(f"  [WARN] ExportView file missing or too small")
            return None
    else:
        error_map = {-1: "Generic Error", -100: "Invalid Argument", -1003: "File exists"}
        msg = error_map.get(result, f"Unknown ({result})")
        print(f"  [WARN] ExportView returned {msg}")
        return None


def capture_via_copy_picture(staad, file_path):
    """
    CopyPicture() copies the active view to the clipboard.
    Per documentation: works with Structure View, Graphs, 3D Rendered view.
    Returns tuple (xDim, yDim) in pixels.
    """
    try:
        dims = staad.View.CopyPicture()
        print(f"  [OK] CopyPicture: {dims[0]}x{dims[1]} px")
    except Exception as e:
        print(f"  [FAIL] CopyPicture failed: {e}")
        return None

    time.sleep(0.5)

    try:
        img = ImageGrab.grabclipboard()
    except Exception as e:
        print(f"  [FAIL] Clipboard grab failed: {e}")
        return None

    if img is None:
        print("  [FAIL] No image in clipboard after CopyPicture")
        return None

    # Check if image is mostly blank (white)
    if is_image_blank(img):
        print("  [WARN] CopyPicture produced blank/white image")
        return None

    try:
        img.save(file_path)
        print(f"  [OK] Saved via clipboard: {file_path}")
        return file_path
    except Exception as e:
        print(f"  [FAIL] Save failed: {e}")
        return None


def capture_via_screenshot(staad, file_path):
    """
    Last-resort: screenshot the STAAD.Pro window directly from screen.
    Uses GetMainWindowHandle() from the COM API for a reliable handle.
    """
    hwnd = staad.GetMainWindowHandle()
    if not hwnd:
        print("  [FAIL] No STAAD window handle for screenshot")
        return None

    try:
        rect = win32gui.GetWindowRect(hwnd)
        left, top, right, bottom = rect
        # Crop to remove window chrome
        title_bar_h = 32
        border = 8
        bbox = (left + border, top + title_bar_h, right - border, bottom - border)

        img = ImageGrab.grab(bbox=bbox)

        if is_image_blank(img):
            print("  [WARN] Screenshot is blank — STAAD may not be rendering")
            img.save(file_path)
            print(f"  [DEBUG] Saved blank screenshot: {file_path}")
            return file_path

        img.save(file_path)
        print(f"  [OK] Saved via screenshot: {file_path}")
        return file_path
    except Exception as e:
        print(f"  [FAIL] Screenshot failed: {e}")
        return None


def is_image_blank(img, threshold=0.98):
    """Check if image is mostly white/blank (>threshold white pixels)."""
    import numpy as np
    arr = np.array(img.convert("L"))
    white_pixels = (arr > 250).sum()
    total_pixels = arr.size
    return (white_pixels / total_pixels) > threshold


def capture_view(staad, output_folder, view_name):
    """
    Capture the current view using three methods in priority order:
      1. ExportView() — direct file save (STAAD internal)
      2. CopyPicture() + clipboard — clipboard grab
      3. Screenshot — screen pixel capture

    Before each attempt, re-bring STAAD to foreground and refresh.
    """
    # Ensure STAAD is in foreground and rendered
    bring_staad_to_foreground(staad)
    staad.View.RefreshView()
    time.sleep(2.0)

    # Method 1: ExportView
    print("  [INFO] Trying ExportView...")
    path = capture_via_export_view(staad, output_folder, f"View_{view_name}")
    if path:
        return path

    # Method 2: CopyPicture + clipboard
    print("  [INFO] Trying CopyPicture + clipboard...")
    png_path = os.path.join(output_folder, f"View_{view_name}.png")
    path = capture_via_copy_picture(staad, png_path)
    if path:
        return path

    # Method 3: Direct screenshot
    print("  [INFO] Trying direct screenshot...")
    path = capture_via_screenshot(staad, png_path)
    if path:
        return path

    print("  [FAIL] All capture methods failed")
    return None


# --- Main Capture Logic -------------------------------------------------

def capture_structure_views(staad, output_folder=None, views=None):
    """Capture structure views from STAAD.Pro."""
    if output_folder is None:
        output_folder = DEFAULT_OUTPUT
    os.makedirs(output_folder, exist_ok=True)
    print(f"\nOutput folder: {output_folder}")

    if views is None:
        views = list(VIEW_CONFIGS.keys())

    # Minimize console, bring STAAD to foreground
    print("\nPreparing STAAD.Pro...")
    minimize_console()
    bring_staad_to_foreground(staad)

    # Ensure pre-processing mode
    current_mode = staad.View.GetInterfaceMode()
    if current_mode != 0:
        staad.View.SetInterfaceMode(0)
        time.sleep(1.0)
        print("  [OK] Switched to pre-processing mode")
    else:
        print("  [OK] Already in pre-processing mode")

    # Open the "Whole Structure" built-in view
    # Per docs: returns 1=success, 2=name not found
    print("  Opening 'Whole Structure' view...")
    result = staad.View.OpenView("Whole Structure", True)
    if result == 1:
        print("  [OK] Whole Structure view opened")
    else:
        print(f"  [WARN] OpenView returned {result}")
    time.sleep(1.0)

    # Ensure graphical window is active (IDs start from 1)
    staad.View.SetActiveWindow(1)
    time.sleep(0.5)

    # Show all members/plates
    staad.View.ShowAllMembers()
    time.sleep(0.3)

    exported_files = []

    for view_name in views:
        config = VIEW_CONFIGS.get(view_name)
        if config is None:
            print(f"\n  [SKIP] Unknown view: {view_name}")
            continue

        print(f"\n{'='*55}")
        print(f"  Capturing: {config['description']}")
        print(f"{'='*55}")

        # Re-open "Whole Structure" to reset state
        staad.View.OpenView("Whole Structure", True)
        time.sleep(1.0)

        # Clear all diagram overlays
        clear_diagrams(staad)

        # Apply diagram modes for this view
        for diag_id in config.get("diagrams_on", []):
            staad.View.SetDiagramMode(diag_id, True, True)
            time.sleep(0.3)

        # Set orientation — wrapper methods already refresh + zoom
        orientation = config["orientation"]
        if orientation == "front":
            staad.View.ShowFront()
        else:
            staad.View.ShowIsometric()
        time.sleep(1.0)

        # Extra zoom to fit
        staad.View.ZoomExtentsMainView()
        time.sleep(0.5)

        # Capture
        path = capture_view(staad, output_folder, view_name)
        if path:
            exported_files.append(path)

    # Cleanup: restore default view and console
    staad.View.OpenView("Whole Structure", True)
    time.sleep(0.5)
    staad.View.ShowIsometric()
    restore_console()

    # Summary
    print(f"\n{'='*55}")
    print(f"  CAPTURE COMPLETE")
    print(f"{'='*55}")
    print(f"  Images exported: {len(exported_files)} / {len(views)}")
    print(f"  Output folder  : {output_folder}")
    for f in exported_files:
        print(f"    - {os.path.basename(f)}")

    return exported_files


# --- CLI Entry Point ----------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Capture structure views from STAAD.Pro via OpenSTAADPy API",
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help=f"Output folder (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--views", type=str, nargs="+",
        default=None,
        choices=list(VIEW_CONFIGS.keys()),
        help="Views to capture (default: all)",
    )
    args = parser.parse_args()

    staad = connect_staad()

    output_folder = args.output or DEFAULT_OUTPUT
    os.makedirs(output_folder, exist_ok=True)

    exported = capture_structure_views(
        staad=staad,
        output_folder=output_folder,
        views=args.views,
    )

    print("\nDone!")
    return 0 if exported else 1


if __name__ == "__main__":
    sys.exit(main())
