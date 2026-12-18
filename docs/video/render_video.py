"""Render explainer.html to an MP4 (1920x1080, 30 fps, H.264) frame by frame.

Usage:
  python render_video.py                 # full video -> Hard_Hat_Heroes_explainer.mp4
  python render_video.py --stills 3 15   # PNG stills at these seconds (for checking)
"""
import argparse
import subprocess
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PAGE = (HERE / "explainer.html").as_uri() + "?render"
FPS = 30


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="*", type=float)
    ap.add_argument("--out", default=str(HERE / "Hard_Hat_Heroes_explainer.mp4"))
    args = ap.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        page = ctx.new_page()
        page.goto(PAGE)
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")

        if args.stills is not None:
            (HERE / "stills").mkdir(exist_ok=True)
            for t in args.stills:
                page.evaluate(f"render({t})")
                page.screenshot(path=str(HERE / "stills" / f"t{t:05.1f}.png"))
            print("stills done")
            browser.close()
            return

        duration = page.evaluate("DURATION")
        n = int(duration * FPS)
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [ff, "-loglevel", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(FPS), "-i", "-",
               "-i", str(HERE / "soundtrack.wav"),  # from make_audio.py (voice-over + music)
               "-shortest", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
               "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", args.out]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(n):
            page.evaluate(f"render({i / FPS})")
            proc.stdin.write(page.screenshot(type="jpeg", quality=93))
            if i % 150 == 0:
                print(f"frame {i}/{n}", flush=True)
        proc.stdin.close()
        proc.wait()
        browser.close()
        print("wrote", args.out)


if __name__ == "__main__":
    main()
