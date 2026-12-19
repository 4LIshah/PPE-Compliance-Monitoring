"""Record a demo of the web app (screen video + screenshots) with Playwright and the installed Microsoft Edge.

Start the web app first:   .\\.venv\\Scripts\\python.exe -m webapp --no-browser
Then:                      .\\.venv\\Scripts\\python.exe tools\\record_webapp_demo.py
Writes to docs/webapp/:
  hard_hat_heroes_demo.mp4   full walk-through (live run on the first 4 s of the scaffold clip, report, image check, how it works)
  hard_hat_heroes_demo_linkedin.mp4   the same at 1.5x speed (about 1 min), labelled as sped up
  hard_hat_heroes_demo.gif   short loop of the live view for the README
  webapp_live.png, webapp_report.png, webapp_image.png, webapp_about.png
Everything shown is a real run on this computer; the video plays at real speed.
"""
import argparse
import base64
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "webapp"
W, H = 1600, 900


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--seconds", type=int, default=4, help="video seconds to process in the live run")
    ap.add_argument("--cut-only", action="store_true", help="only rebuild the LinkedIn cut from hard_hat_heroes_demo.mp4")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.cut_only:
        return linkedin_cut()
    tmp = Path(tempfile.mkdtemp(prefix="hhh_rec_"))
    marks = {}
    with sync_playwright() as p:
        # a real (GPU-drawn) Edge window placed off-screen: headless Edge draws in software and steals CPU from the model
        b = p.chromium.launch(channel="msedge", headless=False,
                              args=["--window-position=-3000,0", f"--window-size={W + 16},{H + 140}",
                                    "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                                    "--disable-background-timer-throttling"])
        ctx = b.new_context(viewport={"width": W, "height": H}, device_scale_factor=1, color_scheme="dark")
        page = ctx.new_page()
        # screen video via the browser's own screencast (JPEG frames + time stamps), no extra download needed
        frames = []
        cdp = ctx.new_cdp_session(page)

        def on_frame(ev):
            n = len(frames)
            (tmp / f"f{n:05d}.jpg").write_bytes(base64.b64decode(ev["data"]))
            frames.append(ev["metadata"]["timestamp"])
            cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})

        cdp.on("Page.screencastFrame", on_frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 88, "maxWidth": W, "maxHeight": H, "everyNthFrame": 2})
        t_rec = time.time()
        page.goto(a.url + "/#live")
        page.wait_for_function("() => document.querySelectorAll('.clip').length > 0", timeout=60000)
        page.add_style_tag(content=".clip[data-kind=upload] { display: none !important; }")   # only the public sample clips
        page.wait_for_timeout(3500)                                   # let the intro animations play
        page.evaluate(f"""() => {{ const r = document.querySelector('#maxS'); r.value = {a.seconds};
                                   r.dispatchEvent(new Event('input')); }}""")
        page.evaluate("() => document.querySelector('#startBtn').click()")   # JS click: no jump to the button
        page.wait_for_function("() => S.alerts.length >= 3", timeout=240000)
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "webapp_live.png"))
        marks["live_shot"] = time.time()                              # wall time; converted below
        page.wait_for_function("() => !document.querySelector('#report').hidden", timeout=240000)
        page.wait_for_timeout(5000)                                   # auto-scroll, tile counters, toasts gone
        page.screenshot(path=str(OUT / "webapp_report.png"))
        page.wait_for_timeout(2500)
        page.evaluate("() => window.scrollTo({top: 0, behavior: 'smooth'})"); page.wait_for_timeout(1200)
        page.click(".tab[data-tab=image]"); page.wait_for_timeout(1200)
        page.click("#frames button:nth-child(8)")
        page.wait_for_function("() => document.querySelector('#imgFrame').classList.contains('has')", timeout=120000)
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / "webapp_image.png"))
        page.click(".tab[data-tab=about]"); page.wait_for_timeout(3000)
        page.screenshot(path=str(OUT / "webapp_about.png"))
        page.wait_for_timeout(1000)
        t_end = time.time()
        cdp.send("Page.stopScreencast")
        ctx.close(); b.close()
    # frames come only when the screen changes: give each one its real duration (concat list), then make 30 fps
    lst = tmp / "frames.txt"
    with open(lst, "w") as f:
        for i, ts in enumerate(frames):
            nxt = frames[i + 1] if i + 1 < len(frames) else t_end
            f.write(f"file 'f{i:05d}.jpg'\nduration {max(0.001, nxt - ts):.4f}\n")
        f.write(f"file 'f{len(frames) - 1:05d}.jpg'\n")
    marks["live_shot"] -= frames[0]

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    mp4 = OUT / "hard_hat_heroes_demo.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-preset", "slow", "-crf", "22",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-r", "30", str(mp4)], check=True)
    # README GIF: 9 s of the live view, starting a little before the first alerts, 960 px wide, 12 fps
    gif = OUT / "hard_hat_heroes_demo.gif"
    start = max(0.0, marks["live_shot"] + 4.2 - 9.5)
    pal = tmp / "pal.png"
    vf = "fps=12,scale=960:-1:flags=lanczos"
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", "9", "-i", str(mp4), "-vf", f"{vf},palettegen=stats_mode=diff", str(pal)], check=True)
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", "9", "-i", str(mp4), "-i", str(pal),
                    "-lavfi", f"{vf}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", str(gif)], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    linkedin_cut()
    for f in sorted(OUT.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1e6:.2f} MB")


def linkedin_cut(speed=1.5):
    """About one minute for LinkedIn: the same recording at 1.5x speed, with a label that says so."""
    label = (f"{speed}x speed  |  real run on a laptop CPU (screen recording slows it)").replace(":", r"\:")
    vf = (f"setpts=PTS/{speed},drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':text='{label}':x=w-text_w-28:y=h-50:"
          "fontsize=19:fontcolor=white@0.9:box=1:boxcolor=black@0.6:boxborderw=10")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", "1.5", "-i", str(OUT / "hard_hat_heroes_demo.mp4"),
                    "-vf", vf, "-r", "30", "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(OUT / "hard_hat_heroes_demo_linkedin.mp4")], check=True)


if __name__ == "__main__":
    main()
