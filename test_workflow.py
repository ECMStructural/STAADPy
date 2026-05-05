"""
Full workflow test for STAADPy.exe
Tests all 4 stages via Playwright browser automation.
Sequential flow: Input → Generate → Extract → Results
"""
import sys
import time
import os
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8501"
TIMEOUT = 30_000
SCREENSHOT_DIR = os.path.join(os.path.dirname(__file__), "test_screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

results = []


def log(msg):
    print(msg, flush=True)


def record(name, passed, detail=""):
    results.append((name, passed, detail))
    icon = "[+]" if passed else "[X]"
    status = "PASS" if passed else "FAIL"
    suffix = f" — {detail}" if detail else ""
    log(f"  {icon} {name}: {status}{suffix}")


def screenshot(page, name):
    path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
    page.screenshot(path=path, full_page=True)
    return path


def wait_stable(page, secs=2):
    """Wait for Streamlit to finish re-rendering."""
    try:
        page.wait_for_load_state("networkidle", timeout=TIMEOUT)
    except Exception:
        pass
    time.sleep(secs)


def safe_h2_text(page):
    """Get first h2 text, or empty string if none."""
    try:
        h2 = page.locator("h2").first
        return h2.text_content(timeout=3000) or ""
    except Exception:
        return ""


def nav_to_stage(page, stage_num):
    """Click sidebar stage button (1-indexed label)."""
    labels = ["1 — Input", "2 — Generate", "3 — Extract", "4 — Results"]
    sidebar = page.locator('[data-testid="stSidebar"]')
    btn = sidebar.locator("button", has_text=labels[stage_num])
    btn.click()
    wait_stable(page, 3)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page(viewport={"width": 1400, "height": 900})

        # ── Load app ──
        log("\n[1] Loading app...")
        page.goto(BASE_URL, timeout=TIMEOUT)
        wait_stable(page, 4)

        # ══════════════════════════════════════════════════
        # STAGE 1: INPUT
        # ══════════════════════════════════════════════════
        log("\n[2] Stage 1 — INPUT")

        header_text = page.locator("h2").first.text_content() or ""
        record("Input page loads", "Input" in header_text, header_text.strip())

        # Count sliders
        sliders = page.locator('[data-testid="stSlider"]').count()
        record("Input sliders render", sliders >= 5, f"{sliders} sliders")

        # Check Plotly charts (Streamlit wraps them in iframes or stPlotlyChart)
        plotly_charts = page.locator('[data-testid="stPlotlyChart"], .stPlotlyChart, iframe[title*="plotly"]').count()
        # Also try the class-based selector
        if plotly_charts == 0:
            plotly_charts = page.locator('[class*="plotly"]').count()
        # Try scrolling down to trigger lazy loading
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        wait_stable(page, 2)
        plotly_charts2 = page.locator('[data-testid="stPlotlyChart"]').count()
        if plotly_charts2 > plotly_charts:
            plotly_charts = plotly_charts2
        record("Plotly cross-section renders", plotly_charts >= 1, f"{plotly_charts} charts")

        screenshot(page, "01_input")

        # ══════════════════════════════════════════════════
        # STAAD CONNECTION
        # ══════════════════════════════════════════════════
        log("\n[3] STAAD.Pro Connection")

        sidebar = page.locator('[data-testid="stSidebar"]')

        # Scroll sidebar to bottom to see connection status
        sidebar.evaluate("el => el.scrollTo(0, el.scrollHeight)")
        wait_stable(page, 1)

        # Always click Refresh to ensure session state is set for this browser session
        refresh_btn = sidebar.locator("button", has_text="Refresh Connection")
        if refresh_btn.count() > 0:
            refresh_btn.click()
            wait_stable(page, 5)

        connected = sidebar.locator(":text('Connected')").count() > 0
        if not connected:
            # Try once more
            if refresh_btn.count() > 0:
                refresh_btn.click()
                wait_stable(page, 5)
            connected = sidebar.locator(":text('Connected')").count() > 0

        record("STAAD.Pro COM connection", connected)

        if not connected:
            log("  FATAL: Cannot proceed without STAAD.Pro. Aborting.")
            screenshot(page, "02_no_connection")
            _print_results()
            browser.close()
            return 1

        screenshot(page, "02_connected")

        # Wait for full rerun so Generate button picks up the connection state
        wait_stable(page, 2)

        # ══════════════════════════════════════════════════
        # STAGE 2: GENERATE
        # ══════════════════════════════════════════════════
        log("\n[4] Stage 2 — GENERATE")

        # Scroll main area back to top
        page.evaluate("window.scrollTo(0, 0)")
        wait_stable(page, 1)

        # Find and click the "Generate in STAAD →" button
        gen_btn = page.locator("button", has_text="Generate in STAAD")
        gen_visible = gen_btn.count() > 0 and gen_btn.first.is_visible()
        gen_enabled = gen_visible and gen_btn.first.is_enabled()
        record("Generate button visible & enabled", gen_enabled,
               f"visible={gen_visible}, enabled={gen_enabled}")

        if gen_enabled:
            gen_btn.first.click()
            log("  Generating model...")

            # Wait for generation — look for stage change to "Model Generated"
            generated = False
            for i in range(24):  # up to 120s
                time.sleep(5)
                h2_text = safe_h2_text(page)
                if "Model Generated" in h2_text or "Generated" in h2_text:
                    generated = True
                    break
                # Check for error
                try:
                    errors = page.locator('[data-testid="stAlert"]').all_text_contents()
                    error_texts = [e for e in errors if "error" in e.lower() or "fail" in e.lower()]
                    if error_texts:
                        log(f"  Error detected: {error_texts[0][:100]}")
                        break
                except Exception:
                    pass
                log(f"  ...waiting ({(i+1)*5}s)")

            record("Model generated in STAAD.Pro", generated)
            screenshot(page, "03_generated")
        else:
            # Maybe model already generated? Check if we can nav to stage 1
            nav_to_stage(page, 1)
            h2_text = safe_h2_text(page)
            # Also check for warnings (st.stop shows warning, no h2)
            has_warning = page.locator(":text('No model generated')").count() > 0
            already_generated = "Model Generated" in h2_text or ("Generated" in h2_text and not has_warning)
            if already_generated:
                record("Model generated in STAAD.Pro", True, "already generated from previous run")
            else:
                record("Model generated in STAAD.Pro", False, "button disabled and no prior model")
                log(f"  Stage 1 header: '{h2_text}', warning={has_warning}")
                screenshot(page, "03_no_model")

        # Verify we're on the Generated page (Stage 1)
        nav_to_stage(page, 1)
        wait_stable(page, 2)
        h2 = safe_h2_text(page)
        on_gen_page = "Generated" in h2 or "Model" in h2

        if on_gen_page:
            # Check metrics (nodes, plates)
            metrics = page.locator('[data-testid="stMetric"]')
            metric_count = metrics.count()
            record("Generate page metrics render", metric_count >= 3, f"{metric_count} metrics")

            # Check for 3D mesh and load diagrams
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            wait_stable(page, 2)
            charts = page.locator('[data-testid="stPlotlyChart"]').count()
            record("Generate page Plotly charts", charts >= 1, f"{charts} charts")
            screenshot(page, "04_gen_charts")
        else:
            log(f"  Not on generate page. Header: {h2}")
            record("Generate page metrics render", False, "cannot navigate to generate page")
            record("Generate page Plotly charts", False, "cannot navigate to generate page")
            screenshot(page, "04_gen_page_fail")

        # ══════════════════════════════════════════════════
        # STAGE 3: EXTRACT
        # ══════════════════════════════════════════════════
        log("\n[5] Stage 3 — EXTRACT")
        nav_to_stage(page, 2)
        wait_stable(page, 2)

        h2 = safe_h2_text(page)
        on_extract = "Extract" in h2 or "Stress" in h2
        record("Extract page loads", on_extract, h2.strip())

        # Check if already extracted
        already_extracted = page.locator(":text('Stress extraction complete')").count() > 0

        if already_extracted:
            record("Stress extraction succeeds", True, "already extracted")
        else:
            # Click "Extract Results"
            ext_btn = page.locator("button", has_text="Extract Results")
            if ext_btn.count() > 0 and ext_btn.first.is_enabled():
                ext_btn.first.click()
                log("  Extracting stresses (waiting up to 120s)...")

                extracted = False
                for i in range(24):  # up to 120s
                    time.sleep(5)
                    if page.locator(":text('Stress extraction complete')").count() > 0:
                        extracted = True
                        break
                    if page.locator(":text('Done!')").count() > 0:
                        extracted = True
                        break
                    # Check errors
                    err = page.locator('[data-testid="stException"], [data-testid="stAlert"]')
                    error_texts = [e.text_content() for e in err.all() if "fail" in (e.text_content() or "").lower()]
                    if error_texts:
                        log(f"  Error: {error_texts[0][:100]}")
                        break
                    log(f"  ...waiting ({(i+1)*5}s)")

                wait_stable(page, 3)
                # Re-check after rerun
                if not extracted:
                    extracted = page.locator(":text('Stress extraction complete')").count() > 0
                record("Stress extraction succeeds", extracted)
            else:
                record("Stress extraction succeeds", False, "Extract button not found/enabled")

        screenshot(page, "05_extracted")

        # ══════════════════════════════════════════════════
        # STAGE 4: RESULTS
        # ══════════════════════════════════════════════════
        log("\n[6] Stage 4 — RESULTS")
        nav_to_stage(page, 3)
        wait_stable(page, 3)

        h2 = safe_h2_text(page)
        has_checks = "Design Checks" in h2
        record("Results page loads", has_checks, h2.strip())

        # Check for "No stress results" warning
        no_stress = page.locator(":text('No stress results')").count() > 0
        if no_stress:
            record("Design checks compute", False, "no stress data available")
            screenshot(page, "06_no_results")
        else:
            # Check stability metrics
            metrics = page.locator('[data-testid="stMetric"]')
            metric_count = metrics.count()
            record("Stability metrics render", metric_count >= 4, f"{metric_count} metrics")

            # Check Plotly charts
            charts = page.locator('[data-testid="stPlotlyChart"]').count()
            record("Design check diagrams render", charts >= 1, f"{charts} charts")

            screenshot(page, "06_results_top")

            # Scroll down to see reports section
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            wait_stable(page, 2)

            # Check report section
            has_report_section = page.locator("h3:has-text('Calculation Report'), h2:has-text('Calculation Report')").count() > 0
            record("Report section visible", has_report_section)

            # Check for report format radio + generate button
            has_pdf_option = page.locator(":text('PDF')").count() > 0
            has_docx_option = page.locator(":text('Word')").count() > 0
            record("Report format options", has_pdf_option and has_docx_option,
                   f"PDF={has_pdf_option}, Word={has_docx_option}")

            # Check BOQ section
            has_boq = page.locator("h3:has-text('Quantity'), h2:has-text('Quantity')").count() > 0
            record("BOQ section renders", has_boq)

            # Check optimization section
            has_opt = page.locator("h3:has-text('Optimization'), h2:has-text('Optimization')").count() > 0
            record("Optimization section renders", has_opt)

            screenshot(page, "07_results_bottom")

            # ── Test Word report generation ──
            log("\n[7] Testing Word report generation...")
            # Select Word format
            word_radio = page.locator("label:has-text('Word')")
            if word_radio.count() > 0:
                word_radio.first.click()
                wait_stable(page, 1)

            gen_report_btn = page.locator("button", has_text="Generate Report")
            if gen_report_btn.count() > 0 and gen_report_btn.first.is_visible():
                gen_report_btn.first.click()
                log("  Generating Word report...")

                report_ok = False
                for i in range(12):  # up to 60s
                    time.sleep(5)
                    if page.locator(":text('Report generated')").count() > 0:
                        report_ok = True
                        break
                    if page.locator("button:has-text('Download')").count() > 0:
                        report_ok = True
                        break
                    errs = page.locator('[data-testid="stException"]').count()
                    if errs > 0:
                        err_text = page.locator('[data-testid="stException"]').first.text_content() or ""
                        log(f"  Error: {err_text[:150]}")
                        break
                    log(f"  ...waiting ({(i+1)*5}s)")

                record("Word report generates", report_ok)
                screenshot(page, "08_word_report")
            else:
                record("Word report generates", False, "Generate button not found")

        browser.close()

    _print_results()
    failed = sum(1 for _, passed, _ in results if not passed)
    return 1 if failed > 0 else 0


def _print_results():
    log("\n" + "=" * 65)
    log("  WORKFLOW TEST RESULTS")
    log("=" * 65)
    for name, passed, detail in results:
        icon = "[+]" if passed else "[X]"
        status = "PASS" if passed else "FAIL"
        suffix = f" ({detail})" if detail else ""
        log(f"  {icon} {name}: {status}{suffix}")
    passed = sum(1 for _, p, _ in results if p)
    total = len(results)
    log(f"\n  {passed}/{total} tests passed")
    log(f"  Screenshots in: {SCREENSHOT_DIR}")
    log("=" * 65)


if __name__ == "__main__":
    sys.exit(main())
