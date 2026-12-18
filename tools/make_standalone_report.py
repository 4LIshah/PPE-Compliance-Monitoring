"""Make docs/report/Final_Report_standalone.html: the final report as ONE file with every figure embedded
(base64), so it can be copied anywhere and opened directly in Chrome (no figures/ folder needed).

    python tools/make_standalone_report.py

Large PNG screenshots/photos are re-encoded as JPEG (quality 88) to keep the file small; small PNG charts stay PNG.
Run after tools/build_final_report.py (tools/print_final_report.ps1 does both).
"""
import base64
import re
from pathlib import Path

import cv2

REP = Path(__file__).resolve().parents[1] / "docs" / "report"
SRC, OUT = REP / "Final_Report.html", REP / "Final_Report_standalone.html"
PNG_KEEP_BYTES = 200_000          # charts are smaller than this and stay lossless


def data_uri(rel):
    p = REP / rel
    raw = p.read_bytes()
    if p.suffix.lower() == ".png" and len(raw) > PNG_KEEP_BYTES:
        img = cv2.imread(str(p), cv2.IMREAD_COLOR)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        assert ok, p
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml"}[p.suffix.lower()]
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def main():
    html = SRC.read_text(encoding="utf-8")
    refs = sorted(set(re.findall(r'src="(figures/[^"]+)"', html)))
    for r in refs:
        html = html.replace(f'src="{r}"', f'src="{data_uri(r)}"')
    left = re.findall(r'(?:src|href)="(?!data:|#|https?:)[^"]+"', html)
    assert not left, f"external references left: {left}"
    OUT.write_text(html, encoding="utf-8")
    print(f"{len(refs)} figures embedded -> {OUT.name} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
