/* Hard Hat Heroes web app. Plain JavaScript, no libraries.
   Live view: the server streams each processed frame (faces already blurred) plus workers / PPE boxes / step times
   over Server-Sent Events; this script draws the boxes, zones, timers, pipeline, KPIs and timeline itself. */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const fmtT = (s) => { s = Math.max(0, s || 0); const m = Math.floor(s / 60); return `${String(m).padStart(2, "0")}:${(s - m * 60).toFixed(1).padStart(4, "0")}`; };
const COL = { ok: "#2ee59d", missing: "#ff4d5e", unknown: "#9aa4b2", amber: "#ffb020", cyan: "#38bdf8", violet: "#a78bfa" };
const CLS_COL = ["#38bdf8", "#2ee59d", "#ff4d5e", "#ffb020", "#e879f9"];      // person, helmet, no_helmet, vest, no_vest
const CLS_LABEL = { person: "Person", helmet: "Helmet", no_helmet: "No helmet", vest: "Vest", no_vest: "No vest" };
const STEP_COL = { decode: "#38bdf8", detect: "#ffb020", track: "#a78bfa", logic: "#2ee59d", draw: "#64748b" };
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

const S = {
  info: null, video: null, model: "yolo11s", imgsz: 544, imgModel: "yolo11s", imgImgsz: 544,
  job: null, es: null, running: false, meta: null, live: null, ema: {}, frameCount: 0,
  boxes: new Map(), alerts: [], tl: null, lastRoster: 0, frame: null, rosterSeen: new Set(),
};

/* ------------------------------------------------------------------ small UI helpers */
function toast(text, kind = "bad", icon = "⚠️") {
  const t = el("div", `toast ${kind}`, `<span class="ti">${icon}</span><span>${esc(text)}</span>`);
  $("#toasts").append(t); setTimeout(() => t.remove(), 4300);
}
function tween(node, to, { dur = 600, dec = 0, suffix = "" } = {}) {
  const from = parseFloat(node.dataset.v ?? node.textContent) || 0;
  node.dataset.v = to;
  if (reduced || from === to) { node.textContent = to.toFixed(dec) + suffix; return; }
  const t0 = performance.now();
  const step = (now) => { const k = clamp((now - t0) / dur, 0, 1), e = 1 - Math.pow(1 - k, 3);
    node.textContent = (from + (to - from) * e).toFixed(dec) + suffix; if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
function fillRange(r) { r.style.setProperty("--p", `${((r.value - r.min) / (r.max - r.min)) * 100}%`); }
function seg(container, items, value, onPick) {
  container.innerHTML = "";
  for (const it of items) {
    const b = el("button", it.value === value ? "on" : "", `${esc(it.label)}${it.sub ? `<small>${esc(it.sub)}</small>` : ""}`);
    b.type = "button"; b.disabled = !!it.disabled; b.title = it.title || "";
    b.onclick = () => { $$("button", container).forEach((x) => x.classList.remove("on")); b.classList.add("on"); onPick(it.value); };
    container.append(b);
  }
}
function lightbox(src, caption) {
  const lb = $("#lightbox"); $("img", lb).src = src; $("p", lb).textContent = caption || ""; lb.hidden = false;
}
$("#lightbox").onclick = () => ($("#lightbox").hidden = true);
addEventListener("keydown", (e) => { if (e.key === "Escape") $("#lightbox").hidden = true; });

/* ------------------------------------------------------------------ tabs */
function moveInk() {
  const a = $(".tab.active"), ink = $(".tab-ink");
  if (!a) return; ink.style.left = a.offsetLeft + "px"; ink.style.width = a.offsetWidth + "px";
}
function showTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
  moveInk();
  if (name === "history") loadRuns();
  if (history.replaceState) history.replaceState(null, "", `#${name}`);
  requestAnimationFrame(sizeCanvases);
}
$$("[data-tab]").forEach((t) => t.addEventListener("click", (e) => { e.preventDefault(); showTab(t.dataset.tab); }));
addEventListener("resize", () => { moveInk(); sizeCanvases(); drawTimeline(); });
addEventListener("hashchange", () => { const h = location.hash.slice(1); if (["live", "image", "history", "about"].includes(h) && !$(`#view-${h}`).classList.contains("active")) showTab(h); });

/* ------------------------------------------------------------------ boot */
async function boot() {
  $$("input[type=range]").forEach((r) => { fillRange(r); r.addEventListener("input", () => fillRange(r)); });
  try {
    S.info = await (await fetch("/api/info")).json();
  } catch (e) {
    $("#sysText").textContent = "Server not reachable"; return;
  }
  const yolo = S.info.models.find((m) => m.key === "yolo11s");
  $("#sys").classList.add("ok");
  $("#sysText").textContent = `${yolo?.available ? "Model ready" : "Model missing"} · ${S.info.device} · local only`;
  const models = S.info.models.map((m) => ({ value: m.key, label: m.label, sub: m.note, disabled: !m.available,
    title: m.available ? "" : "Not installed: see models/README.md" }));
  seg($("#model"), models, S.model, (v) => { S.model = v; $("#detName").textContent = models.find((m) => m.value === v).label; });
  seg($("#imgModel"), models, S.imgModel, (v) => { S.imgModel = v; rerunImage(); });
  const sizes = [480, 544, 640, 960, 1280].map((v) => ({ value: v, label: String(v), sub: v === 544 ? "default" : "" }));
  seg($("#imgsz"), sizes, S.imgsz, (v) => (S.imgsz = v));
  seg($("#imgImgsz"), sizes, S.imgImgsz, (v) => { S.imgImgsz = v; rerunImage(); });
  const zsel = $("#zones");
  zsel.innerHTML = `<option value="auto">Auto: the zone file made for this clip</option><option value="">Whole frame is one zone</option>` +
    S.info.zones.map((z) => `<option value="${esc(z)}">${esc(z)}</option>`).join("");
  renderClips();
  renderFrames();
  renderAbout();
  bindControls();
  const want = location.hash.slice(1);
  showTab(["live", "image", "history", "about"].includes(want) ? want : "live");
}

function renderClips(selectId) {
  const box = $("#clips"); box.innerHTML = "";
  S.info.videos.forEach((v, i) => {
    const b = el("button", "clip");
    b.type = "button"; b.style.animation = `rise .6s var(--ease) ${i * 0.06}s both`;
    b.dataset.kind = v.kind;
    b.innerHTML = `<span class="th"><img loading="lazy" src="/api/thumb/${encodeURIComponent(v.id)}" alt=""><span>${fmtT(v.seconds).slice(0, 5)}</span></span>
      <span><b>${esc(v.title)}</b><small>${v.size[0]}×${v.size[1]} · ${Math.round(v.fps)} fps · ${v.kind === "upload" ? "your upload" : "sample"}</small>
      ${v.zones ? `<span class="z">⚠ zone file</span>` : `<span class="z" style="opacity:.55">whole frame</span>`}</span>`;
    b.onclick = () => selectClip(v, b);
    box.append(b);
    if ((selectId && v.id === selectId) || (!selectId && i === 0)) selectClip(v, b);
  });
}
function selectClip(v, btn) {
  S.video = v;
  $$(".clip").forEach((c) => c.classList.remove("sel")); btn.classList.add("sel");
  $("#poster").src = `/api/thumb/${encodeURIComponent(v.id)}`;
  $("#hudClip").textContent = v.title.slice(0, 34);
  $("#startBtn").disabled = false;
  $("#startHint").textContent = `${v.title} · ${v.seconds?.toFixed(1)} s of video${v.zones ? " · with its own danger zone" : ""}`;
  $("#stageEmpty p").innerHTML = `Ready: <b>${esc(v.title)}</b>. Press play or <b>Start monitoring</b>`;
}

function bindControls() {
  const conf = $("#conf"), aa = $("#alertAfter"), mx = $("#maxS");
  const upd = () => { $("#confOut").textContent = (+conf.value).toFixed(2); $("#alertOut").textContent = `${(+aa.value).toFixed(1)} s`;
    $("#maxOut").textContent = +mx.value ? `first ${mx.value} s` : "whole clip"; };
  [conf, aa, mx].forEach((r) => r.addEventListener("input", upd)); upd();
  $("#imgConf").addEventListener("input", () => { $("#imgConfOut").textContent = (+$("#imgConf").value).toFixed(2); });
  $("#imgConf").addEventListener("change", rerunImage);
  $("#imgBlur").addEventListener("change", rerunImage);
  $("#startBtn").onclick = () => (S.running ? stopJob() : startJob());
  $("#stageEmpty .pulse-ring").onclick = () => !S.running && startJob();

  // video upload (button + drag and drop)
  const drop = $("#drop"), inp = $("#upload");
  inp.onchange = () => inp.files[0] && uploadVideo(inp.files[0]);
  dragDrop(drop, (f) => uploadVideo(f));
  const idrop = $("#imgDrop"), iinp = $("#imgUpload");
  iinp.onchange = () => iinp.files[0] && detectImage({ file: iinp.files[0] });
  dragDrop(idrop, (f) => detectImage({ file: f }));
}
function dragDrop(zone, onFile) {
  ["dragenter", "dragover"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.remove("over"); }));
  zone.addEventListener("drop", (e) => e.dataTransfer.files[0] && onFile(e.dataTransfer.files[0]));
}
function uploadVideo(file) {
  const drop = $("#drop"), label = $("b", drop), old = label.textContent;
  drop.classList.add("busy");
  const fd = new FormData(); fd.append("file", file);
  const x = new XMLHttpRequest();
  x.upload.onprogress = (e) => e.lengthComputable && (label.textContent = `Uploading… ${Math.round((e.loaded / e.total) * 100)}%`);
  x.onload = () => {
    drop.classList.remove("busy"); label.textContent = old;
    const r = JSON.parse(x.responseText || "{}");
    if (x.status !== 200) return toast(r.error || "Upload failed");
    S.info.videos = r.videos; renderClips(r.id); toast(`${file.name} is ready`, "info", "✅");
  };
  x.onerror = () => { drop.classList.remove("busy"); label.textContent = old; toast("Upload failed"); };
  x.open("POST", "/api/upload"); x.send(fd);
}

/* ------------------------------------------------------------------ live job */
async function startJob() {
  if (!S.video) return;
  const body = { video: S.video.id, model: S.model, zones: $("#zones").value, conf: +$("#conf").value, imgsz: S.imgsz,
    alert_after: +$("#alertAfter").value, max_seconds: +$("#maxS").value, blur: $("#blur").checked };
  resetLive();
  setRunning(true);
  $(".live-grid").scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  stageMsg(`<span class="spin"></span>Loading the model…`);
  const r = await fetch("/api/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) { setRunning(false); stageMsg(""); return toast(j.error || "Could not start"); }
  S.job = j; S.alertAfter = body.alert_after;
  const es = (S.es = new EventSource(`/api/jobs/${j.job}/events`));
  es.addEventListener("state", (e) => onState(JSON.parse(e.data).state));
  es.addEventListener("meta", (e) => onMeta(JSON.parse(e.data)));
  es.addEventListener("frame", (e) => onFrame(JSON.parse(e.data)));
  es.addEventListener("alert", (e) => onAlert(JSON.parse(e.data)));
  es.addEventListener("done", (e) => onDone(JSON.parse(e.data)));
  es.onerror = () => { if (S.running && es.readyState === 2) { setRunning(false); toast("Lost the connection to the server"); } };
}
async function stopJob() {
  if (!S.job) return;
  $("#startBtn").disabled = true;
  stageMsg(`<span class="spin"></span>Stopping and saving what was processed…`);
  await fetch(`/api/jobs/${S.job.job}/stop`, { method: "POST" });
}
function setRunning(on) {
  S.running = on;
  const b = $("#startBtn"); b.classList.toggle("running", on); b.disabled = false;
  $("#stageFrame").classList.toggle("live", on);
  document.body.classList.toggle("busy", on);
  $("#pipeline").classList.toggle("on", on);
  $("#sys").classList.toggle("busy", on); $("#sys").classList.toggle("ok", !on);
  $("#sysText").textContent = on ? "Monitoring…" : `Model ready · ${S.info?.device || "CPU"} · local only`;
  $("#hudState").textContent = on ? "LIVE" : "STANDBY";
  $$(".controls input, .controls select, .clip, #model button, #imgsz button").forEach((x) => { if (x.id !== "startBtn") x.disabled = on && !x.closest("#view-image"); });
  if (!on) $$("#model button").forEach((bb, i) => (bb.disabled = !S.info.models[i].available));
}
function stageMsg(html) { const m = $("#stageMsg"); m.innerHTML = html; m.classList.toggle("show", !!html); }
function resetLive() {
  S.meta = null; S.live = null; S.ema = {}; S.frameCount = 0; S.boxes.clear(); S.alerts = []; S.rosterSeen = new Set();
  S.tl = { samples: [], workers: new Map(), alerts: [], t: 0 };
  $("#alertList").innerHTML = `<p class="empty">No alerts yet. An alert appears when a worker misses PPE inside a zone for the set time.</p>`;
  $("#roster").innerHTML = `<p class="empty">Waiting for the first frame…</p>`;
  ["#kWorkers", "#kOpen", "#kAlerts"].forEach((s) => { $(s).textContent = "0"; $(s).dataset.v = 0; });
  $("#kComp").textContent = "—"; $("#alertBadge").textContent = "0";
  $("#ringComp .v").style.strokeDashoffset = 97.4;
  $("#report").hidden = true; $("#report").innerHTML = "";
  $("#progBar").style.width = "0"; $("#progTxt").textContent = "";
  $("#stageFrame").classList.remove("done");
  $$(".node .ms").forEach((m) => (m.textContent = "—")); $$(".node .meter i").forEach((m) => (m.style.width = "0"));
  $("#feed").removeAttribute("src");
  drawTimeline();
}
function onState(st) {
  if (st === "running") stageMsg(S.frameCount ? "" : `<span class="spin"></span>Warming up the detector…`);
  if (st === "encoding") stageMsg(`<span class="spin"></span>Saving the annotated video…`);
  if (st === "queued") stageMsg(`<span class="spin"></span>Waiting for the previous run to finish…`);
}
function onMeta(m) {
  S.meta = m;
  const dur = m.n_frames && m.fps ? m.n_frames / m.fps : S.video.seconds;
  S.tl.dur = +$("#maxS").value ? Math.min(+$("#maxS").value, dur) : dur;
  sizeCanvases();
}
function onFrame(f) {
  const info = f.info;
  if (!S.frameCount) stageMsg("");
  S.frameCount++; S.frame = f;
  const im = new Image();
  im.onload = () => { $("#feed").src = im.src; };
  im.src = `data:image/jpeg;base64,${f.jpg}`;
  S.live = info;
  const now = performance.now();
  for (const w of info.workers) {
    const b = S.boxes.get(w.id);
    if (b) { b.target = w.box; b.w = w; b.seen = now; } else S.boxes.set(w.id, { cur: w.box.slice(), target: w.box, w, seen: now, born: now });
  }
  // HUD + progress
  const n = S.meta?.n_frames || 0, maxF = S.tl.dur && S.meta ? Math.round(S.tl.dur * S.meta.fps) : n;
  const pct = maxF ? clamp((info.frame + 1) / maxF, 0, 1) : 0;
  $("#progBar").style.width = `${pct * 100}%`;
  $("#progTxt").textContent = `${fmtT(info.t)} / ${fmtT(S.tl.dur || 0)} · frame ${info.frame + 1}${maxF ? ` of ${maxF}` : ""} · ${Math.round(pct * 100)}%`;
  $("#hudTime").textContent = fmtT(info.t);
  $("#hudFrame").textContent = `frame ${info.frame + 1}`;
  $("#hudFps").textContent = `${f.wall_fps.toFixed(1)} FPS`;
  // pipeline (smoothed)
  for (const k of ["decode", "detect", "track", "logic", "draw"]) {
    S.ema[k] = S.ema[k] == null ? info.ms[k] : S.ema[k] * 0.85 + info.ms[k] * 0.15;
  }
  if (S.frameCount % 3 === 1) {
    const sum = ["decode", "detect", "track", "logic", "draw"].reduce((a, k) => a + S.ema[k], 0);
    let hot = null, hv = -1;
    for (const k of ["decode", "detect", "track", "logic", "draw"]) {
      const node = $(`.node[data-k=${k}]`);
      $(".ms", node).textContent = S.ema[k] < 10 ? S.ema[k].toFixed(1) : Math.round(S.ema[k]);
      $(".meter i", node).style.width = `${(S.ema[k] / sum) * 100}%`;
      if (S.ema[k] > hv) { hv = S.ema[k]; hot = node; }
    }
    $$(".node").forEach((nn) => nn.classList.toggle("hot", nn === hot));
  }
  // KPIs
  const ws = info.workers, known = ws.filter((w) => w.helmet !== "unknown" || w.vest !== "unknown");
  const comp = ws.filter((w) => w.helmet === "ok" && w.vest === "ok").length;
  const open = ws.filter((w) => w.violation_s != null).length;
  if (+$("#kWorkers").dataset.v !== ws.length) tween($("#kWorkers"), ws.length, { dur: 300 });
  if (+$("#kOpen").dataset.v !== open) tween($("#kOpen"), open, { dur: 300 });
  if (known.length) {
    const p = Math.round((comp / known.length) * 100);
    $("#kComp").textContent = `${p}%`;
    const ring = $("#ringComp .v"); ring.style.strokeDashoffset = 97.4 * (1 - p / 100);
    ring.style.stroke = p >= 80 ? COL.ok : p >= 50 ? COL.amber : COL.missing;
  } else $("#kComp").textContent = "—";
  // timeline data
  const tl = S.tl; tl.t = info.t;
  tl.samples.push({ t: info.t, n: ws.length, v: open });
  for (const w of ws) {
    let r = tl.workers.get(w.id);
    if (!r) tl.workers.set(w.id, (r = { seen: [], viol: [], first: null }));
    extendSeg(r.seen, info.t, null);
    if (w.violation_s != null) { if (r.first == null) r.first = info.t - w.violation_s; extendSeg(r.viol, info.t, w.alerted, info.t - w.violation_s); }
  }
  sparkline();
  if (now - S.lastRoster > 220) { renderRoster(ws); S.lastRoster = now; }
  scheduleTimeline();
}
function extendSeg(arr, t, alerted, start) {
  const last = arr[arr.length - 1];
  if (last && t - last[1] < 0.6) { last[1] = t; if (alerted) last[2] = true; }
  else arr.push([start ?? t, t, !!alerted]);
}
function renderRoster(ws) {
  const box = $("#roster");
  if (!ws.length) { box.innerHTML = `<p class="empty">No workers in view right now.</p>`; return; }
  const chip = (name, st) => `<span class="chip ${st === "ok" ? "ok" : st === "missing" ? "bad" : "unk"}">${name} ${st === "ok" ? "✓" : st === "missing" ? "✗" : "?"}</span>`;
  const sorted = ws.slice().sort((a, b) => (b.violation_s ?? -1) - (a.violation_s ?? -1) || a.id - b.id);
  box.innerHTML = sorted.map((w) => {
    const frac = w.violation_s != null ? clamp(w.violation_s / S.alertAfter, 0, 1) : 0;
    const fresh = !S.rosterSeen.has(w.id); S.rosterSeen.add(w.id);
    return `<div class="wk ${fresh ? "new " : ""}${w.alerted ? "alerted" : w.violation_s != null ? "viol" : ""}"><span class="id">${w.id}</span>
      <span><span class="chips" style="margin:0">${chip("⛑ helmet", w.helmet)}${chip("🦺 vest", w.vest)}</span>
      <span class="z">${w.zone ? `in ${esc(w.zone)}` : "outside zones"}</span></span>
      <span title="violation timer">${w.violation_s != null ? `<span class="tmr"><i style="width:${frac * 100}%"></i></span>` : ""}</span></div>`;
  }).join("");
}
function sparkline() {
  const pts = S.tl.samples.slice(-60); if (pts.length < 2) return;
  const max = Math.max(1, ...pts.map((p) => p.n)), W = 70, H = 26;
  const xy = pts.map((p, i) => [(i / (pts.length - 1)) * W, H - 2 - (p.n / max) * (H - 4)]);
  const d = xy.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  $("#sparkW").innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><defs><linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#38bdf8" stop-opacity=".35"/><stop offset="1" stop-color="#38bdf8" stop-opacity="0"/></linearGradient></defs>
    <path class="fill" d="${d}L${W},${H}L0,${H}Z"/><path d="${d}"/></svg>`;
}
function onAlert(a) {
  S.alerts.push(a); S.tl.alerts.push(a);
  const list = $("#alertList"); $(".empty", list)?.remove();
  const miss = a.missing.map((m) => `<span class="chip bad">No ${esc(m)}</span>`).join("");
  const card = el("div", "al", `<img src="${a.snapshot_url}" alt="Face-blurred evidence snapshot">
    <div><b>Worker #${a.worker_id}</b><span class="meta">alert at ${a.alert_time_s.toFixed(1)} s · missing for ${a.duration_at_alert_s.toFixed(1)} s</span>
    <div class="chips">${miss}<span class="chip zone">${esc(a.zone_id)}</span></div></div>`);
  $("img", card).onclick = () => lightbox(a.snapshot_url, `Worker #${a.worker_id} · ${a.zone_id} · no ${a.missing.join(" + ")} · t = ${a.alert_time_s} s`);
  list.prepend(card);
  tween($("#kAlerts"), S.alerts.length, { dur: 400 });
  const k = $("#kAlerts").closest(".kpi"); k.classList.remove("hit"); void k.offsetWidth; k.classList.add("hit");
  const bd = $("#alertBadge"); bd.textContent = S.alerts.length; bd.classList.remove("bump"); void bd.offsetWidth; bd.classList.add("bump");
  toast(`Alert: worker #${a.worker_id} has no ${a.missing.join(" + ")} in ${a.zone_id}`);
  const b = S.boxes.get(a.worker_id); if (b) b.flash = performance.now();
}
async function onDone(d) {
  S.es?.close(); S.es = null;
  setRunning(false); stageMsg(""); overlayDirty(); drawTimeline();
  $("#stageFrame").classList.add("done");
  if (d.state === "error") return toast(d.error || "The run failed");
  $("#hudState").textContent = d.state === "stopped" ? "STOPPED" : "COMPLETE";
  toast(d.state === "stopped" ? "Stopped. The part that was processed is saved." : `Done: ${d.summary.frames} frames, ${d.summary.alerts} alert(s)`, "info", "✅");
  const rec = await (await fetch(`/api/runs/${encodeURIComponent(d.run)}`)).json();
  renderReport($("#report"), rec, true);
}

/* ------------------------------------------------------------------ overlay drawing */
const ov = $("#overlay"), octx = ov.getContext("2d");
function sizeCanvases() {
  if (typeof overlayDirty === "function") overlayDirty(300);
  const dpr = devicePixelRatio || 1;
  const r = $("#stageFrame").getBoundingClientRect();
  if (r.width) { ov.width = Math.round(r.width * dpr); ov.height = Math.round(r.height * dpr); }
  const tc = $("#timeline"), tr = tc.getBoundingClientRect();
  if (tr.width) { tc.width = Math.round(tr.width * dpr); tc.height = Math.round(tr.height * dpr); drawTimeline(); }
}
function contentRect() {           // where the (object-fit: contain) video picture sits inside the stage, in canvas px
  const W = ov.width, H = ov.height, size = S.meta?.size;
  if (!size) return null;
  const s = Math.min(W / size[0], H / size[1]);
  return { s, x: (W - size[0] * s) / 2, y: (H - size[1] * s) / 2 };
}
function rr(c, x, y, w, h, r) { c.beginPath(); c.roundRect ? c.roundRect(x, y, w, h, r) : c.rect(x, y, w, h); }
function drawOverlay(now) {
  const c = octx, W = ov.width, H = ov.height, dpr = devicePixelRatio || 1;
  c.clearRect(0, 0, W, H);
  const R = contentRect();
  if (!R || !S.live) return;
  const P = (x, y) => [R.x + x * R.s, R.y + y * R.s];
  drawScan(c, now, R);
  // zones
  for (const z of S.meta.zones || []) {
    if (z.id === "FULL_FRAME") continue;
    c.beginPath(); z.points.forEach(([x, y], i) => { const [px, py] = P(x, y); i ? c.lineTo(px, py) : c.moveTo(px, py); }); c.closePath();
    const g = c.createLinearGradient(0, R.y, 0, R.y + S.meta.size[1] * R.s);
    g.addColorStop(0, "rgba(255,176,32,.16)"); g.addColorStop(1, "rgba(255,138,0,.06)");
    c.fillStyle = g; c.fill();
    c.setLineDash([10 * dpr, 7 * dpr]); c.lineDashOffset = -(now / 40) % 1000; c.lineWidth = 2 * dpr; c.strokeStyle = "rgba(255,176,32,.9)"; c.stroke(); c.setLineDash([]);
    const [lx, ly] = P(...z.points[0]);
    c.font = `700 ${11 * dpr}px Segoe UI, sans-serif`; const tw = c.measureText(`⚠ ${z.id}`).width + 14 * dpr;
    rr(c, lx + 6 * dpr, ly + 6 * dpr, tw, 20 * dpr, 6 * dpr); c.fillStyle = "rgba(255,176,32,.92)"; c.fill();
    c.fillStyle = "#1a1103"; c.fillText(`⚠ ${z.id}`, lx + 13 * dpr, ly + 20 * dpr);
  }
  // PPE item boxes (thin, no labels)
  for (const it of S.live.items) {
    const [x1, y1] = P(it.box[0], it.box[1]), [x2, y2] = P(it.box[2], it.box[3]);
    c.strokeStyle = CLS_COL[it.cls]; c.globalAlpha = 0.55; c.lineWidth = 1.2 * dpr; c.setLineDash([3 * dpr, 3 * dpr]);
    c.strokeRect(x1, y1, x2 - x1, y2 - y1); c.setLineDash([]); c.globalAlpha = 1;
  }
  // workers (boxes ease toward the latest detection so the movement looks smooth)
  for (const [id, b] of S.boxes) {
    const age = now - b.seen;
    if (S.running && age > 700) { S.boxes.delete(id); continue; }
    const k = reduced ? 1 : 0.3;
    for (let i = 0; i < 4; i++) b.cur[i] += (b.target[i] - b.cur[i]) * k;
    const w = b.w, bad = w.helmet === "missing" || w.vest === "missing", ok = w.helmet === "ok" && w.vest === "ok";
    const col = bad ? COL.missing : ok ? COL.ok : COL.unknown;
    const fade = S.running ? clamp(1 - (age - 250) / 450, 0, 1) : 1, born = clamp((now - b.born) / 300, 0, 1);
    const [x1, y1] = P(b.cur[0], b.cur[1]), [x2, y2] = P(b.cur[2], b.cur[3]);
    const bw = x2 - x1, bh = y2 - y1, L = Math.min(bw, bh) * 0.24;
    c.globalAlpha = fade * born;
    if (w.alerted || (b.flash && now - b.flash < 1600)) {      // pulsing halo (a wide faint outline: much cheaper than shadowBlur)
      const pulse = 0.5 + 0.5 * Math.sin(now / 160);
      c.save(); c.globalAlpha *= 0.25 + 0.35 * pulse; c.strokeStyle = COL.missing; c.lineWidth = (6 + 6 * pulse) * dpr;
      c.strokeRect(x1 - 3 * dpr, y1 - 3 * dpr, bw + 6 * dpr, bh + 6 * dpr); c.restore();
    }
    c.fillStyle = col + (bad ? "22" : "12"); c.fillRect(x1, y1, bw, bh);
    c.strokeStyle = col; c.lineWidth = (bad ? 3 : 2.2) * dpr; c.lineCap = "round";
    c.beginPath();
    c.moveTo(x1, y1 + L); c.lineTo(x1, y1); c.lineTo(x1 + L, y1);
    c.moveTo(x2 - L, y1); c.lineTo(x2, y1); c.lineTo(x2, y1 + L);
    c.moveTo(x2, y2 - L); c.lineTo(x2, y2); c.lineTo(x2 - L, y2);
    c.moveTo(x1 + L, y2); c.lineTo(x1, y2); c.lineTo(x1, y2 - L);
    c.stroke();
    c.lineWidth = 1 * dpr; c.globalAlpha *= 0.35; c.strokeRect(x1, y1, bw, bh); c.globalAlpha = fade * born;
    // label pill: #id  helmet  vest  (+ timer)
    const fs = clamp(bw / 8, 10, 13) * dpr;
    c.font = `700 ${fs}px Segoe UI, sans-serif`;
    const parts = [[`#${id}`, "#ffffff"], [" ⛑", st(w.helmet)], [" 🦺", st(w.vest)]];
    let tw = parts.reduce((a, p) => a + c.measureText(p[0]).width, 0) + 16 * dpr;
    const timer = w.violation_s != null;
    if (timer) tw += 30 * dpr;
    const lh = fs + 10 * dpr, lx = x1, ly = Math.max(R.y + 2, y1 - lh - 4 * dpr);
    rr(c, lx, ly, tw, lh, 7 * dpr); c.fillStyle = "rgba(6,9,13,.86)"; c.fill();
    c.fillStyle = col; rr(c, lx, ly, 3.5 * dpr, lh, 2 * dpr); c.fill();
    let tx = lx + 9 * dpr;
    for (const [txt, cc] of parts) { c.fillStyle = cc; c.fillText(txt, tx, ly + lh / 2 + fs * 0.36); tx += c.measureText(txt).width; }
    if (timer) {
      const frac = clamp(w.violation_s / S.alertAfter, 0, 1), cx = lx + tw - 15 * dpr, cy = ly + lh / 2, rad = lh * 0.34;
      c.lineWidth = 3 * dpr; c.strokeStyle = "rgba(255,255,255,.15)"; c.beginPath(); c.arc(cx, cy, rad, 0, Math.PI * 2); c.stroke();
      c.strokeStyle = w.alerted ? COL.missing : COL.amber; c.beginPath(); c.arc(cx, cy, rad, -Math.PI / 2, -Math.PI / 2 + frac * Math.PI * 2); c.stroke();
    }
    if (w.alerted) {
      c.font = `800 ${fs * 0.9}px Segoe UI, sans-serif`; const aw = c.measureText("ALERT").width + 12 * dpr;
      rr(c, lx + tw + 4 * dpr, ly, aw, lh, 7 * dpr); c.fillStyle = COL.missing; c.fill();
      c.fillStyle = "#fff"; c.fillText("ALERT", lx + tw + 10 * dpr, ly + lh / 2 + fs * 0.32);
    }
    c.globalAlpha = 1;
  }
}
function drawScan(c, now, R) {             // cyan scan band sweeping down the picture while monitoring
  if (!S.running || reduced) return;
  const top = R.y, h = S.meta.size[1] * R.s, band = Math.min(140, h * 0.25), y = top + ((now / 3200) % 1) * (h + band) - band * 0.2;
  const g = c.createLinearGradient(0, y - band, 0, y);
  g.addColorStop(0, "rgba(56,189,248,0)"); g.addColorStop(0.75, "rgba(56,189,248,.10)"); g.addColorStop(1, "rgba(56,189,248,.32)");
  c.save(); c.beginPath(); c.rect(R.x, top, S.meta.size[0] * R.s, h); c.clip();
  c.fillStyle = g; c.fillRect(R.x, y - band, S.meta.size[0] * R.s, band);
  c.fillStyle = "rgba(56,189,248,.75)"; c.fillRect(R.x, y - 1, S.meta.size[0] * R.s, 1.5); c.restore();
}const st = (s) => (s === "ok" ? COL.ok : s === "missing" ? COL.missing : COL.unknown);
// redraw at most ~30 times a second, and only while something can change (a run, box easing, the zone dashes)
let lastDraw = 0, dirtyUntil = 0;
function loop(now) {
  if ((S.running || now < dirtyUntil) && now - lastDraw > 32) { drawOverlay(now); lastDraw = now; }
  requestAnimationFrame(loop);
}
function overlayDirty(ms = 1200) { dirtyUntil = performance.now() + ms; }
requestAnimationFrame(loop);

/* ------------------------------------------------------------------ timeline */
let tlQueued = false;
let tlLast = 0;
function scheduleTimeline() {             // at most 4 redraws a second while running
  if (tlQueued) return;
  tlQueued = true;
  setTimeout(() => requestAnimationFrame(() => { tlQueued = false; tlLast = performance.now(); drawTimeline(); }), Math.max(0, 250 - (performance.now() - tlLast)));
}
function drawTimeline() {
  const cv = $("#timeline"), c = cv.getContext("2d"), W = cv.width, H = cv.height, dpr = devicePixelRatio || 1;
  c.clearRect(0, 0, W, H);
  const tl = S.tl, padL = 54 * dpr, padR = 12 * dpr, top = 8 * dpr;
  const dur = tl?.dur || S.video?.seconds || 10;
  const X = (t) => padL + (t / dur) * (W - padL - padR);
  c.font = `${10.5 * dpr}px Segoe UI, sans-serif`;
  // grid + time axis
  const step = dur > 40 ? 10 : dur > 16 ? 5 : dur > 6 ? 2 : 1;
  c.strokeStyle = "rgba(255,255,255,.05)"; c.fillStyle = "#5b6777"; c.lineWidth = 1;
  for (let t = 0; t <= dur + 1e-6; t += step) { const x = X(t); c.beginPath(); c.moveTo(x, top); c.lineTo(x, H - 16 * dpr); c.stroke(); c.fillText(`${t}s`, x - 6 * dpr, H - 3 * dpr); }
  const areaH = 44 * dpr, areaY = top;
  c.fillStyle = "#8b97a8"; c.fillText("in view", 6 * dpr, areaY + 16 * dpr);
  if (!tl || !tl.samples.length) { c.fillStyle = "#5b6777"; c.fillText("Starts filling in when monitoring begins.", padL + 8 * dpr, areaY + areaH + 30 * dpr); return; }
  const maxN = Math.max(1, ...tl.samples.map((s) => s.n));
  const area = (key, col, fillA) => {
    c.beginPath(); c.moveTo(X(tl.samples[0].t), areaY + areaH);
    for (const s of tl.samples) c.lineTo(X(s.t), areaY + areaH - (s[key] / maxN) * (areaH - 4 * dpr));
    c.lineTo(X(tl.samples[tl.samples.length - 1].t), areaY + areaH); c.closePath();
    c.fillStyle = col + fillA; c.fill();
    c.beginPath(); tl.samples.forEach((s, i) => { const y = areaY + areaH - (s[key] / maxN) * (areaH - 4 * dpr); i ? c.lineTo(X(s.t), y) : c.moveTo(X(s.t), y); });
    c.strokeStyle = col; c.lineWidth = 1.5 * dpr; c.stroke();
  };
  area("n", "#38bdf8", "22"); area("v", "#ffb020", "33");
  // lanes: workers that had a violation
  const lanes = [...tl.workers.entries()].filter(([, r]) => r.viol.length).sort((a, b) => a[1].first - b[1].first).slice(-6);
  const laneY0 = areaY + areaH + 8 * dpr, laneH = Math.max(10 * dpr, Math.min(16 * dpr, (H - 22 * dpr - laneY0) / Math.max(1, lanes.length)));
  lanes.forEach(([id, r], i) => {
    const y = laneY0 + i * laneH;
    c.fillStyle = "#8b97a8"; c.fillText(`#${id}`, 6 * dpr, y + laneH * 0.72);
    c.strokeStyle = "rgba(255,255,255,.12)"; c.lineWidth = 2 * dpr;
    for (const [a, b] of r.seen) { c.beginPath(); c.moveTo(X(a), y + laneH / 2); c.lineTo(X(b), y + laneH / 2); c.stroke(); }
    for (const [a, b, al] of r.viol) {
      const g = c.createLinearGradient(X(a), 0, X(b), 0); g.addColorStop(0, "#ffb020"); g.addColorStop(1, al ? "#ff4d5e" : "#ffb020");
      c.fillStyle = g; rr(c, X(a), y + 2 * dpr, Math.max(2 * dpr, X(b) - X(a)), laneH - 4 * dpr, 4 * dpr); c.fill();
    }
  });
  if (!lanes.length) { c.fillStyle = "#5b6777"; c.fillText("No violations so far.", padL + 8 * dpr, laneY0 + 12 * dpr); }
  for (const a of tl.alerts) {          // alert markers
    const x = X(a.alert_time_s), i = lanes.findIndex(([id]) => id === a.worker_id), y = i >= 0 ? laneY0 + i * laneH + laneH / 2 : areaY + 6 * dpr;
    c.save(); c.translate(x, y); c.rotate(Math.PI / 4); c.fillStyle = "#ff4d5e"; c.shadowColor = "#ff4d5e"; c.shadowBlur = 8 * dpr;
    c.fillRect(-4 * dpr, -4 * dpr, 8 * dpr, 8 * dpr); c.restore();
  }
  const px = X(tl.t);                    // playhead
  c.strokeStyle = "#e8edf4"; c.lineWidth = 1.2 * dpr; c.beginPath(); c.moveTo(px, top); c.lineTo(px, H - 16 * dpr); c.stroke();
  c.fillStyle = "#e8edf4"; c.beginPath(); c.arc(px, top, 3 * dpr, 0, Math.PI * 2); c.fill();
  $("#tlInfo").innerHTML = `<span style="color:#38bdf8">■</span> workers in view <span style="color:#ffb020;margin-left:8px">■</span> open violations <span style="color:#ff4d5e;margin-left:8px">◆</span> alert`;
}

/* ------------------------------------------------------------------ run report */
function renderReport(box, rec, scroll) {
  const s = rec.summary, L = s.latency_ms || {};
  const lat = [["decode", "Decode", L.decode], ["detect", "Detect", L.detect], ["track", "Track + match", L.track_and_associate],
    ["logic", "Zone + timer", L.violation_logic], ["draw", "Draw + save", L.draw_and_write]].filter((x) => x[2]);
  const latSum = lat.reduce((a, x) => a + x[2].mean, 0);
  const short = s["events_without_alert_(shorter_than_threshold)"] ?? 0;
  const p = rec.extra?.params || {};
  box.hidden = false;
  box.innerHTML = `<div class="report-in">
    <div class="report-h"><div><h2>Run report</h2><p>${esc(rec.source)} · ${s.resolution[0]}×${s.resolution[1]} · ${p.model ? esc(p.model) + " · " : ""}${s.imgsz} px${p.zones !== undefined ? " · zones: " + esc(p.zones || "whole frame") : ""}${rec.extra?.stopped ? " · stopped early" : ""}</p></div>
      <div class="acts"><a class="btn" href="/runs/${encodeURIComponent(rec.name)}/alerts.csv" download>⬇ alerts.csv</a>
      <a class="btn" href="/runs/${encodeURIComponent(rec.name)}/run_summary.json" download>⬇ run_summary.json</a>
      ${rec.video_url ? `<a class="btn" href="${rec.video_url}" download>⬇ annotated video</a>` : ""}</div></div>
    <div class="tiles">
      ${tile("Video processed", s.video_seconds, 1, " s", `${s.frames} frames`, 0)}
      ${tile("Speed, end to end", s.end_to_end_fps, 1, " FPS", "measured on this computer", 1)}
      ${tile("Alerts", s.alerts, 0, "", `in ${s.video_seconds} s of video`, 2)}
      ${tile("Violation events", s.violation_events, 0, "", `${short} ended before the alert time`, 3)}
      ${tile("Peak memory", s.peak_memory_mb, 0, " MB", "whole Python process", 4)}
      ${tile("CPU use", s.cpu_percent_of_all_cores ?? 0, 0, "%", `of all ${navigator.hardwareConcurrency || ""} cores`.replace("all  ", "all "), 5)}
    </div>
    <div class="report-grid">
      <div class="panel">${rec.video_url ? `<video src="${rec.video_url}" controls playsinline muted loop autoplay></video>
        <p class="fine">Saved annotated video: track ID, H = helmet, V = vest (o = ok, m = missing, u = not sure); red = violation; orange = danger zone.</p>` :
        `<p class="empty">No browser video for this run.</p>`}</div>
      <div class="panel"><div class="panel-h"><span>Where the time goes</span><small>mean ms per frame</small></div>
        <div class="lat">${lat.map(([k]) => `<i style="background:${STEP_COL[k]}"></i>`).join("")}</div>
        <div class="lat-legend">${lat.map(([k, n, v]) => `<span><i style="background:${STEP_COL[k]}"></i>${n}<b>${v.mean.toFixed(1)}</b></span>`).join("")}
          <span style="grid-column:1/-1;border-top:1px solid var(--line);padding-top:6px">Whole frame (p95)<b>${L.whole_frame ? `${L.whole_frame.mean.toFixed(1)} (${L.whole_frame.p95.toFixed(1)})` : "—"}</b></span></div>
        <div class="panel-h" style="margin-top:16px"><span>Alerts</span><small>${rec.alerts.length} saved</small></div>
        ${rec.alerts.length ? `<table class="tbl"><thead><tr><th>Worker</th><th>Zone</th><th>Missing</th><th>Start</th><th>Alert</th></tr></thead><tbody>
          ${rec.alerts.map((a, i) => `<tr style="animation-delay:${i * 0.05}s"><td>#${a.worker_id}</td><td>${esc(a.zone_id)}</td><td>${a.missing.map((m) => `<span class="chip bad">${esc(m)}</span>`).join(" ")}</td><td>${a.violation_start_s.toFixed(1)} s</td><td>${a.alert_time_s.toFixed(1)} s</td></tr>`).join("")}
          </tbody></table>` : `<p class="empty">No alerts in this run.</p>`}
      </div>
    </div>
    ${rec.alerts.length ? `<div class="gallery">${rec.alerts.map((a, i) => `<figure class="shot" style="animation-delay:${i * 0.07}s" data-src="${a.snapshot_url}" data-cap="Worker #${a.worker_id} · ${esc(a.zone_id)} · no ${esc(a.missing.join(" + "))} · t = ${a.alert_time_s} s">
      <img src="${a.snapshot_url}" alt="" loading="lazy"><figcaption><b>Worker #${a.worker_id}</b> · no ${esc(a.missing.join(" + "))} · ${a.alert_time_s.toFixed(1)} s</figcaption></figure>`).join("")}</div>` : ""}
  </div>`;
  requestAnimationFrame(() => { $$(".lat i", box).forEach((i, k) => (i.style.width = `${(lat[k][2].mean / latSum) * 100}%`)); });
  $$(".tile b[data-to]", box).forEach((b) => tween(b, +b.dataset.to, { dur: 1100, dec: +b.dataset.dec, suffix: b.dataset.suf }));
  $$(".shot", box).forEach((f) => (f.onclick = () => lightbox(f.dataset.src, f.dataset.cap)));
  if (scroll) setTimeout(() => box.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" }), 250);
}
function tile(label, v, dec, suf, sub, i) {
  return `<div class="tile" style="animation-delay:${i * 0.06}s"><small>${label}</small><b data-to="${v ?? 0}" data-dec="${dec}" data-suf="${suf}">0${suf}</b><em>${sub}</em></div>`;
}

/* ------------------------------------------------------------------ image check */
let lastImg = null;
function renderFrames() {
  const box = $("#frames"); box.innerHTML = "";
  S.info.frames.forEach((f) => {
    const b = el("button", "", `<img loading="lazy" src="/api/frame-thumb/${encodeURIComponent(f)}" alt="">`);
    b.type = "button"; b.title = f;
    b.onclick = () => { $$("#frames button").forEach((x) => x.classList.remove("sel")); b.classList.add("sel"); detectImage({ frame: f }); };
    box.append(b);
  });
}
function rerunImage() { if (lastImg) detectImage(lastImg); }
async function detectImage(src) {
  lastImg = src;
  const fd = new FormData();
  if (src.file) fd.append("file", src.file); else fd.append("frame", src.frame);
  fd.append("model", S.imgModel); fd.append("imgsz", S.imgImgsz); fd.append("conf", $("#imgConf").value); fd.append("blur", $("#imgBlur").checked ? "1" : "0");
  const msg = $("#imgMsg"); msg.innerHTML = `<span class="spin"></span>Detecting…`; msg.classList.add("show");
  const r = await fetch("/api/detect", { method: "POST", body: fd }); const d = await r.json();
  msg.classList.remove("show");
  if (!r.ok) return toast(d.error || "Detection failed");
  const img = new Image();
  img.onload = () => animateBoxes(img, d);
  img.src = `data:image/jpeg;base64,${d.jpg}`;
  $("#imgMs").textContent = `${d.ms.toFixed(0)} ms on this computer`;
  const counts = S.info.classes.map((c, i) => [c, d.boxes.filter((b) => b.cls === i).length, i]);
  const mx = Math.max(1, ...counts.map((x) => x[1]));
  $("#imgCounts").innerHTML = counts.map(([c, n, i]) => `<div class="cnt"><span><i style="background:${CLS_COL[i]}"></i>${CLS_LABEL[c]}</span><span class="bar"><i style="background:${CLS_COL[i]}" data-w="${(n / mx) * 100}"></i></span><b>${n}</b></div>`).join("");
  requestAnimationFrame(() => $$("#imgCounts .bar i").forEach((i) => (i.style.width = i.dataset.w + "%")));
}
function animateBoxes(img, d) {
  const cv = $("#imgCanvas"), c = cv.getContext("2d");
  cv.width = img.width; cv.height = img.height;
  $("#imgFrame").classList.add("has");
  const s = d.scale, t0 = performance.now(), lw = Math.max(2, img.width / 420);
  const order = d.boxes.map((b, i) => ({ ...b, i })).sort((a, b) => a.box[1] - b.box[1]);
  const frame = (now) => {
    c.drawImage(img, 0, 0);
    let more = false;
    order.forEach((b, k) => {
      const p = reduced ? 1 : clamp((now - t0 - k * 45) / 500, 0, 1); if (p < 1) more = true; if (p <= 0) return;
      const e = 1 - Math.pow(1 - p, 3), [x1, y1, x2, y2] = b.box.map((v) => v * s), w = x2 - x1, h = y2 - y1, col = CLS_COL[b.cls];
      c.save(); c.globalAlpha = e; c.strokeStyle = col; c.lineWidth = lw; c.shadowColor = col; c.shadowBlur = 10 * (1 - e) + 2;
      const per = 2 * (w + h) * e; c.setLineDash([per, 1e6]); c.strokeRect(x1, y1, w, h); c.setLineDash([]);
      c.fillStyle = col + "14"; c.fillRect(x1, y1, w, h);
      if (p > 0.6) {
        const fs = Math.max(11, img.width / 95); c.font = `700 ${fs}px Segoe UI, sans-serif`;
        const t = `${CLS_LABEL[b.name]} ${(b.score * 100).toFixed(0)}%`, tw = c.measureText(t).width + 10;
        c.shadowBlur = 0; c.fillStyle = col; rr(c, x1, Math.max(0, y1 - fs - 8), tw, fs + 7, 4); c.fill();
        c.fillStyle = b.cls === 0 || b.cls === 1 || b.cls === 3 ? "#071016" : "#fff"; c.fillText(t, x1 + 5, Math.max(fs, y1 - 6));
      }
      c.restore();
    });
    if (more) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

/* ------------------------------------------------------------------ history */
async function loadRuns() {
  const box = $("#runs"); box.innerHTML = `<div class="skeleton" style="height:220px"></div><div class="skeleton" style="height:220px"></div><div class="skeleton" style="height:220px"></div>`;
  const runs = await (await fetch("/api/runs")).json();
  if (!runs.length) { box.innerHTML = `<p class="empty">No runs yet. Start one in Live monitor.</p>`; return; }
  box.innerHTML = "";
  runs.forEach((r, i) => {
    const vid = S.info.videos.find((v) => v.name === r.source);
    const thumb = r.thumb || (vid ? `/api/thumb/${encodeURIComponent(vid.id)}` : "");
    const when = r.when.replace(/^(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)$/, "$3.$2.$1 · $4:$5");
    const b = el("button", "run", `<div class="th">${thumb ? `<img src="${thumb}" alt="" loading="lazy">` : ""}<span class="ab badge">${r.alerts} alert${r.alerts === 1 ? "" : "s"}</span></div>
      <div class="bd"><b>${esc(r.source.replace(/^pexels_\d+_/, "").replace(/_/g, " ").replace(/\.\w+$/, ""))}</b><small>${when}</small>
      <div class="row"><span>${r.seconds} s</span><span>${r.fps} FPS</span>${r.video_url ? "<span>▶ video</span>" : ""}</div></div>`);
    b.style.animationDelay = `${i * 0.04}s`;
    b.onclick = async () => { const rec = await (await fetch(`/api/runs/${encodeURIComponent(r.name)}`)).json(); renderReport($("#histReport"), rec, true); };
    box.append(b);
  });
}

/* ------------------------------------------------------------------ about (numbers read from the project's result files) */
function renderAbout() {
  const m = S.info.measured || {};
  if (m.accuracy) {
    const a = m.accuracy, r = a.recall_at_P085;
    $("#accNote").textContent = `YOLO11s · ${a.imgsz} px · ${a.test_images} test photos · recall at precision ≥ 0.85`;
    $("#accBars").innerHTML = Object.keys(r).map((k, i) => `<div class="cnt"><span><i style="background:${CLS_COL[i]}"></i>${CLS_LABEL[k]}</span>
      <span class="bar"><i style="background:${CLS_COL[i]}" data-w="${r[k] * 100}"></i></span><b>${r[k].toFixed(2)}</b></div>`).join("") +
      `<p class="fine">mAP@0.5 = ${a.mAP50.toFixed(3)}. Missing helmets are the hardest class: about 6 in 10 are found at this precision.</p>`;
  } else $("#accBars").innerHTML = `<p class="empty">Result file not found.</p>`;
  const tiles = [];
  const e = m.end_to_end;
  if (e) {
    tiles.push(["End to end", `${e.end_to_end_fps} FPS`, `one ${e.resolution[1]}p video`]);
    tiles.push(["Detector", `${e.latency_ms.detect.mean.toFixed(0)} ms`, "per frame, mean"]);
    tiles.push(["Peak memory", `${Math.round(e.peak_memory_mb)} MB`, "whole process"]);
    tiles.push(["CPU use", `${Math.round(e.cpu_percent_of_all_cores)}%`, "of all cores"]);
  }
  const v544 = (m.variants || []).find((v) => v.name === "PT 544 px"), v640 = (m.variants || []).find((v) => v.name === "PT 640 px");
  if (v544 && v640) tiles.push(["544 vs 640 px", `${(v640.ms / v544.ms).toFixed(2)}× faster`, `no-helmet recall ${((v544.no_helmet - v640.no_helmet) * 100).toFixed(1)} pts`]);
  $("#spdNote").textContent = "laptop CPU (AMD Ryzen 5 7430U), no GPU";
  $("#spdTiles").innerHTML = tiles.length ? tiles.map(([a, b, c]) => `<div><small>${a}</small><b>${b}</b><small>${c}</small></div>`).join("") : `<p class="empty">Result files not found.</p>`;
  const io = new IntersectionObserver((ents) => ents.forEach((en) => { if (en.isIntersecting) { $$(".bar i", en.target).forEach((i) => (i.style.width = i.dataset.w + "%")); io.unobserve(en.target); } }));
  io.observe($("#accBars"));
}

boot();
