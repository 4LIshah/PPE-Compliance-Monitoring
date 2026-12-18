"""Take report screenshots of the running Streamlit front end (app.py) with Playwright + the installed Microsoft Edge.

Start the app first:  .\\.venv\\Scripts\\python.exe -m streamlit run app.py --server.port 8501
Then:                 .\\.venv\\Scripts\\python.exe tools\\screenshot_app.py --run <folder in outputs/app>
Writes docs/report/figures/fig_app_video.png, fig_app_alerts.png and fig_app_image.png.
"""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs" / "report" / "figures"


def wait_idle(page, extra_ms=1500):
    page.wait_for_selector("[data-testid='stApp']")
    page.wait_for_function("!document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=180000)
    page.wait_for_timeout(extra_ms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="run folder name in outputs/app")
    ap.add_argument("--url", default="http://127.0.0.1:8501")
    ap.add_argument("--prefix", default="fig_app", help="file name prefix, e.g. fig_f_app for the final report")
    a = ap.parse_args()
    FIG.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5, color_scheme="light")

        # 1) video mode with a finished run: inputs, stats and the annotated video
        page.goto(f"{a.url}/?run={a.run}")
        wait_idle(page)
        page.wait_for_selector("video")
        page.evaluate("v => { const x = document.querySelector('video'); x.currentTime = 3.3; }", None)
        page.wait_for_timeout(1500)
        page.screenshot(path=str(FIG / f"{a.prefix}_video.png"), full_page=False)

        # 2) the results block: video, alert table and face-blurred snapshots
        res = page.get_by_text("Results", exact=True)
        res.scroll_into_view_if_needed()
        page.evaluate("() => { const h = [...document.querySelectorAll('h3')].find(e => e.textContent.trim() === 'Results');"
                      " const s = document.querySelector('[data-testid=\"stMain\"]') || document.scrollingElement;"
                      " s.scrollTop += h.getBoundingClientRect().top - 20; }")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(FIG / f"{a.prefix}_alerts.png"), full_page=False)

        # 3) image mode on the first local frame
        page.goto(a.url)
        wait_idle(page)
        page.get_by_text("Image", exact=True).click()
        wait_idle(page, 3000)
        page.wait_for_selector("[data-testid='stImage'] img", timeout=180000)
        page.wait_for_timeout(1500)
        page.screenshot(path=str(FIG / f"{a.prefix}_image.png"), full_page=False)
        b.close()
    for n in ("video", "alerts", "image"):
        print(n, (FIG / f"{a.prefix}_{n}.png").stat().st_size)


if __name__ == "__main__":
    main()
