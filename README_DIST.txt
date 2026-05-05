============================================
  STAADPy — Retaining Wall Generator
  Portable Desktop Application
============================================

QUICK START
-----------
1. Extract this folder to any location on your PC
2. Double-click STAADPy.exe
3. Your browser will open to http://localhost:8501
4. Close the console window to stop the app

PREREQUISITES
-------------
- Windows 10 or 11
- STAAD.Pro 2024 (must be installed for model generation)
  The app connects to STAAD.Pro via COM automation.

PDF EXPORT (first time only)
----------------------------
To enable PDF report export, run setup_pdf.bat once.
This downloads the Chromium browser (~150 MB) needed
for rendering PDFs. Word (.docx) reports work without this.

WORKFLOW
--------
Stage 1 — INPUT:    Enter wall geometry, loads, and design parameters
Stage 2 — GENERATE: Connect to STAAD.Pro and create the FEA model
Stage 3 — EXTRACT:  Run analysis and extract plate stresses
Stage 4 — RESULTS:  Design checks, optimization, BOQ, and reports

TROUBLESHOOTING
---------------
- "STAAD.Pro not found": Make sure STAAD.Pro is installed and running
- App won't start: Check that port 8501 is not in use by another app
- PDF export fails: Run setup_pdf.bat first
- Antivirus blocks .exe: Add the STAADPy folder to your antivirus exclusions

DESIGN STANDARDS
----------------
- USACE EM 1110-2-2104 (load combinations)
- ASCE 7 (load definitions and seismic)
- ACI 350-20 (concrete design for liquid-retaining structures)

VERSION
-------
v1.0.0

Copyright (c) 2026 — Arcadis
