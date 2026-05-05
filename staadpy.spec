# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for STAADPy — Streamlit + STAAD.Pro COM app.
Build with: pyinstaller staadpy.spec
"""

import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

block_cipher = None

# ---------- Paths ----------
# SPECPATH is the directory containing this .spec file
SPEC_DIR = SPECPATH
SOURCE_DIR = os.path.join(os.path.dirname(SPEC_DIR), 'STAADPy')

# ---------- Collect package data ----------
# Streamlit (static assets, JS, HTML templates)
st_datas, st_binaries, st_hidden = collect_all('streamlit')
# Plotly (templates, validators)
pl_datas, pl_binaries, pl_hidden = collect_all('plotly')
# Kaleido — excluded from PyInstaller analysis (crashes due to module-level argparse).
# Kaleido package files are copied into dist AFTER the build via build.bat.
ka_datas = []
ka_binaries = []
ka_hidden = []

# ---------- App source files ----------
app_datas = [
    # App Python modules — copied into app/ in dist
    (os.path.join(SOURCE_DIR, 'app', '*.py'), 'app'),
    # Assets (logo)
    (os.path.join(SOURCE_DIR, 'app', 'assets'), os.path.join('app', 'assets')),
]

# openstaadpy — collect from the build venv's site-packages
ospy_datas, ospy_binaries, ospy_hidden = collect_all('openstaadpy')

# ---------- All data files ----------
all_datas = st_datas + pl_datas + ka_datas + ospy_datas + app_datas
all_binaries = st_binaries + pl_binaries + ka_binaries + ospy_binaries

# ---------- Hidden imports ----------
all_hidden = (
    st_hidden + pl_hidden + ka_hidden + ospy_hidden +
    collect_submodules('comtypes') +
    collect_submodules('docx') +
    collect_submodules('lxml') +
    collect_submodules('PIL') +
    collect_submodules('numpy') +
    [
        'streamlit.web.cli',
        'streamlit.web.bootstrap',
        'streamlit.runtime',
        'streamlit.runtime.scriptrunner',
        'comtypes.client',
        'comtypes.stream',
        'comtypes.automation',
        'win32gui',
        'win32con',
        'win32api',
        'pywintypes',
        'pythoncom',
    ]
)

# ---------- Analysis ----------
a = Analysis(
    [os.path.join(SPEC_DIR, 'launcher.py')],
    pathex=[
        SPEC_DIR,
        os.path.join(SOURCE_DIR, 'app'),
        SOURCE_DIR,
    ],
    binaries=all_binaries,
    datas=all_datas,
    hiddenimports=all_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter', '_tkinter',
        'matplotlib',
        'scipy',
        'IPython',
        'jupyter',
        'pytest',
        'kaleido',
        'kaleido.mocker',
        'choreographer',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='STAADPy',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,   # Console window needed for Streamlit server log
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='STAADPy',
)
