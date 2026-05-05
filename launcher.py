"""
STAADPy Desktop Launcher
Starts the Streamlit app and opens the browser.
This is the PyInstaller entry point.
"""

import sys
import os
import threading
import webbrowser
import time


def get_base_dir():
    """Get the base directory where data files live."""
    if getattr(sys, 'frozen', False):
        # PyInstaller 6.x one-folder mode: data files are in _internal/
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def setup_paths():
    """Add app and project root to sys.path so imports work."""
    base = get_base_dir()
    app_dir = os.path.join(base, 'app')
    # Project root for openstaadpy
    sys.path.insert(0, base)
    # App dir for generator, design_checks, etc.
    sys.path.insert(0, app_dir)
    return base, app_dir


def open_browser(port=8501, delay=3):
    """Open the browser after a short delay to let the server start."""
    time.sleep(delay)
    webbrowser.open(f'http://localhost:{port}')


def main():
    base_dir, app_dir = setup_paths()

    # Initialize COM for STAAD.Pro
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:
        pass  # COM will be initialized when needed

    # Set CWD to base_dir so relative paths in the app (e.g. "app/assets/logo.png") resolve
    os.chdir(base_dir)

    # Streamlit script path
    script = os.path.join(app_dir, 'streamlit_app.py')
    if not os.path.isfile(script):
        print(f"ERROR: Cannot find {script}")
        input("Press Enter to exit...")
        sys.exit(1)

    port = 8501

    # Open browser in background thread
    t = threading.Thread(target=open_browser, args=(port,), daemon=True)
    t.start()

    print("=" * 50)
    print("  STAADPy — Retaining Wall Generator")
    print("  Starting on http://localhost:8501")
    print("  Close this window to stop the server.")
    print("=" * 50)

    # Launch Streamlit programmatically
    from streamlit.web import cli as stcli

    sys.argv = [
        'streamlit', 'run', script,
        '--server.port', str(port),
        '--server.headless', 'false',
        '--browser.gatherUsageStats', 'false',
        '--server.fileWatcherType', 'none',
        '--global.developmentMode', 'false',
    ]

    try:
        stcli.main()
    except SystemExit:
        pass
    except Exception as e:
        print(f"\nERROR: {e}")
        input("Press Enter to exit...")


if __name__ == '__main__':
    main()
