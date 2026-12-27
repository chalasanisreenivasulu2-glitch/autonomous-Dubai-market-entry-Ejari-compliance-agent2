"""
record_live_demo.py
Automates a clean, glitch-free screen recording of the live SettleDXB
Streamlit application using Playwright.

Usage:
    # Option A: Record a locally running app (default http://localhost:8501)
    python record_live_demo.py

    # Option B: Record your deployed Streamlit Community Cloud URL
    $env:SETTLEDXB_URL="https://settledxb-demo.streamlit.app"
    python record_live_demo.py

Output:
    video_build/raw_app_demo.webm (1280x720 full-width capture)
"""

import os
import shutil
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
APP_URL = os.getenv("SETTLEDXB_URL", "http://localhost:8501").strip()
OUTPUT_DIR = Path("video_build")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
FINAL_VIDEO_PATH = OUTPUT_DIR / "raw_app_demo.webm"

# Optional synthetic PDF paths if your app requires manual file upload
SAMPLE_DET_PDF = Path("data/synthetic_cases/det_trade_name_certificate.pdf")
SAMPLE_LEASE_PDF = Path("data/synthetic_cases/draft_business_bay_lease.pdf")

VIEWPORT = {"width": 1280, "height": 720}


def get_search_contexts(page):
    """Return the main page plus all iframes (Streamlit Cloud embeds apps in an iframe)."""
    return [page] + list(page.frames)


def scroll_streamlit_to_bottom(page) -> None:
    """Scrolls Streamlit's actual scrollable containers (not just window)."""
    js = """
    () => {
        window.scrollTo(0, document.body.scrollHeight);
        for (const sel of ['[data-testid="stAppViewContainer"]', 'section.main', '.main']) {
            const el = document.querySelector(sel);
            if (el) el.scrollTop = el.scrollHeight;
        }
    }
    """
    for ctx in get_search_contexts(page):
        try:
            ctx.evaluate(js)
        except Exception:
            pass


def safe_click_button(page, label_substring: str, timeout_ms: int = 15000) -> bool:
    """Safely locate and click a Streamlit button across the page and all iframes."""
    deadline = time.time() + (timeout_ms / 1000.0)
    while time.time() < deadline:
        for ctx in get_search_contexts(page):
            try:
                btn = ctx.get_by_role("button").filter(has_text=label_substring).first
                if btn.count() > 0:
                    btn.scroll_into_view_if_needed()
                    time.sleep(0.3)
                    if btn.is_visible():
                        btn.click(force=True)
                        print(f"[OK] Clicked button: '{label_substring}'")
                        return True
            except Exception:
                pass
        time.sleep(0.5)
    print(f"[WARN] Button '{label_substring}' not found within {timeout_ms}ms.")
    return False


def wait_and_click_download(page, timeout_s: int = 150) -> bool:
    """
    Event-driven loop: scrolls Streamlit's internal container every 2s, clicks
    the download button the exact second it appears, and saves the PDF to
    video_build/downloaded_certificate.pdf.
    """
    start = time.time()
    deadline = start + timeout_s
    last_scroll = 0.0
    last_log = 0.0

    selectors = (
        '[data-testid="stDownloadButton"] button',
        '[data-testid="stDownloadButton"] a',
        'a[download]',
    )
    text_labels = ("Download Redlined", "Ejari Certificate", "Download PDF", "Download")

    while time.time() < deadline:
        elapsed = time.time() - start

        # Scroll Streamlit's internal container every 2 seconds
        if time.time() - last_scroll >= 2.0:
            scroll_streamlit_to_bottom(page)
            last_scroll = time.time()

        # Log progress every 10 seconds so you know it's actively waiting
        if time.time() - last_log >= 10.0:
            print(f"[WAIT] Waiting for download button... ({int(elapsed)}s / {timeout_s}s)")
            last_log = time.time()

        for ctx in get_search_contexts(page):
            # 1. Official Streamlit st.download_button selectors
            for selector in selectors:
                try:
                    el = ctx.locator(selector).first
                    if el.count() > 0:
                        el.scroll_into_view_if_needed()
                        time.sleep(1.5)  # Brief pause so judges see the button
                        try:
                            with page.expect_download(timeout=20000) as dl_info:
                                el.click(force=True)
                            download = dl_info.value
                            dest = OUTPUT_DIR / "downloaded_certificate.pdf"
                            download.save_as(str(dest))
                            print(f"[OK] Saved PDF ({download.suggested_filename}) -> {dest}")
                        except Exception:
                            # Fallback if download event wasn't emitted
                            el.click(force=True)
                            print(f"[OK] Clicked download button at +{elapsed:.1f}s via '{selector}'")
                        return True
                except Exception:
                    pass

            # 2. Fallback text matching
            for label in text_labels:
                for loc in (
                    ctx.get_by_role("button").filter(has_text=label).first,
                    ctx.get_by_role("link").filter(has_text=label).first,
                ):
                    try:
                        if loc.count() > 0:
                            loc.scroll_into_view_if_needed()
                            time.sleep(1.5)
                            try:
                                with page.expect_download(timeout=20000) as dl_info:
                                    loc.click(force=True)
                                download = dl_info.value
                                dest = OUTPUT_DIR / "downloaded_certificate.pdf"
                                download.save_as(str(dest))
                                print(f"[OK] Saved PDF ({download.suggested_filename}) -> {dest}")
                            except Exception:
                                loc.click(force=True)
                                print(f"[OK] Clicked download button at +{elapsed:.1f}s matching '{label}'")
                            return True
                    except Exception:
                        pass

        time.sleep(0.75)

    print(f"[WARN] Download button did not appear within {timeout_s}s.")
    return False


def wait_for_any_button(page, timeout_ms: int = 60000) -> bool:
    """Wait until at least one button appears on the main page or inside an iframe."""
    deadline = time.time() + (timeout_ms / 1000.0)
    while time.time() < deadline:
        for ctx in get_search_contexts(page):
            try:
                if ctx.get_by_role("button").count() > 0:
                    return True
            except Exception:
                pass
        time.sleep(0.5)
    return False


def main() -> None:
    t0 = time.time()
    print(f"Starting Playwright recording for: {APP_URL}")
    temp_video_dir = OUTPUT_DIR / "_pw_temp"
    if temp_video_dir.exists():
        shutil.rmtree(temp_video_dir)
    temp_video_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--force-device-scale-factor=1", "--window-size=1280,800"],
        )
        context = browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=1,
            accept_downloads=True,
            record_video_dir=str(temp_video_dir),
            record_video_size=VIEWPORT,
        )
        page = context.new_page()

        try:
            # 1. Load app and wake up Streamlit Cloud if sleeping
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=90000)
            if safe_click_button(page, "get this app back up", timeout_ms=5000):
                print("[INFO] Waking up Streamlit Cloud app...")
                time.sleep(8)

            wait_for_any_button(page, timeout_ms=45000)
            print(f"[TIMING] App ready at +{time.time() - t0:.1f}s")
            time.sleep(1.0)

            page.screenshot(path=str(OUTPUT_DIR / "screenshot_1_workspace.png"), full_page=False)

            # 2. Upload synthetic PDFs if uploader exists
            file_inputs = page.locator('input[type="file"]')
            if file_inputs.count() > 0 and SAMPLE_DET_PDF.exists() and SAMPLE_LEASE_PDF.exists():
                file_inputs.first.set_input_files([str(SAMPLE_DET_PDF), str(SAMPLE_LEASE_PDF)])
                print("[OK] Uploaded synthetic DET & Lease PDFs.")
                time.sleep(1.0)

            # 3. Click Run
            clicked_run = (
                safe_click_button(page, "Run Autonomous", timeout_ms=20000)
                or safe_click_button(page, "Ejari", timeout_ms=8000)
                or safe_click_button(page, "Run", timeout_ms=8000)
            )
            print(f"[TIMING] Run clicked={clicked_run} at +{time.time() - t0:.1f}s")
            time.sleep(2.5)  # Pacing pause so judges see the workflow run

            # 4. Scroll & click Approve as soon as HITL gate appears
            scroll_streamlit_to_bottom(page)
            time.sleep(1.5)
            clicked_approve = (
                safe_click_button(page, "Approve", timeout_ms=60000)
                or safe_click_button(page, "Confirm", timeout_ms=8000)
                or safe_click_button(page, "Resume", timeout_ms=8000)
            )
            print(f"[TIMING] Approve clicked={clicked_approve} at +{time.time() - t0:.1f}s")
            time.sleep(2.5)  # Pacing pause after approval
            page.screenshot(path=str(OUTPUT_DIR / "screenshot_2_hitl_gate.png"), full_page=False)

            # 5. Event-driven wait (up to 150s) with Streamlit container scrolling
            clicked_dl = wait_and_click_download(page, timeout_s=150)
            if clicked_dl:
                print(f"[TIMING] Download clicked at +{time.time() - t0:.1f}s — holding final frame 8s...")
                time.sleep(8)
            else:
                all_btns = []
                for ctx in get_search_contexts(page):
                    try:
                        all_btns.extend(ctx.get_by_role("button").all_inner_texts())
                        all_btns.extend(ctx.get_by_role("link").all_inner_texts())
                    except Exception:
                        pass
                print(f"[DEBUG] Visible buttons/links at end: {all_btns}")

        except Exception as exc:
            print(f"[ERROR] Recording encountered an issue: {exc}")
        finally:
            video_path = page.video.path() if page.video else None
            context.close()
            browser.close()

        if video_path and Path(video_path).exists():
            shutil.move(video_path, FINAL_VIDEO_PATH)
            print(f"[SUCCESS] Saved raw app recording to: {FINAL_VIDEO_PATH}")
        else:
            print("[WARN] No video file was generated.")

        if temp_video_dir.exists():
            shutil.rmtree(temp_video_dir, ignore_errors=True)


if __name__ == "__main__":
    main()