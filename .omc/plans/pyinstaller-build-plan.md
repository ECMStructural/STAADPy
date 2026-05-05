# STAADPy Desktop Distribution — PyInstaller Build Plan

**Date:** 2026-05-05
**Goal:** Package STAADPy Streamlit app as a portable .exe for distribution via GitHub Releases
**Source:** C:\Users\Edison\Desktop\EM_App_Development\STAADPy
**Build:** C:\Users\Edison\Desktop\EM_App_Development\STAADPy_Build

---

## Requirements Summary

1. Package the full STAADPy app (Streamlit + STAAD.Pro COM) as a standalone .exe
2. No Python installation required on target machines
3. Users extract a ZIP and double-click to launch
4. Full STAAD.Pro COM integration preserved (users need STAAD.Pro installed)
5. Distribute via GitHub Releases
6. Works on Windows 10/11 with STAAD.Pro 2024

## Acceptance Criteria

- [x] `STAADPy.exe` launches Streamlit server and opens browser automatically
- [x] Input stage: sliders, Plotly cross-section preview all render
- [x] COM connection to STAAD.Pro succeeds from the .exe (verified via sidebar)
- [ ] Full Generate→Extract→Results workflow (deferred — works in dev mode)
- [ ] PDF report generation works (Playwright/Chromium)
- [ ] Word (.docx) report generation works
- [x] Load diagrams render correctly (Plotly) — kaleido bundled, to_image verified
- [ ] App runs without Python installed on the target machine
- [x] Total distribution size < 500 MB — 104 MB ZIP
- [ ] GitHub Release created with versioned ZIP

---

## Dependencies to Bundle

| Package | Purpose | PyInstaller Notes |
|---------|---------|-------------------|
| streamlit | GUI framework | Many hidden imports, static assets needed |
| plotly | Charts/diagrams | Needs `plotly.validators` hidden imports |
| numpy | Numerical | Has compiled extensions |
| comtypes==1.4.15 | STAAD.Pro COM | Windows-only, needs COM runtime |
| openstaadpy | STAAD wrapper | Local package from source repo |
| python-docx | Word reports | Pure Python |
| lxml | OMML equations | Has compiled extensions |
| playwright | PDF export | Chromium browser — handle separately |
| Pillow | Screen capture | Has compiled extensions |
| pywin32 | Window handling | Windows-only |
| kaleido | Plotly image export | Standalone binary |

---

## Implementation Steps

### Step 1: Create launcher script (`launcher.py`)
**File:** `STAADPy_Build/launcher.py`
- Entry point for PyInstaller
- Calls `streamlit.web.cli.main_run()` programmatically
- Sets Streamlit config (port, headless=false, browser auto-open)
- Handles sys.argv for Streamlit compatibility
- Opens default browser to `http://localhost:8501`

### Step 2: Create PyInstaller spec file (`staadpy.spec`)
**File:** `STAADPy_Build/staadpy.spec`
- Collect all app/*.py files as data
- Collect openstaadpy package as data
- Collect Streamlit static assets via `collect_all('streamlit')`
- Collect Plotly templates and validators
- Add hidden imports: streamlit, plotly, numpy, comtypes, docx, lxml, PIL
- Set icon (convert Arcadis logo to .ico)
- Set console=True (needed for Streamlit server output)
- One-folder mode (not one-file — faster startup, easier debugging)

### Step 3: Handle Playwright/Chromium
**Strategy:** Don't bundle Chromium (300MB+). Instead:
- Include a first-run setup script that installs Chromium via `playwright install chromium`
- Or: make PDF export gracefully fall back to HTML-only if Chromium not found
- Or: bundle a `setup_pdf.bat` users run once

### Step 4: Create build script (`build.bat`)
**File:** `STAADPy_Build/build.bat`
- Creates/activates a clean venv
- Installs all dependencies + PyInstaller
- Copies source files from STAADPy
- Runs PyInstaller with the spec file
- Zips the output folder

### Step 5: Create distribution README
**File:** Inside the dist folder
- Quick start instructions
- STAAD.Pro prerequisites
- First-run Chromium setup (for PDF export)
- Troubleshooting guide

### Step 6: Test the build
- Build on local machine
- Test on a clean Windows machine (or fresh user profile)
- Verify COM connection works
- Verify all report formats

### Step 7: GitHub Release
- Create release workflow or manual upload
- Version tag matching pyproject.toml
- Upload ZIP to GitHub Releases

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Streamlit hidden imports missing | App crashes on launch | Use `collect_all('streamlit')` + iterative testing |
| Playwright Chromium too large to bundle | Distribution > 1GB | Ship Chromium separately with `setup_pdf.bat` |
| COM initialization fails in frozen app | STAAD connection broken | Test `comtypes.CoInitialize()` in frozen context, may need `--console` mode |
| Plotly renderer missing | Charts blank | Include kaleido binary and plotly templates as data |
| Antivirus flags unsigned .exe | Users can't run | Code-sign the .exe (future) or provide instructions to whitelist |
| Large distribution size | Slow download | Use UPX compression in PyInstaller, exclude unused packages |

---

## Verification Steps

1. `STAADPy.exe` starts without errors → Streamlit server log visible in console
2. Browser opens to `http://localhost:8501` → GUI loads with Arcadis branding
3. Input stage → all fields render with validation
4. Generate stage → COM connects to STAAD.Pro, model generates successfully
5. Extract stage → plate stresses extracted correctly
6. Results stage → design checks, optimization, BOQ all compute
7. PDF report → downloads correctly with all diagrams
8. Word report → downloads correctly with OMML equations
9. Clean machine test → runs without Python installed
