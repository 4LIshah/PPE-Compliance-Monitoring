"""Assemble docs/report/Final_Report.html from the hand-written parts (final_body_*.html) and the recorded result
JSONs in docs/results/d2/ and outputs/. Every number in the Deliverable 2 tables is read from those files.

    python tools/build_final_report.py
Then print: powershell -File tools/print_final_report.ps1
"""
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / "docs" / "report"
RES = ROOT / "docs" / "results" / "d2"
OUTD = ROOT / "outputs"


def J(p):
    return json.loads(Path(p).read_text())


def f(x, n=1):
    return f"{x:.{n}f}"


# ---------------- optimisation (Table III) ----------------
VARIANTS = [("pt640", "PyTorch FP32, 640 px (baseline)"), ("pt576", "PyTorch FP32, 576 px"),
            ("pt544", "PyTorch FP32, 544 px"), ("pt480", "PyTorch FP32, 480 px"), ("pt416", "PyTorch FP32, 416 px"),
            ("onnx_fp32", "ONNX Runtime FP32, 640"), ("onnx_int8", "ONNX Runtime INT8, 640"),
            ("ov_fp32", "OpenVINO FP32, 640"), ("ov_int8", "OpenVINO INT8 (NNCF), 640")]


def speed(name):
    rs = [J(p) for p in sorted(RES.glob(f"speed_r*_{name}.json"))]
    return {"ms": statistics.mean(r["ms_mean"] for r in rs), "ms_lo": min(r["ms_mean"] for r in rs),
            "ms_hi": max(r["ms_mean"] for r in rs), "p95": statistics.mean(r["ms_p95"] for r in rs),
            "mem": statistics.mean(r["peak_mem_minus_frames_mb"] for r in rs),
            "cpu": statistics.mean(r["cpu_percent_of_all_cores"] for r in rs), "mb": rs[0]["file_mb"], "n": len(rs)}


def optim_table():
    base_a, base_s = J(RES / "accuracy_pt640.json"), speed("pt640")
    rows, chart = [], []
    for k, label in VARIANTS:
        a, s = J(RES / f"accuracy_{k}.json"), speed(k)
        nh = a["recall_at_P085"]["no_helmet"]; d = 100 * (nh - base_a["recall_at_P085"]["no_helmet"])
        bold = ' class="n hl"' if k == "pt544" else ' class="n"'
        rows.append(f"<tr><td>{label}</td><td class=\"n\">{f(s['mb'])}</td><td{bold}>{f(s['ms'])}</td>"
                    f"<td class=\"n\">{f(base_s['ms'] / s['ms'], 2)}&times;</td><td class=\"n\">{s['mem']:.0f}</td>"
                    f"<td class=\"n\">{f(a['mAP50'], 3)} / {f(a['mAP50_95'], 3)}</td>"
                    f"<td class=\"n\">{f(a['recall_at_P085']['person'], 3)}</td>"
                    f"<td{bold}>{f(nh, 3)} ({'+' if d >= 0 else '&minus;'}{abs(d):.1f})</td></tr>")
        chart.append([label.replace(" (baseline)", "").replace("PyTorch FP32, ", "PT ").replace("ONNX Runtime", "ORT")
                      .replace("OpenVINO", "OV").replace(" (NNCF)", ""), round(s["ms"], 1), nh])
    (RES / "optim_rows.json").write_text(json.dumps(chart, indent=1))
    return "\n".join(rows)


# ---------------- end-to-end (Table IV) ----------------
E2E = [("e2e_pt640_video", "640 px, writes video"), ("e2e_pt640", "640 px"), ("e2e_pt544", "544 px (deployed)"),
       ("e2e_pt480", "480 px"), ("e2e_ovint8", "OpenVINO INT8, 640")]


def e2e_table():
    rows = []
    for k, label in E2E:
        p = OUTD / "d2" / k / "run_summary.json"
        if not p.exists():
            continue
        s = J(p); L = s["latency_ms"]
        bold = ' class="n hl"' if k == "e2e_pt544" else ' class="n"'
        rows.append(f"<tr><td>{label}</td><td{bold}>{f(s['end_to_end_fps'], 2)}</td><td class=\"n\">{f(L['decode']['mean'])}</td>"
                    f"<td class=\"n\">{f(L['detect']['mean'])} ({f(L['detect']['p95'])})</td>"
                    f"<td class=\"n\">{f(L['track_and_associate']['mean'], 2)}</td><td class=\"n\">{f(L['violation_logic']['mean'], 2)}</td>"
                    f"<td class=\"n\">{f(L['draw_and_write']['mean'])}</td><td class=\"n\">{s['peak_memory_mb']:.0f}</td>"
                    f"<td class=\"n\">{f(s['cpu_percent_of_all_cores'], 0)}%</td></tr>")
    return "\n".join(rows)


# ---------------- robustness (Table V) ----------------
def robust_table():
    r = J(RES / "robust_deploy.json")["results"]
    cls = ["person", "helmet", "no_helmet", "vest", "no_vest"]
    rows = []
    for k, label in [("clean", "Clean"), ("low_light", "Low light"), ("low_light+fix", "&nbsp; + gamma + CLAHE"),
                     ("motion_blur", "Motion blur"), ("motion_blur+fix", "&nbsp; + unsharp mask"),
                     ("noise", "Noise"), ("noise+fix", "&nbsp; + bilateral filter")]:
        x = r[k]
        rows.append(f"<tr><td>{label}</td><td class=\"n\">{f(x['mAP50'], 3)}</td>" +
                    "".join(f"<td class=\"n\">{f(x['recall_at_P085'][c], 3)}</td>" for c in cls) + "</tr>")
    return "\n".join(rows)


# ---------------- scaling (Table VI) ----------------
def streams_table():
    s = J(RES / "streams.json")
    rows = []
    for x in s["results"]:
        rows.append(f"<tr><td class=\"n\">{x['streams']}</td><td class=\"n\">{min(x['fps_per_stream']):.2f}&ndash;{max(x['fps_per_stream']):.2f}</td>"
                    f"<td class=\"n\">{f(x['fps_total'], 2)}</td><td class=\"n\">{statistics.mean(x['detect_ms_mean']):.0f}</td>"
                    # sum of each pipeline process's own peak working set (the launcher PID in streams.json
                    # 'sum_rss_peak_mb' only sees the venv launcher, not the real interpreter)
                    f"<td class=\"n\">{sum(x['peak_mem_per_process_mb']):.0f}</td><td class=\"n\">{x['system_cpu_percent_mean']:.0f}%</td></tr>")
    return "\n".join(rows)


# ---------------- live dashboard runs (Table VII) ----------------
def live_table():
    rows = []
    for p in sorted((OUTD / "app").glob("*/run_summary.json")):
        s = J(p)
        if s.get("imgsz") != 544:
            continue
        al = [json.loads(line) for line in (p.parent / "alerts.jsonl").read_text().splitlines() if line.strip()]
        who = ", ".join(f"w{a['worker_id']} no {'+'.join(a['missing'])} at {a['alert_time_s']:.1f} s" for a in al) or "none"
        clip = Path(s["video"]).stem.replace("pexels_", "").split("_")[0]
        rows.append(f"<tr><td>{clip}</td><td class=\"n\">{s['resolution'][0]}&times;{s['resolution'][1]}</td>"
                    f"<td class=\"n\">{s['video_seconds']:.1f}</td><td class=\"n\">{f(s['end_to_end_fps'], 2)}</td>"
                    f"<td class=\"n\">{s['violation_events']} / {s['alerts']}</td><td>{who}</td></tr>")
    return "\n".join(rows)


def main():
    parts = {k: (REP / f"final_body_{k}.html").read_text(encoding="utf-8") for k in ("d1", "d2", "end")}
    body = parts["d1"] + parts["d2"] + parts["end"]
    meta = J(REP / "final_meta.json")   # hand-written text that depends on the results (abstract, conclusion, ...)
    repl = {"OPTIM_ROWS": optim_table(), "E2E_ROWS": e2e_table(), "ROBUST_ROWS": robust_table(),
            "STREAM_ROWS": streams_table(), "LIVE_ROWS": live_table(), **meta}
    for k in sorted(repl, key=len, reverse=True):   # longest first: DEPLOY_TEXT2 before DEPLOY_TEXT
        body = body.replace(k, repl[k])
    page = (REP / "Final_Report.html").read_text(encoding="utf-8")
    start, end = page.index("<p class=\"abstract"), page.index("</div>\n</body>")
    head = page[:start]
    out = head + "<p class=\"abstract ni\"><i>Abstract</i>&mdash;" + meta["ABSTRACT_TEXT"] + "</p>\n" + \
        "<p class=\"terms ni\"><i>Index Terms</i>&mdash;PPE detection, YOLO11, RT-DETR, ByteTrack, INT8 quantisation, " \
        "OpenVINO, robustness, edge deployment, privacy.</p>\n\n" + body + "\n</div>\n</body>\n</html>\n"
    left = [k for k in repl if k in out]
    (REP / "Final_Report.html").write_text(out, encoding="utf-8")
    print("written; placeholders left:", left)


if __name__ == "__main__":
    main()
