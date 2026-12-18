"""Drive the running dashboard (app.py) like a user: for each sample clip pick it, set "process whole video", press Run
and wait for the result. Uses Playwright with the installed Microsoft Edge.

Start the app first:  .\\.venv\\Scripts\\python.exe -m streamlit run app.py --server.port 8501
Then:                 .\\.venv\\Scripts\\python.exe tools\\live_app_runs.py
Prints the run folder written for each clip (outputs/app/<run>/).
"""
import argparse
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ["pexels_12098511_workers_on_construction.mp4", "pexels_5434220_workers_walking.mp4",
           "pexels_7448386_site_from_above.mp4"]


def idle(page, timeout=600000):
    page.wait_for_selector("[data-testid='stApp']")
    page.wait_for_timeout(800)
    page.wait_for_function("!document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=timeout)
    page.wait_for_timeout(800)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8501")
    ap.add_argument("--samples", nargs="+", default=SAMPLES)
    a = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page(viewport={"width": 1440, "height": 900})
        for s in a.samples:
            before = set((ROOT / "outputs" / "app").glob("*"))
            page.goto(a.url)
            idle(page)
            page.get_by_label("Sample", exact=True).click()
            page.get_by_role("option", name=s).click()
            idle(page)
            box = page.get_by_label("Process only the first N seconds (0 = whole video)")
            box.fill("0"); box.press("Enter")
            idle(page)
            t0 = time.time()
            page.get_by_role("button", name="Run").click()
            page.get_by_text("Done", exact=True).wait_for(timeout=900000)
            idle(page)
            new = sorted(set((ROOT / "outputs" / "app").glob("*")) - before)
            print(s, "->", [n.name for n in new], f"{time.time() - t0:.0f} s in the page")
        b.close()


if __name__ == "__main__":
    main()
