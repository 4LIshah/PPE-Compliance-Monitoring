/* Hard Hat Heroes presentation. Plain JS, no libraries, works offline (file:// too).
   Real data: window.DATA (assets/data/data.js) = threshold sweep + demo photo detections + live alerts.
   Report numbers below are copied from docs/report/Final_Report.html (tables II-IX). */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const NS = "http://www.w3.org/2000/svg";
  const D = window.DATA;
  const COL = { person: "#3a86ff", helmet: "#10b981", no_helmet: "#ef476f", vest: "#14b8a6", no_vest: "#ff8a3d" };
  const stage = $("#stage");
  const slides = $$(".slide");
  let cur = 0;

  function svgEl(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  /* ---------------- scaling ---------------- */
  function fit() {
    const s = Math.min(innerWidth / 1280, innerHeight / 720) * 0.97;
    stage.style.transform = `scale(${s})`;
    stage.style.setProperty("--sc", `scale(${s})`);
  }
  addEventListener("resize", fit); fit();

  /* ---------------- toast + mascot ---------------- */
  let toastT;
  function toast(msg, ms = 2600) {
    const t = $("#toast"); t.innerHTML = msg; t.classList.add("show");
    clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove("show"), ms);
  }
  let bubT;
  function say(msg, ms = 5200) {
    const b = $("#bubble"); b.innerHTML = msg; b.classList.add("show");
    clearTimeout(bubT); bubT = setTimeout(() => b.classList.remove("show"), ms);
  }

  /* ---------------- crane progress + navigation ---------------- */
  const rail = $("#rail");
  slides.forEach((s, i) => { const d = document.createElement("i"); d.style.left = (i / (slides.length - 1) * 100) + "%"; rail.appendChild(d); });
  const hooks = {};

  function go(n, dir) {
    n = Math.max(0, Math.min(slides.length - 1, n));
    if (n === cur && slides[cur].classList.contains("active")) return;
    const old = slides[cur];
    old.classList.remove("active");
    if (hooks[old.id] && hooks[old.id].leave) hooks[old.id].leave();
    dir = dir || (n >= cur ? 1 : -1);
    cur = n;
    const s = slides[cur];
    s.classList.toggle("back", dir < 0);
    void s.offsetWidth; s.classList.add("active");
    const hook = $("#hook"); hook.style.left = (40 + cur / (slides.length - 1) * 1200) + "px";
    $("#hookTag").textContent = (cur + 1) + " · " + s.dataset.title;
    hook.classList.remove("swing"); void hook.offsetWidth; hook.classList.add("swing");
    $$("#rail i").forEach((d, i) => d.classList.toggle("done", i <= cur));
    if (hooks[s.id] && hooks[s.id].enter) hooks[s.id].enter(dir);
    if (s.dataset.tip) say(s.dataset.tip);
    history.replaceState(null, "", "#" + (cur + 1));
    closeOverlays();
  }
  function next() { const h = hooks[slides[cur].id]; if (h && h.next && h.next()) return; go(cur + 1, 1); }
  function prev() { const h = hooks[slides[cur].id]; if (h && h.prev && h.prev()) return; go(cur - 1, -1); }

  function closeOverlays() { $$(".overlay").forEach(o => o.classList.remove("show")); $("#lightbox").classList.remove("show"); }
  function toggleOverlay(id) { const o = $(id); const on = !o.classList.contains("show"); closeOverlays(); if (on) o.classList.add("show"); }

  // site map
  const mapGrid = $("#mapGrid");
  slides.forEach((s, i) => {
    const b = document.createElement("div"); b.className = "bld";
    b.innerHTML = `<b>${["🏁", "😟", "🏭", "🖼️", "🧲", "⏱️", "🕵️", "🧠", "🥊", "🎚️", "🏎️", "🌦️", "🖥️", "🎬", "📋", "🎉"][i] || "🏗️"}</b><span>${i + 1}. ${s.dataset.title}</span>`;
    b.onclick = () => go(i); mapGrid.appendChild(b);
  });
  function refreshMap() { $$("#mapGrid .bld").forEach((b, i) => b.classList.toggle("cur", i === cur)); }

  /* ---------------- keyboard + easter eggs ---------------- */
  const konami = ["arrowup", "arrowup", "arrowdown", "arrowdown", "arrowleft", "arrowright", "arrowleft", "arrowright", "b", "a"];
  let kpos = 0, typed = "", letterT;
  document.addEventListener("keydown", e => {
    const k = e.key.toLowerCase();
    kpos = (k === konami[kpos]) ? kpos + 1 : (k === konami[0] ? 1 : 0);
    if (kpos === konami.length) { kpos = 0; partyMode(); return; }
    if (kpos >= 5 && (k === "arrowleft" || k === "arrowright")) return; // mid-Konami: don't change slides
    if (k.length === 1) {
      typed = (typed + k).slice(-12);
      if (typed.endsWith("helmet")) { document.body.classList.toggle("helmet-cursor"); toast(document.body.classList.contains("helmet-cursor") ? "⛑️ Helmet cursor ON. Safety first, even for mice." : "⛑️ Helmet cursor off."); typed = ""; return; }
      if (typed.endsWith("orange")) { orangeJoke(); typed = ""; return; }
    }
    if (e.target.tagName === "INPUT") return;
    if (["arrowright", " ", "pagedown", "enter"].includes(k)) { e.preventDefault(); next(); }
    else if (["arrowleft", "pageup", "backspace"].includes(k)) { e.preventDefault(); prev(); }
    else if (k === "home") go(0); else if (k === "end") go(slides.length - 1);
    else if (k === "?") toggleOverlay("#help");
    else if (k === "escape") closeOverlays();
    // single letters wait a moment, so typing a secret word ("helmet") doesn't trigger them
    else if ((k === "m" || k === "f") && !e.ctrlKey && !e.altKey) {
      clearTimeout(letterT);
      letterT = setTimeout(() => { if (k === "m") { toggleOverlay("#map"); refreshMap(); } else fireDrill(); }, 450);
      return;
    }
    if (k.length === 1) clearTimeout(letterT);
  });
  // swipe / click navigation helpers
  let tx = null;
  stage.addEventListener("touchstart", e => { tx = e.touches[0].clientX; }, { passive: true });
  stage.addEventListener("touchend", e => { if (tx === null) return; const dx = e.changedTouches[0].clientX - tx; if (Math.abs(dx) > 60) (dx < 0 ? next : prev)(); tx = null; });

  function rainHats(n = 26) {
    for (let i = 0; i < n; i++) {
      const h = document.createElement("img"); h.src = "assets/img/hat.svg"; h.className = "rainhat";
      h.style.left = (Math.random() * 1230) + "px"; h.style.animationDelay = (Math.random() * 2.2) + "s"; h.style.width = (36 + Math.random() * 36) + "px";
      stage.appendChild(h); setTimeout(() => h.remove(), 5200);
    }
  }
  function partyMode() {
    document.body.classList.add("party"); rainHats(40);
    toast("🎉 KONAMI! Safety party: helmets for everyone!", 4000);
    say("You found the Konami code! 🕺 Helmets on, dance floor open.");
    setTimeout(() => document.body.classList.remove("party"), 6000);
  }
  function fireDrill() {
    document.body.classList.add("drill"); $("#siren").style.display = "block";
    toast("🚨 FIRE DRILL! … just kidding. Everyone had their helmet on. 😅", 3000);
    setTimeout(() => { document.body.classList.remove("drill"); $("#siren").style.display = "none"; }, 1800);
  }
  function orangeJoke() {
    toast("🦺 Careful! Our model may think you're <b>not wearing a vest</b>. (It confuses orange vests, slide 14.)", 4200);
    $$("h2, h3").forEach(h => { h.classList.remove("orangevest"); void h.offsetWidth; h.classList.add("orangevest"); });
  }
  // Hattie: click shows tip; 5 quick clicks = cool mode
  const jokes = ["Why did the helmet get promoted? It always had a good head on its shoulders. ⛑️", "I'm not bossy, I'm just <b>hard-headed</b>.", "Fun fact: 1 frame of YOLO11s takes ~100 ms on this laptop. I take 0 ms to look cool.", "Safety vest + helmet = full combo. 🦺⛑️ x2 bonus!"];
  let clicks = [], cool = false, jk = 0;
  $("#mascot").addEventListener("click", () => {
    const m = $("#mascot"); m.classList.remove("bonk"); void m.getBoundingClientRect(); m.classList.add("bonk");
    const now = Date.now(); clicks = clicks.filter(t => now - t < 1800); clicks.push(now);
    if (clicks.length >= 5) { clicks = []; cool = !cool; m.classList.toggle("cool", cool); say(cool ? "😎 Cool mode unlocked. Safety is cool. Also: " + jokes[jk++ % jokes.length] : "Okay, shades off. Back to work! 👷"); return; }
    say(cool ? jokes[jk++ % jokes.length] : (slides[cur].dataset.tip || "Hi!"));
  });

  // lightbox for zoomable pictures
  document.addEventListener("click", e => {
    const z = e.target.closest(".zoomable"); if (!z) return;
    $("#lightbox img").src = z.src; $("#lightbox").classList.add("show");
  });
  $("#lightbox").onclick = () => $("#lightbox").classList.remove("show");

  /* ---------------- demo photo helpers ---------------- */
  const clean = D.demo.conditions.clean;
  const AR = clean.h / clean.w, VW = 1000, VH = Math.round(1000 * AR);
  $$(".photo svg").forEach(s => { s.setAttribute("viewBox", `0 0 ${VW} ${VH}`); s.setAttribute("preserveAspectRatio", "none"); });
  const px = b => [b[0] * VW, b[1] * VH, b[2] * VW, b[3] * VH];

  function drawBox(svg, d, opt = {}) {
    const [x1, y1, x2, y2] = px(d.box); const c = opt.color || COL[d.cls];
    const g = svgEl("g", { class: opt.anim === false ? "" : "fadein" }, svg);
    svgEl("rect", { x: x1, y: y1, width: x2 - x1, height: y2 - y1, rx: 6, fill: opt.fill || "none", stroke: c, "stroke-width": opt.sw || 5,
      "stroke-dasharray": d.cls === "person" && !opt.solid ? "14 8" : "", class: opt.anim === false ? "" : "box-draw" }, g);
    if (opt.label !== false) {
      const txt = opt.text || `${d.cls} ${d.conf != null ? d.conf.toFixed(2) : ""}`;
      const w = txt.length * 13 + 14, ly = d.cls === "person" ? y2 - 2 : y1 - 4;
      const lyy = d.cls === "person" ? Math.min(VH - 4, y2) : Math.max(30, y1);
      svgEl("rect", { x: x1, y: (d.cls === "person" ? lyy - 30 : lyy - 30), width: w, height: 30, rx: 6, fill: c }, g);
      const t = svgEl("text", { x: x1 + 7, y: lyy - 9, fill: "#fff", "font-size": 22, "font-weight": 800, "font-family": "Segoe UI, sans-serif" }, g); t.textContent = txt;
      void ly;
    }
    return g;
  }

  /* association: same rule as ppe_monitor/association.py */
  const CFG = { min_containment: 0.5, head_band: [0, 0.40], torso_band: [0.10, 0.85], head_expand_top: 0.15 };
  const HEAD = ["helmet", "no_helmet"];
  function inter(a, b) { const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]); const h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]); return Math.max(0, w) * Math.max(0, h); }
  function pairScore(item, cls, p) {
    const pw = p[2] - p[0], ph = p[3] - p[1];
    const exp = [p[0], p[1] - CFG.head_expand_top * ph, p[2], p[3]];
    const area = Math.max(1e-9, (item[2] - item[0]) * (item[3] - item[1]));
    const cont = inter(item, exp) / area;
    const cx = (item[0] + item[2]) / 2, cy = (item[1] + item[3]) / 2;
    const relY = (cy - p[1]) / ph, relX = (cx - p[0]) / pw;
    let [lo, hi] = HEAD.includes(cls) ? CFG.head_band : CFG.torso_band;
    if (HEAD.includes(cls)) lo -= CFG.head_expand_top;
    const inBand = relY >= lo && relY <= hi;
    const centred = Math.max(0, 1 - 2 * Math.abs(relX - 0.5));
    const score = (cont < CFG.min_containment || !inBand) ? 0 : cont * (0.5 + 0.5 * centred);
    return { cont, inBand, centred, score };
  }
  function associate(persons, items) { // persons, items: {cls,conf,box(px)}
    const out = persons.map(() => ({ head: null, torso: null }));
    const cand = [];
    items.forEach((it, i) => persons.forEach((p, j) => { const s = pairScore(it.pbox, it.cls, p.pbox).score; if (s > 0) cand.push([s * it.conf, i, j]); }));
    cand.sort((a, b) => b[0] - a[0]);
    const used = new Set();
    for (const [, i, j] of cand) {
      if (used.has(i)) continue;
      const slot = HEAD.includes(items[i].cls) ? "head" : "torso";
      if (!out[j][slot]) { out[j][slot] = i; used.add(i); }
    }
    return out;
  }
  const persons = clean.dets.filter(d => d.cls === "person" && d.conf >= 0.25).map(d => ({ ...d, pbox: px(d.box) }));
  const items = clean.dets.filter(d => d.cls !== "person").map(d => ({ ...d, pbox: px(d.box) }));
  const assoc = associate(persons, items);
  // sanity check against the Python result stored in data.js
  const pyOK = JSON.stringify(assoc.map(a => [a.head == null ? null : items[a.head].cls, a.torso == null ? null : items[a.torso].cls]))
    === JSON.stringify(clean.assoc.map(a => [a.head, a.torso]));
  window.__assocMatchesPython = pyOK;

  /* ---------------- slide 1: title ---------------- */
  let caught = 0;
  hooks["s-title"] = {
    enter() {
      const hero = $("#hero"); $$(".fallhat", hero).forEach(h => h.remove());
      for (let i = 0; i < 9; i++) {
        const h = document.createElement("img"); h.src = "assets/img/hat.svg"; h.className = "fallhat"; h.title = "catch me";
        h.style.left = (Math.random() * 90) + "%"; h.style.animationDuration = (5 + Math.random() * 5) + "s"; h.style.animationDelay = (-Math.random() * 8) + "s";
        h.onclick = () => { caught++; h.style.visibility = "hidden"; setTimeout(() => h.style.visibility = "", 900);
          if (caught === 10) { toast("🏆 Hard Hat Collector! You caught 10 helmets.", 3500); rainHats(20); } else if (caught < 10) toast(`⛑️ ${caught} / 10 caught`, 900); };
        hero.appendChild(h);
      }
    }
  };

  /* ---------------- slide 2: problem ---------------- */
  let spamT;
  hooks["s-problem"] = {
    enter() {
      const wall = $("#camwall"); wall.innerHTML = "";
      for (let i = 0; i < 9; i++) {
        const c = document.createElement("div"); c.className = "cam";
        for (let k = 0; k < 2; k++) { const w = document.createElement("div"); const bad = Math.random() < .35; w.className = "w " + (bad ? "bad" : "hat"); w.style.animationDuration = (3 + Math.random() * 4) + "s"; w.style.animationDelay = (-Math.random() * 5) + "s"; c.appendChild(w); }
        wall.appendChild(c);
      }
      clearInterval(spamT);
      spamT = setInterval(() => {
        const cams = $$(".cam", wall); const c = cams[Math.floor(Math.random() * cams.length)];
        c.classList.remove("flash"); void c.offsetWidth; c.classList.add("flash");
        const s = document.createElement("div"); s.className = "spam"; s.textContent = "⚠ NO HELMET!"; s.style.left = (c.offsetLeft + 20) + "px"; s.style.top = (c.offsetTop + 30) + "px";
        wall.style.position = "relative"; wall.appendChild(s); setTimeout(() => s.remove(), 1500);
      }, 380);
    },
    leave() { clearInterval(spamT); }
  };

  /* ---------------- slide 3: pipeline belt ---------------- */
  const ST = [
    ["🎞️", "Video in", "camera / file", "A camera stream or a recorded clip, read frame by frame with OpenCV (decoding: ~2.6 ms per 1080p frame)."],
    ["🔎", "Detect", "YOLO11s", "The fine-tuned YOLO11s finds 5 classes: person, helmet, no_helmet, vest, no_vest. People are kept from confidence 0.10 (the tracker likes weak boxes too), PPE boxes from 0.25. This step takes over 95% of the time (~104 ms at 544 px)."],
    ["🧲", "Match", "PPE → person", "Each helmet / vest box is given to the right person with a box-overlap rule (try it on slide 5!). One head item and one torso item per person."],
    ["🆔", "Track", "ByteTrack", "ByteTrack gives every worker an ID that stays the same across frames (a lost track is kept for 50 frames = 2 s). Each worker's status is a vote over the last 15 frames, so one bad frame doesn't flip it."],
    ["⏱️", "Zone + timer", "3 s rule", "If a worker's feet are inside a danger-zone polygon and they are missing PPE, a timer runs. Gaps under 1 s don't reset it. At 3 s → alert (play with it on slide 6)."],
    ["🚨", "Alert + blur", "one per event", "ONE alert per worker per event: track ID, zone, missing item, times and a snapshot with faces blurred. Saved to alerts.jsonl / alerts.csv, deleted after 30 days."]
  ];
  let pstep = 0;
  const belt = $("#belt");
  ST.forEach((s, i) => {
    const d = document.createElement("div"); d.className = "station"; d.style.left = (20 + i * 192) + "px";
    d.innerHTML = `<div class="ico">${s[0]}</div><div class="lbl">${s[1]}<small>${s[2]}</small></div>`;
    d.onclick = () => setP(i); belt.appendChild(d);
  });
  function setP(i) {
    pstep = i;
    $("#parcel").style.left = (20 + i * 192 + 79 - 23) + "px";
    $$(".station", belt).forEach((s, k) => s.classList.toggle("lit", k === i));
    $("#pinfo").innerHTML = `<h3>${ST[i][0]} ${i + 1}. ${ST[i][1]}</h3><p>${ST[i][3]}</p>`;
    if (i === ST.length - 1) $("#parcel").textContent = "🚨"; else $("#parcel").textContent = "🎞️";
  }
  hooks["s-pipeline"] = {
    enter(dir) { setP(dir < 0 ? ST.length - 1 : 0); },
    next() { if (pstep < ST.length - 1) { setP(pstep + 1); return true; } return false; },
    prev() { if (pstep > 0) { setP(pstep - 1); return true; } return false; }
  };

  /* ---------------- slide 4: real frame walkthrough ---------------- */
  let fstep = 0;
  const fsvg = $("#frameSvg"), fphoto = $("#framePhoto");
  $("#frameSrc").textContent = `Photo: ${D.demo.source} (one of the 196 clean test photos). Boxes: ${D.demo.model}, real output.`;
  function renderFrame() {
    fsvg.innerHTML = ""; $$(".blurpatch", fphoto).forEach(b => b.remove());
    $$("#frameSteps .step").forEach((s, i) => { s.classList.toggle("on", i === fstep); s.classList.toggle("done", i < fstep); });
    if (fstep >= 1) {
      const anim = fstep === 1;
      persons.forEach(p => drawBox(fsvg, p, { anim, label: fstep < 3 }));
      items.forEach(it => drawBox(fsvg, it, { anim, label: fstep < 4 }));
    }
    if (fstep >= 2) {
      assoc.forEach((a, j) => {
        const p = persons[j].pbox, hx = (p[0] + p[2]) / 2, hy = p[1] + (p[3] - p[1]) * 0.18;
        ["head", "torso"].forEach(slot => {
          if (a[slot] == null) return; const it = items[a[slot]].pbox; const cx = (it[0] + it[2]) / 2, cy = (it[1] + it[3]) / 2;
          svgEl("line", { x1: cx, y1: cy, x2: hx, y2: slot === "head" ? hy : p[1] + (p[3] - p[1]) * .45, stroke: "#24324a", "stroke-width": 5, "stroke-dasharray": "6 6", class: "fadein" }, fsvg);
          svgEl("circle", { cx, cy, r: 9, fill: "#fff", stroke: "#24324a", "stroke-width": 4 }, fsvg);
        });
      });
    }
    if (fstep >= 3) {
      assoc.forEach((a, j) => {
        const p = persons[j].pbox;
        const h = a.head == null ? "?" : (items[a.head].cls === "helmet" ? "✔" : "✘"), v = a.torso == null ? "?" : (items[a.torso].cls === "vest" ? "✔" : "✘");
        const bad = h === "✘" || v === "✘";
        svgEl("rect", { x: p[0], y: p[1], width: p[2] - p[0], height: p[3] - p[1], rx: 8, fill: bad ? "rgba(239,71,111,.10)" : "rgba(16,185,129,.10)", stroke: bad ? "#ef476f" : "#10b981", "stroke-width": 7, class: "fadein" }, fsvg);
        const txt = `#${j + 1}  H${h}  V${v}`; const w = txt.length * 16 + 18;
        const bx = Math.min(VW - w - 4, Math.max(4, (p[0] + p[2]) / 2 - w / 2)), by = Math.min(VH - 50, p[3] - 50);
        svgEl("rect", { x: bx, y: by, width: w, height: 42, rx: 12, fill: bad ? "#ef476f" : "#10b981", class: "fadein" }, fsvg);
        const t = svgEl("text", { x: bx + 10, y: by + 30, fill: "#fff", "font-size": 30, "font-weight": 900, "font-family": "Segoe UI, sans-serif", class: "fadein" }, fsvg); t.textContent = txt;
      });
    }
    if (fstep >= 4) {
      const W = fphoto.clientWidth, H = fphoto.clientHeight;
      const patch = (b) => { const d = document.createElement("div"); d.className = "blurpatch fadein"; d.style.left = (b[0] / VW * W) + "px"; d.style.top = (b[1] / VH * H) + "px"; d.style.width = ((b[2] - b[0]) / VW * W) + "px"; d.style.height = ((b[3] - b[1]) / VH * H) + "px";
        if (document.body.classList.contains("shot")) { // headless PDF export can't draw backdrop-filter: blur a copy of the photo instead
          const im = fphoto.querySelector("img"); d.style.backdropFilter = "none"; d.style.overflow = "hidden";
          d.innerHTML = `<div style="position:absolute;inset:-12px;background:url('${im.src}') ${-(b[0] / VW * W) + 12}px ${-(b[1] / VH * H) + 12}px / ${W}px ${H}px;filter:blur(9px)"></div>`;
        }
        fphoto.appendChild(d); };
      persons.forEach(p => patch([p.pbox[0], p.pbox[1], p.pbox[2], p.pbox[1] + (p.pbox[3] - p.pbox[1]) * 0.25]));
      items.filter(i => HEAD.includes(i.cls)).forEach(i => patch(i.pbox));
    }
  }
  $$("#frameSteps .step").forEach(s => s.onclick = () => { fstep = +s.dataset.i; renderFrame(); });
  hooks["s-frame"] = {
    enter(dir) { fstep = dir < 0 ? 4 : 0; setTimeout(renderFrame, 30); },
    next() { if (fstep < 4) { fstep++; renderFrame(); return true; } return false; },
    prev() { if (fstep > 0) { fstep--; renderFrame(); return true; } return false; }
  };

  /* ---------------- slide 5: matching demo ---------------- */
  const msvg = $("#matchSvg");
  let mItem = "helmet", mbox = null, dragOff = null;
  function startBox() { const src = items.find(i => i.cls === mItem) || items.find(i => (mItem === "helmet" ? HEAD : ["vest", "no_vest"]).includes(i.cls)); return src.pbox.slice(); }
  function svgPoint(svg, ev) { const p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY; return p.matrixTransform(svg.getScreenCTM().inverse()); }
  function renderMatch() {
    msvg.innerHTML = "";
    const res = persons.map(p => pairScore(mbox, mItem, p.pbox));
    let win = -1, best = 0; res.forEach((r, j) => { if (r.score > best) { best = r.score; win = j; } });
    persons.forEach((p, j) => {
      const b = p.pbox, ph = b[3] - b[1];
      const lo = mItem === "helmet" ? CFG.head_band[0] - CFG.head_expand_top : CFG.torso_band[0], hi = mItem === "helmet" ? CFG.head_band[1] : CFG.torso_band[1];
      svgEl("rect", { x: b[0], y: b[1] + lo * ph, width: b[2] - b[0], height: (hi - lo) * ph, fill: j === win ? "rgba(16,185,129,.16)" : "rgba(58,134,255,.07)" }, msvg);
      svgEl("rect", { x: b[0], y: b[1], width: b[2] - b[0], height: ph, rx: 6, fill: "none", stroke: j === win ? "#10b981" : "#3a86ff", "stroke-width": j === win ? 8 : 4, "stroke-dasharray": j === win ? "" : "14 8" }, msvg);
      const t = svgEl("text", { x: b[0] + 10, y: b[1] + 52, fill: "#fff", "font-size": 50, "font-weight": 900, stroke: "#24324a", "stroke-width": 1.5, "font-family": "Segoe UI" }, msvg); t.textContent = "P" + (j + 1);
    });
    if (win >= 0) { const b = persons[win].pbox; svgEl("line", { x1: (mbox[0] + mbox[2]) / 2, y1: (mbox[1] + mbox[3]) / 2, x2: (b[0] + b[2]) / 2, y2: (b[1] + b[3]) / 2, stroke: "#10b981", "stroke-width": 6, "stroke-dasharray": "10 8" }, msvg); }
    const g = svgEl("g", { class: "drag" }, msvg);
    svgEl("rect", { x: mbox[0], y: mbox[1], width: mbox[2] - mbox[0], height: mbox[3] - mbox[1], rx: 6, fill: "rgba(255,201,60,.35)", stroke: "#24324a", "stroke-width": 5, "stroke-dasharray": "10 6" }, g);
    const t = svgEl("text", { x: (mbox[0] + mbox[2]) / 2, y: (mbox[1] + mbox[3]) / 2 + 14, "text-anchor": "middle", "font-size": 40 }, g); t.textContent = mItem === "helmet" ? "⛑️" : "🦺";
    g.addEventListener("pointerdown", ev => { const p = svgPoint(msvg, ev); dragOff = [p.x - mbox[0], p.y - mbox[1]]; msvg.setPointerCapture(ev.pointerId); });
    $("#matchScores").innerHTML = `<h3>Scores (live)</h3>` + res.map((r, j) => `<div class="pscore"><b>P${j + 1}</b><div class="meter"><i style="width:${Math.min(100, r.score * 100)}%;background:${j === win ? "var(--green)" : "var(--blue)"}"></i></div><span class="mono">${r.score.toFixed(2)}</span></div>
      <div class="tiny" style="margin:-4px 0 6px 100px">inside ${(r.cont * 100).toFixed(0)}% ${r.cont >= .5 ? "✔" : "✘"} · band ${r.inBand ? "✔" : "✘"} · centred ${(r.centred * 100).toFixed(0)}%</div>`).join("")
      + `<div class="winner" style="margin-top:6px">${win >= 0 ? `➡️ goes to <span style="color:var(--green)">P${win + 1}</span>` : "🤷 nobody: the item is ignored"}</div>`;
  }
  msvg.addEventListener("pointermove", ev => { if (!dragOff) return; const p = svgPoint(msvg, ev); const w = mbox[2] - mbox[0], h = mbox[3] - mbox[1]; mbox = [p.x - dragOff[0], p.y - dragOff[1], p.x - dragOff[0] + w, p.y - dragOff[1] + h]; renderMatch(); });
  msvg.addEventListener("pointerup", () => { dragOff = null; });
  $$("#s-match .chip").forEach(c => c.onclick = () => { $$("#s-match .chip").forEach(x => x.classList.toggle("on", x === c)); mItem = c.dataset.item; mbox = startBox(); renderMatch(); });
  $("#matchReset").onclick = () => { mbox = startBox(); renderMatch(); };
  hooks["s-match"] = { enter() { mbox = mbox || startBox(); renderMatch(); } };

  /* ---------------- slide 6: zone + 3 s timer game ---------------- */
  const zsvg = $("#zoneSvg");
  const ZONE = [[300, 300], [590, 285], [700, 455], [260, 455]];
  const Z = { cfg: { window: 15, min_known: 4, bad: 0.6, ok: 0.4, alert: 3.0, grace: 1.0 } };
  function resetZone() {
    Object.assign(Z, { x: 110, y: 410, hat: true, flaky: false, t: 0, obs: [], state: "unknown", ev: null, alerts: 0, naive: 0, walk: 0, wid: 7 });
    $("#alertLog").innerHTML = ""; $("#zoneStamp").innerHTML = ""; $("#hatBtn").textContent = "⛑️ Take helmet OFF"; $("#flakyBtn").textContent = "📷 flaky camera: off"; $("#flakyBtn").classList.remove("on");
  }
  function pip(pt, poly) { let c = false; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const [xi, yi] = poly[i], [xj, yj] = poly[j]; if (((yi > pt[1]) !== (yj > pt[1])) && (pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi)) c = !c; } return c; }
  function drawScene() {
    zsvg.innerHTML = "";
    // background props
    svgEl("rect", { x: 40, y: 130, width: 150, height: 128, fill: "#cfd8e3", stroke: "#24324a", "stroke-width": 3 }, zsvg);
    for (let i = 0; i < 3; i++) for (let k = 0; k < 2; k++) svgEl("rect", { x: 56 + i * 44, y: 148 + k * 50, width: 28, height: 30, fill: "#9ec5ff" }, zsvg);
    svgEl("path", { d: "M560 258 V60 H700 M560 60 L520 60 M690 60 V120", stroke: "#ffb000", "stroke-width": 10, fill: "none" }, zsvg);
    svgEl("rect", { x: 676, y: 120, width: 28, height: 22, fill: "#8b5cf6" }, zsvg);
    svgEl("circle", { cx: 680, cy: 50, r: 0, fill: "none" }, zsvg);
    // zone
    svgEl("polygon", { points: ZONE.map(p => p.join(",")).join(" "), fill: "rgba(239,71,111,.16)", stroke: "#ef476f", "stroke-width": 5, "stroke-dasharray": "16 10" }, zsvg);
    const zt = svgEl("text", { x: 480, y: 330, "text-anchor": "middle", fill: "#ef476f", "font-size": 22, "font-weight": 900, "font-family": "Segoe UI" }, zsvg); zt.textContent = "⚠ DANGER ZONE Z1";
    // worker
    const g = svgEl("g", { id: "worker", class: "drag", transform: `translate(${Z.x},${Z.y})` }, zsvg);
    svgEl("ellipse", { cx: 0, cy: 0, rx: 34, ry: 8, fill: "rgba(0,0,0,.15)", id: "wShadow" }, g);
    svgEl("rect", { x: -16, y: -50, width: 12, height: 50, rx: 5, fill: "#3b4a63" }, g);
    svgEl("rect", { x: 4, y: -50, width: 12, height: 50, rx: 5, fill: "#3b4a63" }, g);
    svgEl("rect", { x: -26, y: -118, width: 52, height: 74, rx: 14, fill: "#ff8a3d", stroke: "#24324a", "stroke-width": 3 }, g);
    svgEl("rect", { x: -26, y: -92, width: 52, height: 8, fill: "#fff59d" }, g);
    svgEl("circle", { cx: 0, cy: -140, r: 22, fill: "#f1c27d", stroke: "#24324a", "stroke-width": 3 }, g);
    svgEl("circle", { cx: -7, cy: -142, r: 3, fill: "#24324a" }, g); svgEl("circle", { cx: 7, cy: -142, r: 3, fill: "#24324a" }, g);
    svgEl("path", { d: "M-26 -150 C-26 -178 26 -178 26 -150 Z M-32 -152 h64 v7 h-64z", fill: "#ffc93c", stroke: "#24324a", "stroke-width": 3, id: "wHat" }, g);
    svgEl("rect", { x: -34, y: -205, width: 68, height: 28, rx: 10, fill: "#24324a", id: "wTagBg" }, g);
    const tg = svgEl("text", { x: 0, y: -185, "text-anchor": "middle", fill: "#fff", "font-size": 18, "font-weight": 900, "font-family": "Segoe UI", id: "wTag" }, g); tg.textContent = "#7";
    g.addEventListener("pointerdown", ev => { Z.drag = true; Z.walk = 0; $("#walkBtn").textContent = "🚶 Auto-walk"; zsvg.setPointerCapture(ev.pointerId); });
  }
  zsvg.addEventListener("pointermove", ev => { if (!Z.drag) return; const p = svgPoint(zsvg, ev); Z.x = Math.max(40, Math.min(720, p.x)); Z.y = Math.max(270, Math.min(460, p.y)); });
  zsvg.addEventListener("pointerup", () => { Z.drag = false; });
  function zoneTick() {
    const dt = 0.04; Z.t += dt;
    if (Z.walk) { Z.x += Z.walk * 3.2; if (Z.x > 720) Z.walk = -1; if (Z.x < 60) Z.walk = 1; Z.y = 400; }
    // one camera observation for this frame
    let obs = Z.hat ? "ok" : "bad";
    if (Z.flaky) { const r = Math.random(); if (r < 0.18) obs = obs === "ok" ? "bad" : "ok"; else if (r < 0.28) obs = null; }
    Z.obs.push(obs); if (Z.obs.length > Z.cfg.window) Z.obs.shift();
    const known = Z.obs.filter(v => v !== null);
    if (known.length < Z.cfg.min_known) Z.state = "unknown";
    else { const bad = known.filter(v => v === "bad").length / known.length; if (bad >= Z.cfg.bad) Z.state = "missing"; else if (bad <= Z.cfg.ok) Z.state = "ok"; else if (Z.state === "unknown") Z.state = "ok"; }
    const inZone = pip([Z.x, Z.y], ZONE);
    if (obs === "bad" && inZone) Z.naive++;
    const missing = Z.state === "missing";
    if (missing && inZone) {
      if (!Z.ev) Z.ev = { start: Z.t, last: Z.t, alerted: false };
      Z.ev.last = Z.t;
      if (!Z.ev.alerted && Z.t - Z.ev.start >= Z.cfg.alert) {
        Z.ev.alerted = true; Z.alerts++;
        const d = document.createElement("div"); d.textContent = `🚨 Worker #${Z.wid} · zone Z1 · no helmet · alert after ${(Z.t - Z.ev.start).toFixed(1)} s (face blurred 📸)`; $("#alertLog").prepend(d);
        $("#zoneStamp").innerHTML = `<div class="stamp" style="left:260px;top:150px">ALERT!</div>`; setTimeout(() => $("#zoneStamp").innerHTML = "", 1600);
        say("One alert. Just one. Even if you stay in there all day. 😌");
      }
    } else if (Z.ev && Z.t - Z.ev.last > Z.cfg.grace) { Z.ev = null; Z.wid++; }
    // render
    const w = $("#worker"); if (!w) return;
    w.setAttribute("transform", `translate(${Z.x},${Z.y})`);
    $("#wHat").style.display = Z.hat ? "" : "none";
    $("#wTagBg").setAttribute("fill", missing ? (inZone ? "#ef476f" : "#ff8a3d") : "#24324a");
    $("#wTag").textContent = "#" + Z.wid;
    $("#zHelmet").textContent = Z.state; $("#zHelmet").style.color = missing ? "var(--red)" : "var(--green)";
    $("#zIn").textContent = inZone ? "yes" : "no";
    const el = Z.ev ? Z.t - Z.ev.start : 0;
    $("#zEvent").textContent = Z.ev ? (Z.ev.alerted ? "alerted ✔ (no more alerts)" : "timer running") : "none";
    $("#ring").setAttribute("stroke-dashoffset", 389.6 * (1 - Math.min(1, el / Z.cfg.alert)));
    $("#ring").setAttribute("stroke", Z.ev && Z.ev.alerted ? "#10b981" : "#ef476f");
    $("#ringTxt").textContent = el.toFixed(1) + " s";
    $("#naiveN").textContent = Z.naive; $("#oursN").textContent = Z.alerts;
  }
  let zoneT;
  $("#hatBtn").onclick = () => { Z.hat = !Z.hat; $("#hatBtn").textContent = Z.hat ? "⛑️ Take helmet OFF" : "⛑️ Put helmet ON"; };
  $("#walkBtn").onclick = () => { Z.walk = Z.walk ? 0 : 1; $("#walkBtn").textContent = Z.walk ? "✋ Stop" : "🚶 Auto-walk"; };
  $("#flakyBtn").onclick = () => { Z.flaky = !Z.flaky; $("#flakyBtn").classList.toggle("on", Z.flaky); $("#flakyBtn").textContent = "📷 flaky camera: " + (Z.flaky ? "ON" : "off"); if (Z.flaky) toast("📷 Now ~18% of frames are wrong and ~10% see nothing. Watch the timer survive it!"); };
  hooks["s-zone"] = {
    enter() { resetZone(); drawScene(); clearInterval(zoneT); zoneT = setInterval(zoneTick, 40); },
    leave() { clearInterval(zoneT); }
  };
  window.__zone = Z;

  /* ---------------- slide 7: data ---------------- */
  hooks["s-data"] = {
    enter() {
      const m = $("#mosaicDemo"); m.innerHTML = "";
      const cols = ["#ffd166", "#9ec5ff", "#b8f2e6", "#ffb3c6"];
      cols.forEach((c, i) => { const d = document.createElement("div"); d.style.background = c; if (i === 2) { d.classList.add("leak"); d.title = "this photo is also in the test set!"; d.innerHTML = "<span style='font-size:30px;display:grid;place-items:center;height:100%'>📸</span>"; } m.appendChild(d); });
    }
  };

  /* ---------------- slide 8: fine-tuning ---------------- */
  const COCO = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light", "stop sign", "bird", "cat", "dog", "horse", "giraffe", "umbrella", "tie", "kite", "cup", "pizza", "laptop", "…80 total"];
  let trained = false;
  function runTraining() {
    if (trained) return; trained = true;
    const cc = $("#cocoClasses"); cc.classList.add("tuned");
    ["helmet", "no_helmet", "vest", "no_vest"].forEach((n, i) => setTimeout(() => { const s = document.createElement("span"); s.className = "keep"; s.textContent = "✨ " + n; cc.prepend(s); }, 300 + i * 250));
    animEp("#epY", "#epYt", 60, 0.69, 2600); animEp("#epR", "#epRt", 30, 1.29, 2600);
    say("Same brain, new job. The model keeps its eyes, we just teach it hard hats. 🧠⛑️");
  }
  function animEp(bar, lbl, ep, h, ms) {
    const t0 = performance.now();
    const f = now => { const k = Math.min(1, (now - t0) / ms); $(bar).style.width = (k * 100) + "%"; $(lbl).textContent = `epoch ${Math.round(k * ep)} / ${ep} · ${(k * h).toFixed(2)} h`; if (k < 1) requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }
  $("#trainBtn").onclick = runTraining;
  hooks["s-tune"] = {
    enter() { trained = false; const cc = $("#cocoClasses"); cc.classList.remove("tuned"); cc.innerHTML = COCO.map(c => `<span class="${c === "person" ? "keep" : ""}">${c}</span>`).join(""); $("#epY").style.width = "0"; $("#epR").style.width = "0"; $("#epYt").textContent = "60 epochs · 0.69 h"; $("#epRt").textContent = "30 epochs · 1.29 h"; },
    next() { if (!trained) { runTraining(); return true; } return false; }
  };

  /* ---------------- slide 9: face-off (Table II) ---------------- */
  const BOUTS = [ // label, yolo, rtdetr, max, higherIsBetter, fmt
    ["mAP@0.5", 0.830, 0.891, 1, true], ["mAP@0.5:0.95", 0.506, 0.570, 1, true],
    ["person recall", 0.803, 0.876, 1, true], ["no_helmet recall", 0.618, 0.746, 1, true],
    ["GPU speed (T4 fp32, FPS)", 77.1, 22.0, 80, true], ["laptop CPU (ms / frame)", 110, 761, 800, false]
  ];
  let refClicks = 0;
  function renderBouts(go) {
    $("#bouts").innerHTML = BOUTS.map(b => { const yw = b[4] ? b[1] >= b[2] : b[1] <= b[2]; return `<div class="bout"><div class="row" style="gap:8px;align-items:center"><span class="lv ${yw ? "win" : ""}" style="width:56px;text-align:right">${b[1]}</span><div class="lbar" style="flex:1"><i data-w="${b[1] / b[3] * 100}"></i></div></div><div class="mid">${b[0]}${yw ? " ◀" : " ▶"}</div><div class="row" style="gap:8px;align-items:center"><div class="rbar" style="flex:1"><i data-w="${b[2] / b[3] * 100}"></i></div><span class="rv ${yw ? "" : "win"}" style="width:56px">${b[2]}</span></div></div>`; }).join("");
    if (go) setTimeout(() => $$("#bouts i").forEach(i => i.style.width = i.dataset.w + "%"), 60);
  }
  $("#referee").onclick = () => {
    if (++refClicks === 3) {
      toast("🤫 Secret contender unlocked! (a joke, not a measurement)", 3000);
      const d = document.createElement("div"); d.className = "card fadein"; d.style.marginTop = "8px"; d.style.textAlign = "center";
      d.innerHTML = "👷‍♂️📋 <b>Human with a clipboard</b>: watches 1 camera at a time, needs coffee breaks, never blurs faces. <span class='note-hand'>Robots: 1, Clipboard: 0</span>";
      $("#bouts").appendChild(d);
    }
  };
  hooks["s-faceoff"] = { enter() { refClicks = 0; renderBouts(false); setTimeout(() => renderBouts(true), 500); } };

  /* ---------------- slide 10: threshold slider (real sweep) ---------------- */
  let tcls = "no_helmet";
  const TH = D.sweep.thresholds;
  Object.keys(D.sweep.classes).forEach(c => { const s = document.createElement("span"); s.className = "chip" + (c === tcls ? " on" : ""); s.innerHTML = `<i class="tag" style="background:${COL[c]}">&nbsp;</i>${c}`; s.onclick = () => { tcls = c; $$("#classChips .chip").forEach(x => x.classList.toggle("on", x === s)); renderThresh(); }; $("#classChips").appendChild(s); });
  function renderThresh() {
    const idx = +$("#thresh").value, t = TH[idx], C = D.sweep.classes[tcls], row = C.rows[idx];
    $("#threshV").textContent = t.toFixed(2);
    $("#tFound").textContent = `${row.tp}/${C.gt}`; $("#tFoundL").textContent = `${tcls} found (recall ${row.recall.toFixed(2)})`;
    $("#tFalse").textContent = row.fp; $("#tPrec").textContent = row.precision.toFixed(2);
    const cv = $("#threshChart"), g = cv.getContext("2d"), W = cv.width, H = cv.height, L = 44, B = 30, T = 14, R = 12;
    g.clearRect(0, 0, W, H); g.font = "bold 12px Segoe UI"; g.fillStyle = "#5b6b84"; g.strokeStyle = "#efe4cc"; g.lineWidth = 1;
    const X = v => L + (v - 0.05) / 0.9 * (W - L - R), Y = v => T + (1 - v) * (H - T - B);
    for (let v = 0; v <= 1.001; v += 0.25) { g.beginPath(); g.moveTo(L, Y(v)); g.lineTo(W - R, Y(v)); g.stroke(); g.fillText(v.toFixed(2), 6, Y(v) + 4); }
    [0.05, 0.25, 0.5, 0.75, 0.95].forEach(v => g.fillText(v.toFixed(2), X(v) - 12, H - 10));
    const line = (key, col, dash) => { g.beginPath(); g.setLineDash(dash || []); g.strokeStyle = col; g.lineWidth = 4; C.rows.forEach((r, i) => { const x = X(r.t), y = Y(r[key]); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); g.setLineDash([]); };
    line("recall", COL[tcls]); line("precision", "#3a86ff", [8, 6]);
    g.strokeStyle = "#24324a"; g.lineWidth = 2; g.beginPath(); g.moveTo(X(t), T); g.lineTo(X(t), H - B); g.stroke();
    [["recall", COL[tcls]], ["precision", "#3a86ff"]].forEach(([k, c]) => { g.beginPath(); g.fillStyle = c; g.arc(X(t), Y(row[k]), 7, 0, 7); g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2; g.stroke(); });
    g.fillStyle = COL[tcls]; g.fillText("━ recall", L + 10, H - B - 10); g.fillStyle = "#3a86ff"; g.fillText("┅ precision", L + 80, H - B - 10);
    // photo boxes above the threshold
    const s = $("#threshSvg"); s.innerHTML = "";
    clean.dets.filter(d => d.conf >= t).forEach(d => drawBox(s, d, { anim: false, label: d.cls !== "person" }));
    const hidden = clean.dets.filter(d => d.conf < t).length;
    if (hidden) { const tt = svgEl("text", { x: 16, y: 44, "font-size": 34, "font-weight": 900, fill: "#ef476f", stroke: "#fff", "stroke-width": 2, "font-family": "Segoe UI" }, s); tt.textContent = `${hidden} box(es) hidden: not sure enough`; }
  }
  $("#thresh").addEventListener("input", renderThresh);
  hooks["s-thresh"] = { enter() { renderThresh(); } };

  /* ---------------- slide 11: speed-ups (Tables III, IV, VII) ---------------- */
  const ENG = [ // name, ms, speedup, nh, delta, mAP50, sizeMB, e2eFPS, cpu
    ["PyTorch 640 px (baseline)", 130.1, 1.00, 0.618, 0.0, 0.830, 19.2, 7.98, "67%"],
    ["PyTorch 576 px", 118.9, 1.09, 0.664, 4.5, 0.839, 19.2, null],
    ["PyTorch 544 px ⭐ deployed", 100.2, 1.30, 0.600, -1.8, 0.828, 19.2, 9.20, "65%"],
    ["PyTorch 480 px", 83.7, 1.55, 0.545, -7.3, 0.814, 19.2, 11.68, "67%"],
    ["PyTorch 416 px", 76.4, 1.70, 0.573, -4.5, 0.797, 19.2, null],
    ["ONNX Runtime FP32", 183.6, 0.71, 0.618, 0.0, 0.822, 37.9, null],
    ["ONNX Runtime INT8", 217.4, 0.60, 0.436, -18.2, 0.586, 12.5, null],
    ["OpenVINO FP32", 202.4, 0.64, 0.618, 0.0, 0.822, 37.8, null],
    ["OpenVINO INT8 (NNCF)", 115.2, 1.13, 0.582, -3.6, 0.821, 9.6, 6.11, "20%"]
  ];
  ENG.forEach((e, i) => { const d = document.createElement("div"); d.className = "engine"; d.innerHTML = `<span>${e[0]}</span><small>${e[1]} ms</small>`; d.onclick = () => pickEngine(i); $("#engines").appendChild(d); });
  function gauge(fps) {
    const s = $("#gauge"); s.innerHTML = ""; const cx = 150, cy = 160, r = 120, A = v => Math.PI * (1 - v / 15);
    const arc = (a, b, c) => { const p = v => [cx + r * Math.cos(A(v)), cy - r * Math.sin(A(v))]; const [x1, y1] = p(a), [x2, y2] = p(b); svgEl("path", { d: `M${x1} ${y1} A${r} ${r} 0 0 1 ${x2} ${y2}`, stroke: c, "stroke-width": 22, fill: "none" }, s); };
    arc(0, 10, "#ffd9a0"); arc(10, 15, "#a7f3d0");
    for (let v = 0; v <= 15; v += 5) { const t = svgEl("text", { x: cx + (r - 34) * Math.cos(A(v)), y: cy - (r - 34) * Math.sin(A(v)) + 5, "text-anchor": "middle", "font-size": 14, "font-weight": 800, fill: "#5b6b84" }, s); t.textContent = v; }
    const tt = svgEl("text", { x: cx + (r + 14) * Math.cos(A(10)), y: cy - (r + 14) * Math.sin(A(10)), "text-anchor": "middle", "font-size": 12, "font-weight": 900, fill: "#10b981" }, s); tt.textContent = "target 10";
    const ndl = svgEl("line", { x1: cx, y1: cy, x2: cx - r + 20, y2: cy, stroke: fps == null ? "#cbd5e1" : "#24324a", "stroke-width": 7, "stroke-linecap": "round" }, s);
    ndl.style.transformOrigin = `${cx}px ${cy}px`; ndl.style.transition = "transform 1s cubic-bezier(.3,1.6,.5,1)";
    svgEl("circle", { cx, cy, r: 12, fill: "#24324a" }, s);
    requestAnimationFrame(() => requestAnimationFrame(() => { ndl.style.transform = `rotate(${(fps == null ? 0 : Math.min(15, fps)) / 15 * 180}deg)`; }));
  }
  function pickEngine(i) {
    $$("#engines .engine").forEach((d, k) => d.classList.toggle("on", k === i));
    const e = ENG[i], ok = e[4] >= -5;
    const drop = Math.max(0, -e[4]);
    $("#engineInfo").innerHTML = `<h3>${e[0]}</h3>
      <div class="row" style="gap:18px;margin:6px 0"><div><div class="big" style="font-size:36px">${e[1]}</div><div class="tiny">ms per frame (detector)</div></div><div><div class="big" style="font-size:36px;color:${e[2] >= 1 ? "var(--green)" : "var(--red)"}">${e[2].toFixed(2)}×</div><div class="tiny">vs baseline</div></div><div><div class="big" style="font-size:36px">${e[6]}</div><div class="tiny">MB file</div></div></div>
      <div class="tiny" style="font-weight:800">no_helmet recall ${e[3].toFixed(3)} (${e[4] >= 0 ? "+" : ""}${e[4].toFixed(1)} pts) · guide limit: drop ≤ 5 pts</div>
      <div class="meter" style="height:18px;margin-top:4px;position:relative"><i style="width:${Math.min(100, drop / 20 * 100)}%;background:${ok ? "var(--green)" : "var(--red)"}"></i><b style="position:absolute;left:25%;top:-3px;bottom:-3px;width:3px;background:#24324a"></b></div>
      <div class="tiny" style="margin-top:4px">${ok ? "✅ inside the 5-point limit" : "❌ too much accuracy lost"} · mAP@0.5 ${e[5].toFixed(3)}</div>`;
    $("#gaugeTxt").innerHTML = e[7] != null ? `<b style="font-size:26px">${e[7].toFixed(2)} FPS</b><br>full pipeline, one 1080p stream${e[8] ? `, CPU ${e[8]}` : ""}<br>${e[7] >= 10 ? "✅ meets 10 FPS" : "❌ below 10 FPS"}` : `<b>Full pipeline not measured</b> for this variant.<br>Detector alone ≈ ${(1000 / e[1]).toFixed(1)} FPS.`;
    gauge(e[7]);
  }
  const STREAMS = { 1: [9.42, 9.42, 528, "69%"], 2: [5.19, 10.38, 1042, "93%"], 4: [3.17, 12.68, 2089, "97%"] };
  function streams(n) {
    const s = STREAMS[n]; $("#streamCams").innerHTML = Array.from({ length: n }, () => `<div class="cam"><div class="w hat" style="animation-duration:${(20 / s[0]).toFixed(1)}s"></div><span class="fps">${s[0]} FPS</span></div>`).join("");
    $("#streamTxt").innerHTML = `${n} × ${s[0]} FPS = <b>${s[1]} FPS total</b> · RAM ${s[2]} MB · CPU ${s[3]}${n > 1 ? " → the CPU is full" : ""}`;
  }
  $$("#s-speed .chip").forEach(c => c.onclick = () => { $$("#s-speed .chip").forEach(x => x.classList.toggle("on", x === c)); streams(+c.dataset.n); });
  hooks["s-speed"] = { enter() { pickEngine(2); streams(1); $$("#s-speed .chip").forEach((x, k) => x.classList.toggle("on", k === 0)); } };

  /* ---------------- slide 12: weather machine (Table V + real stressed photos) ---------------- */
  const WX = { clean: ["☀️", "Clean", [0.828, 0.794, 0.600]], low_light: ["🌙", "Low light", [0.827, 0.803, 0.573]], motion_blur: ["💨", "Motion blur", [0.418, 0.118, 0.418]], noise: ["📺", "Noise", [0.452, 0.400, 0.064]] };
  const FIX = { low_light: ["gamma + CLAHE", [0.821, 0.773, 0.609]], motion_blur: ["unsharp mask", [0.408, 0.118, 0.227]], noise: ["bilateral filter", [0.757, 0.738, 0.373]] };
  let wcond = "clean", wfix = false;
  Object.keys(WX).forEach(k => { const c = document.createElement("span"); c.className = "chip" + (k === "clean" ? " on" : ""); c.dataset.k = k; c.innerHTML = `<span class="wx">${WX[k][0]}</span>${WX[k][1]}`; c.onclick = () => { wcond = k; renderWx(); }; $("#wxBtns").appendChild(c); });
  const fixChip = document.createElement("span"); fixChip.className = "chip"; fixChip.innerHTML = "🔧 apply the fix"; fixChip.onclick = () => { wfix = !wfix; renderWx(); }; $("#wxBtns").appendChild(fixChip);
  function renderWx() {
    $$("#wxBtns .chip").forEach(c => { if (c.dataset.k) c.classList.toggle("on", c.dataset.k === wcond); });
    const canFix = !!FIX[wcond]; fixChip.style.opacity = canFix ? 1 : .35; fixChip.classList.toggle("on", wfix && canFix);
    const key = wcond + (wfix && canFix ? "_fix" : "");
    const C = D.demo.conditions[key];
    $("#wxImg").src = `assets/img/demo_${key}.jpg`;
    const s = $("#wxSvg"); s.innerHTML = ""; C.dets.forEach(d => drawBox(s, d, { label: d.cls !== "person" }));
    const rain = $("#wxRain"); rain.innerHTML = wcond === "noise" && !(wfix) ? Array.from({ length: 40 }, () => `<i style="left:${Math.random() * 100}%;animation-delay:${-Math.random()}s"></i>`).join("") : "";
    const cnt = cls => C.dets.filter(d => d.cls === cls).length, base = cls => clean.dets.filter(d => d.cls === cls).length;
    const nums = wfix && canFix ? FIX[wcond][1] : WX[wcond][2];
    const msg = { clean: "Sunny day. All 3 workers, their heads and vests are found.", low_light: "Darkness barely bothers it: almost the same score as clean.", motion_blur: "Shaky camera: worst overall. Person recall falls to 0.12. Sharpening does NOT help.", noise: "Static noise: the weakest case for missing helmets, recall 0.60 → 0.06!" }[wcond];
    const fixMsg = wfix && canFix ? `<br><b>Fix: ${FIX[wcond][0]}</b> ${wcond === "noise" ? "→ big rescue (no_helmet 0.06 → 0.37)" : wcond === "motion_blur" ? "→ no help (needs blur in training)" : "→ small change, left off"}` : "";
    $("#wxInfo").innerHTML = `<h3>${WX[wcond][0]} ${WX[wcond][1]}${wfix && canFix ? " + 🔧" : ""}</h3><p>${msg}${fixMsg}</p>
      <p style="margin-top:8px"><b>This photo:</b> ${cnt("person")}/${base("person")} people · ${cnt("no_helmet")}/${base("no_helmet")} missing helmets · ${cnt("no_vest")}/${base("no_vest")} missing vests found</p>`;
    const rows = [["Clean", WX.clean[2], "clean"], [WX[wcond][1], WX[wcond][2], wcond]];
    if (canFix) rows.push(["+ " + FIX[wcond][0], FIX[wcond][1], "fix"]);
    $("#wxTable").innerHTML = `<tr><th>Condition</th><th>mAP@.5</th><th>person</th><th>no_helmet</th></tr>` + (wcond === "clean" ? [rows[0]] : rows).map(r => `<tr style="${(r[2] === "fix") === (wfix && canFix) && r[2] !== "clean" ? "background:#fff6df;font-weight:800" : ""}"><td>${r[0]}</td><td>${r[1][0].toFixed(3)}</td><td>${r[1][1].toFixed(3)}</td><td>${r[1][2].toFixed(3)}</td></tr>`).join("");
    void nums;
  }
  hooks["s-weather"] = { enter() { wcond = "clean"; wfix = false; renderWx(); } };

  /* ---------------- slide 13: app screenshots ---------------- */
  let shotOrder = [0, 1, 2];
  function layoutShots() { const imgs = $$("#shots img"); shotOrder.forEach((k, pos) => { const im = imgs[k]; im.style.zIndex = pos + 1; im.style.left = (pos * 18) + "px"; im.style.top = (pos * 26) + "px"; im.style.transform = `rotate(${(pos - 2) * 2.2}deg) scale(${0.92 + pos * 0.04})`; }); }
  $$("#shots img").forEach(im => im.onclick = () => { shotOrder.unshift(shotOrder.pop()); layoutShots(); });
  hooks["s-app"] = { enter() { layoutShots(); } };

  /* ---------------- slide 14: live results ---------------- */
  $("#liveAlerts").innerHTML = "<b>Saved alerts (scaffold run):</b><br>" + D.liveAlerts.map(a => `🚨 worker ${a.worker_id} · zone ${a.zone_id} · missing ${a.missing.join(", ")} · alert at ${a.alert_time_s} s`).join("<br>");
  $$("#s-live .chip").forEach(c => c.onclick = () => { $$("#s-live .chip").forEach(x => x.classList.toggle("on", x === c)); const v = $("#liveVid"); v.src = "assets/video/" + c.dataset.v; v.play().catch(() => {}); });
  $("#twist").onclick = () => { $("#twist").classList.toggle("open"); if ($("#twist").classList.contains("open")) say("Plot twist! 🦺 Orange vests fooled it. More vest colours in training = the fix."); };
  hooks["s-live"] = { enter() { const v = $("#liveVid"); v.currentTime = 0; v.play().catch(() => {}); $("#twist").classList.remove("open"); }, leave() { $("#liveVid").pause(); } };

  /* ---------------- slide 15: scoreboard (Table IX) ---------------- */
  const SCORE = [
    ["Person recall ≥ 0.90", "0.79 deployed (RT-DETR-L 0.876)", "NOT MET", "no"],
    ["no_helmet recall ≥ 0.85", "0.60 deployed (RT-DETR-L 0.746)", "NOT MET", "no"],
    ["≥ 10 FPS, 1080p, laptop CPU", "9.2 FPS at 544 px", "SO CLOSE", "close"],
    ["no_helmet drop ≤ 5 pts after speed-up", "544 px −1.8 · OpenVINO INT8 −3.6", "MET", "ok"],
    ["Alert has snapshot, time, zone, track ID", "all four, faces blurred", "MET", "ok"],
    ["< 2 false alarms per hour", "not measured (4 false alerts in 38 s, orange vests)", "NOT MEASURED", "na"],
    ["≥ 15 FPS on GPU / edge board", "no GPU or edge board available", "NOT TESTED", "na"]
  ];
  hooks["s-score"] = {
    enter() {
      $("#scoreGrid").innerHTML = SCORE.map((s, i) => `<div class="card pop" style="--d:${i + 1}"><div class="badge ${s[3]}">${s[2]}</div><div><b>${s[0]}</b><div class="tiny">${s[1]}</div></div></div>`).join("");
    }
  };

  /* ---------------- slide 16: end ---------------- */
  function confetti(n = 120) {
    const cols = ["#ffc93c", "#ff8a3d", "#ef476f", "#10b981", "#3a86ff", "#8b5cf6"];
    for (let i = 0; i < n; i++) { const c = document.createElement("div"); c.className = "confetti"; c.style.left = (Math.random() * 1280) + "px"; c.style.background = cols[i % cols.length]; c.style.animationDuration = (2 + Math.random() * 2.5) + "s"; c.style.animationDelay = (Math.random() * 1.2) + "s"; stage.appendChild(c); setTimeout(() => c.remove(), 5000); }
  }
  hooks["s-end"] = { enter() { confetti(); } };
  $("#endHat").addEventListener("click", () => { confetti(60); say("🎉 Thank you! Stay safe, wear the hat."); });

  /* ---------------- start ---------------- */
  const startN = Math.max(1, Math.min(slides.length, parseInt(location.hash.slice(1), 10) || 1)) - 1;
  cur = startN === 0 ? 1 : 0; // force go() to run
  go(startN, 1);
  window.__go = go;
  // ?shot = PDF export mode: walkthroughs jump to their last step (used by the PDF screenshot script)
  if (/[?&]shot/.test(location.search)) {
    document.body.classList.add("shot");
    setTimeout(() => {
      const h = hooks[slides[cur].id]; if (h && h.next) for (let i = 0; i < 12 && h.next(); i++);
      const v = $("#liveVid"); if (v) { v.pause(); const im = document.createElement("img"); im.src = "assets/img/live_scaffold_frame.jpg"; im.className = v.className; im.style.cssText = v.style.cssText + ";display:block;width:100%"; v.replaceWith(im); }
      if (slides[cur].id === "s-live") $("#twist").classList.add("open");
    }, 300);
  }
  addEventListener("hashchange", () => { const n = (parseInt(location.hash.slice(1), 10) || 1) - 1; if (n !== cur) go(n); });
})();
