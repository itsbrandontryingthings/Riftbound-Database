#!/usr/bin/env python3
"""Cooler, faster, pickier scanner (website only, last; after every other patch_scan*).
Brandon: slow to recognise, phantom / wrong cards, the phone gets hot and drains. Causes: the picture model ran nonstop
(even on a card already found), on a crop with table around the card (weaker matches), so most looks also needed the
slow text reader; and look-alikes could be taken on weak evidence.
1. Find the card (`scQuad`): the four edges near the frame are searched for in a 150-wide copy, and the card is
   straightened and cut out (`scWarp` -> scCan) before the model sees it, like the pictures in cardvecs.bin.
2. One look is enough when it's clear (`scClear`: score SC_CLEAR and SC_CLEAR_GAP ahead of every different card).
   Otherwise looks are averaged and the text has to agree with the picture's shortlist. The text alone never names a
   card. Still open after 3 tries: shown as "Is this …?" (`weak`), never auto-added. Nothing plausible: no card.
3. Rest (`sc.rest`): once a still scene has its answer (a card, or no card), the model isn't run again until the picture
   changes (`scCoarse`, a 12-wide copy), with a check now and then (SC_RECHECK). Moving pictures never reach it unless
   they've been moving for SC_SHAKY ms, and then only a very clear match counts.
4. Battery: the camera runs at 24 pictures a second; it's off while the page is in the background and after SC_IDLE ms
   without a new card or a touch ("tap here to keep scanning"); seasonal animations behind the scanner are paused; the text reader is only
   loaded when it's needed.
`rbScan.looks` / `rbScan.reads` count model runs / text reads, for tests; `rbScan.fn.scLookNow(canvas, frame)` runs one look.
Usage: patch_scan_smooth.py in.html out.html"""
import re, sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

def swap(start, end, new):          # replaces everything from `start` up to (not including) `end`
    global h
    assert h.count(start) == 1, f"expected 1 of {start[:80]!r}, found {h.count(start)}"
    i = h.index(start); j = h.index(end, i)
    h = h[:i] + new + h[j:]

rep(".sc-snap{width:100%;font-size:17px;padding:12px}", """.sc-snap{width:100%;font-size:17px;padding:12px}
html.scanning *{animation-play-state:paused!important}""")

GATE = r"""// ---- cooler, faster scanning (patch_scan_smooth)
const SC_CLEAR = 0.62, SC_CLEAR_GAP = 0.08, SC_VERY = 0.75, SC_VERY_GAP = 0.05, SC_EDGE = 0.35, SC_CHANGE = 6, SC_SHAKY = 2500, SC_RECHECK = 5000, SC_RECHECK0 = 2500, SC_IDLE = 120000;
const scRaw = document.createElement("canvas"), scRawX = scRaw.getContext("2d");      // the frame with room around it
const scQc = document.createElement("canvas"), scQx = scQc.getContext("2d", {willReadFrequently: true});
// clear = one look is enough. Without a card's edges it isn't (a playmat with card art on it scores high)
const scClear = r => !!r.card && r.ed >= SC_EDGE && ((r.sim >= SC_CLEAR && r.gap >= SC_CLEAR_GAP) || (r.sim >= SC_VERY && r.gap >= SC_VERY_GAP));
// the card's four edges near the frame fr = [x, y, w, h] of canvas src: {q: [top left, top right, bottom right,
// bottom left], s, ed: the weakest edge, 0-1}, or null
function scQuad(src, fr){
  const W = 150, k = W / src.width, H = Math.round(src.height * k);
  if (scQc.width !== W) scQc.width = W;
  if (scQc.height !== H) scQc.height = H;
  scQx.drawImage(src, 0, 0, W, H);
  const p = scQx.getImageData(0, 0, W, H).data, gx = new Float32Array(W * H), gy = new Float32Array(W * H);
  let sum = 0;
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++){
    const i = y * W + x; let a = 0, b = 0;
    for (let q = i * 4; q < i * 4 + 3; q++){ const u = Math.abs(p[q + 4] - p[q - 4]), v = Math.abs(p[q + W * 4] - p[q - W * 4]); if (u > a) a = u; if (v > b) b = v; }
    gx[i] = a; gy[i] = b; sum += a + b;
  }
  const cap = Math.max(14, Math.min(60, sum / (W * H * 2) * 3)), N = 32;
  const X = fr[0] * k, Y = fr[1] * k, w = fr[2] * k, hh = fr[3] * k, short = Math.min(w, hh);
  // the best nearly straight lines for one side: m = where it is halfway along, t = how far it leans end to end
  const side = (g, vert, pos, a0, a1, lim) => {
    const reach = 0.2 * short, tilt = 0.19 * (a1 - a0), L = [];
    for (let m = Math.max(1, pos - reach); m <= Math.min(lim - 2, pos + reach); m++) for (let t = -tilt; t <= tilt; t += 1.5){
      let s = 0, n = 0;
      for (let j = 0; j < N; j++){
        const f = 0.08 + 0.84 * (j + 0.5) / N, ai = (a0 + (a1 - a0) * f) | 0, ci = Math.round(m + t * (f - 0.5));
        if (ai < 1 || ci < 1 || ci >= lim - 1 || ai >= (vert ? H : W) - 1) continue;
        const v = vert ? g[ai * W + ci] : g[ci * W + ai]; s += v < cap ? v / cap : 1; n++;
      }
      if (n > N * 0.7) L.push({m, t, s: s / N});
    }
    L.sort((a, b) => b.s - a.s); const top = [];
    for (const l of L){ if (top.every(o => Math.abs(o.m - l.m) > 2 || Math.abs(o.t - l.t) > 5)) top.push(l); if (top.length >= 9) break; }
    return top;
  };
  const Ls = side(gx, true, X, Y, Y + hh, W), Rs = side(gx, true, X + w, Y, Y + hh, W), Ts = side(gy, false, Y, X, X + w, H), Bs = side(gy, false, Y + hh, X, X + w, H);
  const cx = X + w / 2, cy = Y + hh / 2; let best = null;
  for (const l of Ls) for (const r of Rs) for (const t of Ts) for (const b of Bs){
    const cw = r.m - l.m, ar = cw / (b.m - t.m) * (hh / w); if (ar < 0.9 || ar > 1.1 || cw < w * 0.62) continue;
    const a1 = -l.t / hh, a2 = -r.t / hh, a3 = t.t / w, a4 = b.t / w, mean = (a1 + a2 + a3 + a4) / 4;
    const skew = Math.abs(a1 - mean) + Math.abs(a2 - mean) + Math.abs(a3 - mean) + Math.abs(a4 - mean), ed = Math.min(l.s, r.s, t.s, b.s);
    const s = (l.s + r.s + t.s + b.s) / 4 + ed * 0.5 - skew * 1.6 - Math.abs(ar - 1) * 2.2 + cw / w * 0.12;
    if (!best || s > best.s) best = {s, ed, l, r, t, b};
  }
  if (!best) return null;
  const meet = (v, z) => { const a = v.t / hh, b = z.t / w, x = (v.m + a * (z.m - b * cx - cy)) / (1 - a * b); return [x / k, (z.m + b * (x - cx)) / k]; };
  const {l, r, t, b} = best;
  return {s: best.s, ed: best.ed, q: [meet(l, t), meet(r, t), meet(r, b), meet(l, b)]};
}
// the card (its four corners in canvas src) straightened into scCan
function scWarp(src, q){
  const wide = Math.hypot(q[1][0] - q[0][0], q[1][1] - q[0][1]) > Math.hypot(q[3][0] - q[0][0], q[3][1] - q[0][1]);
  const w = wide ? 1100 : 760, hh = wide ? 788 : 1061, [a, b, c, d] = q;
  if (scCan.width !== w) scCan.width = w;
  if (scCan.height !== hh) scCan.height = hh;
  const ux = (b[0] - a[0] + c[0] - d[0]) / 2 / w, uy = (b[1] - a[1] + c[1] - d[1]) / 2 / w, vx = (d[0] - a[0] + c[0] - b[0]) / 2 / hh, vy = (d[1] - a[1] + c[1] - b[1]) / 2 / hh;
  const ox = (a[0] + b[0] + c[0] + d[0]) / 4 - ux * w / 2 - vx * hh / 2, oy = (a[1] + b[1] + c[1] + d[1]) / 4 - uy * w / 2 - vy * hh / 2, D = ux * vy - uy * vx;
  scCx.setTransform(1, 0, 0, 1, 0, 0); scCx.fillStyle = "#808080"; scCx.fillRect(0, 0, w, hh); scCx.imageSmoothingQuality = "high";
  scCx.setTransform(vy / D, -uy / D, -vx / D, ux / D, (vx * oy - vy * ox) / D, (uy * ox - ux * oy) / D);
  scCx.drawImage(src, 0, 0); scCx.setTransform(1, 0, 0, 1, 0, 0);
}
function scCut(src, [x, y, w, hh]){        // the frame as it is, when the edges can't be found
  scWarp(src, [[x, y], [x + w, y], [x + w, y + hh], [x, y + hh]]);
}
// where the frame is in the camera's picture
function scWhere(v){
  const box = $("sc-cam").getBoundingClientRect(), f = $("sc-frame").getBoundingClientRect(), vw = v.videoWidth, vh = v.videoHeight;
  const s = Math.max(box.width / vw, box.height / vh), ox = (box.width - vw * s) / 2, oy = (box.height - vh * s) / 2;
  return {vw, vh, x: (f.left - box.left - ox) / s, y: (f.top - box.top - oy) / s, w: f.width / s, h: f.height / s};
}
// the camera picture with 20% room around the frame -> scRaw; sc.fr = the frame in it
function scGrab(v){
  const f = scWhere(v), m = 0.2 * Math.min(f.w, f.h);
  const x = Math.max(0, f.x - m), y = Math.max(0, f.y - m), w = Math.min(f.vw, f.x + f.w + m) - x, hh = Math.min(f.vh, f.y + f.h + m) - y;
  const k = Math.min(1, (sc.wide ? 1500 : 1100) / w), W = Math.round(w * k), H = Math.round(hh * k);
  if (scRaw.width !== W) scRaw.width = W;
  if (scRaw.height !== H) scRaw.height = H;
  scRawX.drawImage(v, x, y, w, hh, 0, 0, W, H);
  sc.fr = [(f.x - x) * k, (f.y - y) * k, f.w * k, f.h * k];
}
function scGray(v){        // a 96-wide grey copy of what's in the frame: cheap enough to look at all the time
  const f = scWhere(v), W = 96, H = Math.max(1, Math.round(f.h * W / f.w));
  if (scSm.width !== W) scSm.width = W;
  if (scSm.height !== H) scSm.height = H;
  scSmx.drawImage(v, f.x, f.y, f.w, f.h, 0, 0, W, H);
  const px = scSmx.getImageData(0, 0, W, H).data, g = new Float32Array(W * H);
  for (let i = 0; i < g.length; i++) g[i] = px[i * 4] * 0.3 + px[i * 4 + 1] * 0.59 + px[i * 4 + 2] * 0.11;
  g.w = W; g.h = H; return g;
}
function scCoarse(g){      // 8 x 8 averages with the overall brightness taken out: a small shake or a lamp changes little
  const w = g.w >> 3, hh = g.h >> 3, o = new Float32Array(w * hh); let m = 0;
  for (let y = 0; y < hh * 8; y++) for (let x = 0; x < w * 8; x++) o[(y >> 3) * w + (x >> 3)] += g[y * g.w + x] / 64;
  for (const a of o) m += a / o.length;
  for (let i = 0; i < o.length; i++) o[i] -= m;
  return o;
}
// "look" = run the model on this picture, "rest" = nothing new since the last answer, "wait" = moving / blurry
function scGate(v){
  const now = Date.now();
  if (now - (sc.camAt || 0) < SC_WARM){ sc.gateWhy = "warming up"; return "wait"; }
  const g = scGray(v), prev = sc.gPrev, move = scDiff(g, prev), sharp = scSharp(g), co = scCoarse(g); sc.gPrev = g;
  sc.sharpMax = Math.max(sharp, (sc.sharpMax || 0) * 0.98); sc.gate = {move, sharp, max: sc.sharpMax};
  const moving = move > SC_MOVE, blurry = sharp < sc.sharpMax * SC_SHARP;
  if (moving || (sc.scene && scDiff(co, sc.scene) > SC_CHANGE * 1.5)){       // a new scene: start again
    if (prev) sc.moved = true;
    sc.scene = null; sc.buf = []; sc.txtMemo = null; sc.txtTries = 0; sc.tries = 0;
  }
  if (sc.rest){
    if (!moving && scDiff(co, sc.rest.g) <= SC_CHANGE && now - sc.rest.t < (sc.rest.card ? SC_RECHECK : SC_RECHECK0)){ sc.gateWhy = "resting"; return "rest"; }
    sc.rest = null;
  }
  // the same card drifting a little in someone's hand: look again now and then, not nonstop
  if (!sc.moved && sc.inView && now - (sc.seenAt || 0) < 1500){ sc.gateWhy = "resting"; return "rest"; }
  sc.gateWhy = moving ? "moving" : blurry ? "blurry" : "read"; sc.shaky = false;
  if (moving || blurry){
    sc.badAt ||= now;
    if (now - sc.badAt < (moving ? SC_SHAKY : 900)){
      if (!sc.card && now - sc.badAt > 500) scMsg("Hold the card still…");
      return "wait";
    }
    sc.shaky = moving; sc.gateWhy = "read anyway (" + sc.gateWhy + ")";
  }
  sc.badAt = 0; if (!sc.scene) sc.scene = co; sc.co = co; return "look";
}
// one run of the model on scRaw: the card cut out along its edges, or (plain) just what's in the frame
async function scRun(q, fr){
  if (q) scWarp(scRaw, q.q); else scCut(scRaw, fr);
  sc.looks = (sc.looks || 0) + 1;
  const v = await scVec(scCan); return Object.assign(scBest(v), {v, ed: q ? q.ed : 0});
}
// one live look: null = no answer this time; {c, sure, weak} otherwise (c null = no card there)
async function scSteady(){
  if (!sc.noAI) try { await scAILoad(); } catch(e){ sc.noAI = true; }
  const g = scGate($("sc-video")); sc.why = g;
  if (g !== "look") return null;
  const co = sc.co; scGrab($("sc-video"));
  if (sc.noAI){ scCut(scRaw, sc.fr); return {c: await scLook(await scLoad()), sure: false}; }
  sc.tries = (sc.tries || 0) + 1; sc.restG = co;
  const q = scQuad(scRaw, sc.fr), one = await scRun(sc.tries % 3 ? q : null, sc.fr);      // every third try without the edges, in case they're wrong
  if (sc.paused || !$("sc-dlg").open) return null;
  if (sc.shaky) return one.ed >= SC_EDGE && one.sim >= SC_VERY && one.gap >= 0.12 ? {c: one.card, sure: true} : null;
  if (scClear(one)){ sc.txtWhy = "picture clear"; return {c: one.card, sure: true}; }
  if (one.sim < SC_MIN && sc.buf.length < 1) return {c: null, sure: false};
  const now = Date.now(), d = one.v.length, avg = new Float32Array(d);
  sc.buf = sc.buf.concat([{v: one.v, name: sc.ai.name, ed: one.ed}]).slice(-3);
  if (sc.buf.length < 2) return null;
  for (const b of sc.buf) for (let j = 0; j < d; j++) avg[j] += b.v[j];
  let n = 0; for (let j = 0; j < d; j++) n += avg[j] * avg[j]; n = Math.sqrt(n) || 1;
  for (let j = 0; j < d; j++) avg[j] /= n;
  const r = scBest(avg), agree = sc.buf.every(b => b.name === sc.ai.name);
  if (r.sim < SC_MIN) return {c: null, sure: false};
  if (!sc.card) scMsg("Hold still… checking which card this is.");
  if ((sc.txtTries || 0) < 3){
    if (sc.tries % 3 === 0 && q) scWarp(scRaw, q.q);
    const t = await scText(r.top, true);
    if (sc.paused || !$("sc-dlg").open) return null;
    if (t) return {c: t.c, sure: true};
  }
  if (sc.buf.length < 3) return null;
  return agree && r.card && r.sim >= SC_OK && r.gap >= SC_GAP && (r.sim >= SC_CLEAR || sc.buf.some(b => b.ed >= SC_EDGE)) ? {c: r.card, sure: true, weak: true} : {c: null, sure: false};
}
"""
swap("function scGray(){        // a 96-wide", "const scDiff = ", "")
swap("// true = look at this picture; false = skip it", "const scMsg = ", GATE + "// for tests: sc.data = what was read last, sc.fn = the matching steps\n")
swap("// the camera picture inside the frame (plus a little around it)", "// a card-shaped frame, or a sideways one", "")
rep("const SC_WARM = 1000,", "const SC_WARM = 500,")
rep("SC_GAP = 0.04,", "SC_GAP = 0.06,")
rep(", SC_SKIPMAX = 8,", ",")

# Take a Photo and Scan Now: one picture, so both ways are tried, and text only confirms what the picture shortlisted
swap("async function scFind(){", "function scLoad(){", r"""async function scFind(){
  if (sc.noAI) return scLook(await scLoad());
  let r, q = null;
  try {
    await scAILoad();
    const W = scRaw.width, H = scRaw.height, ar = sc.wide || W > H * 1.05 ? 1039 / 744 : 744 / 1039;
    // the frame's place is known for the camera; in a photo the card can be any size
    const frs = sc.fr ? [sc.fr] : [0.95, 0.78, 0.62].map(s => { const w = Math.min(W, H * ar) * s, hh = w / ar; return [(W - w) / 2, (H - hh) / 2, w, hh]; });
    let fr = frs[0]; for (const f of frs){ const x = scQuad(scRaw, f); if (x && (!q || x.s > q.s)){ q = x; fr = f; } }
    r = q && await scRun(q, fr);
    if (!r || !scClear(r)){
      const ai = sc.ai, p = await scRun(null, sc.fr ? fr : [0, 0, W, H]);
      if (r && r.sim >= p.sim){ sc.ai = ai; scWarp(scRaw, q.q); } else r = p;
    }
  } catch(e){ sc.noAI = true; console.warn("Picture recognition isn't available here; reading the card's text instead.", e); scCut(scRaw, sc.fr || [0, 0, scRaw.width, scRaw.height]); return scLook(await scLoad()); }
  if (scClear(r)){ sc.txtWhy = "picture clear"; return r.card; }
  if (r.sim < SC_MIN) return null;
  sc.txtMemo = null; const t = await scText(r.top, true).catch(() => null);
  return t ? t.c : r.sim >= SC_OK && r.gap >= SC_GAP && (r.sim >= SC_CLEAR || r.ed >= SC_EDGE) ? r.card : null;
}
""")
rep("""    scCan.width = Math.round(img.naturalWidth * s); scCan.height = Math.round(img.naturalHeight * s);
    scCan.getContext("2d").drawImage(img, 0, 0, scCan.width, scCan.height); URL.revokeObjectURL(url);""",
    """    scRaw.width = Math.round(img.naturalWidth * s); scRaw.height = Math.round(img.naturalHeight * s);
    scRawX.drawImage(img, 0, 0, scRaw.width, scRaw.height); URL.revokeObjectURL(url); sc.fr = null;""")

# the loop: how soon to look again depends on what's going on
rep("""    scGrab(v);
    sc.ai = null; sc.gateWhy = ""; sc.txtWhy = ""; const r = await scSteady(); scDbg(r);
    if (sc.paused || !$("sc-dlg").open) return;
    if (r){ if (r.sure && r.c) sc.run = {k: norm(r.c.name)}; scSaw(r.c); }""",
    """    const t0 = Date.now();
    if (t0 - (sc.usedAt || t0) > SC_IDLE){ scStop(); sc.idle = true; scMsg("Camera resting to save battery. Tap here to keep scanning."); return; }
    sc.ai = null; sc.gateWhy = ""; sc.txtWhy = ""; const r = await scSteady(); if (sc.why === "look") scDbg(r);
    if (sc.paused || !$("sc-dlg").open) return;
    if (r){
      // the picture hasn't moved since the last card: a different answer has to come twice before it replaces it
      if (r.sure && r.c && (sc.moved || !sc.inView)) sc.run = {k: norm(r.c.name)};
      scSaw(r.c, r.weak);
      const k = r.c && norm(r.c.name);
      if (k ? k === sc.inView || k === sc.skip : sc.empty >= 3 && !sc.inView){ sc.rest = {g: sc.restG, t: Date.now(), card: !!k && !r.weak}; if (k) sc.moved = false; }
      if (r.c || sc.rest){ sc.buf = []; sc.tries = 0; }
    }
    const took = Date.now() - t0;
    wait = sc.why === "rest" ? 250 : sc.why === "wait" ? 120 : (sc.tries || 0) > 4 || sc.empty > 3 ? Math.min(1500, Math.max(200, took)) : 60;""")
rep("""  sc.busy = true;
  try {
    const t0""", """  sc.busy = true; let wait = 120;
  try {
    const t0""")
rep("  sc.t = setTimeout(scTick, 150);", "  sc.t = setTimeout(scTick, wait);")

# a weak answer is only a question: shown, never added by itself
rep("function scSaw(c){", "function scSaw(c, weak){")
rep("  if (k === sc.inView){ sc.seenAt = now; return; }", """  if (k === sc.inView){
    sc.seenAt = now;
    if (sc.weak && !weak && sc.card && norm(sc.card.name) === k){        // the question answered itself
      sc.weak = false; scMsg(`Found ${sc.card.name}.`);
      if (sc.auto && !sc.addN && k !== sc.lastAuto){ sc.lastAuto = k; scPut(sc.card); scDone(true); scDraw(); scMsg(`Added ${sc.card.name}. Show the next card…`); }
    }
    return;
  }""")
rep("  sc.run = null; sc.skip = \"\"; sc.inView = k; sc.seenAt = now;", "  sc.run = null; sc.skip = \"\"; sc.inView = k; sc.seenAt = sc.usedAt = now; sc.weak = !!weak;")
rep("""  scShow(c, again);
  if (sc.auto && !again){""", """  scShow(c, again);
  if (weak){ scMsg(`Is this ${c.name}? Tap Add if it's right, or hold it closer.`); return; }
  if (sc.auto && !again){""")

# camera and battery
rep("width: {ideal: 1920}, height: {ideal: 1080}}}", "width: {ideal: 1920}, height: {ideal: 1080}, frameRate: {ideal: 24, max: 30}}}")
rep("sc.sharpMax = 0; sc.skips = 0;", "sc.sharpMax = 0; sc.badAt = 0; sc.rest = null; sc.scene = null; sc.moved = true; sc.tries = 0; sc.txtMemo = null; sc.txtTries = 0; sc.usedAt = Date.now();")
rep("scAILoad().then(() => { scLoad().catch(() => {}); }, () => {", "scAILoad().then(() => {}, () => {")
rep("  sc.paused = false; sc.skip = \"\"; sc.inView = \"\"; sc.card = null;", "  document.documentElement.classList.add(\"scanning\"); sc.idle = sc.bg = sc.weak = false; sc.run = null;\n  sc.paused = false; sc.skip = \"\"; sc.inView = \"\"; sc.card = null;")
rep("""$("sc-dlg").addEventListener("close", scStop);""", """$("sc-dlg").addEventListener("close", () => { document.documentElement.classList.remove("scanning"); sc.idle = sc.bg = false; scStop(); });
$("sc-dlg").addEventListener("pointerdown", () => { sc.usedAt = Date.now(); });
$("sc-cam").addEventListener("click", () => { if (sc.idle) scWake(); });
function scWake(){ sc.idle = false; sc.paused = !!sc.photo; scMsg(scLooking()); return scCamera(); }""")
swap("""document.addEventListener("visibilitychange", () => {
  if (document.hidden || !$("sc-dlg").open) return;""", "// 🔦 Flash", """// in the background the camera is off; it comes back with the page
document.addEventListener("visibilitychange", () => {
  if (!$("sc-dlg").open) return;
  if (document.hidden){ if (sc.stream){ sc.bg = true; scStop(); } }
  else if (sc.bg){ sc.bg = false; scWake(); }
});
""")
rep("""  const v = $("sc-video"); if (!sc.stream || !v.videoWidth) return;
  for""", """  const v = $("sc-video"); if (sc.idle) await scWake();
  if (!sc.stream || !v.videoWidth) return;
  for""")
rep("  sc.card = null; sc.inView = \"\"; $(\"sc-res\").hidden = true;", "  sc.card = null; sc.inView = \"\"; sc.rest = null; sc.weak = false; $(\"sc-res\").hidden = true;")
rep("sc.wide = !sc.wide; sc.empty = 0;", "sc.wide = !sc.wide; sc.empty = 0; sc.rest = null; sc.scene = null; sc.gPrev = null; sc.sharpMax = 0; sc.buf = [];")
rep("sc.fn = {scRead, scCol, scMatch};", """// one picture through the live camera's rules for a single look, for tests
async function scLookNow(can, fr){
  scRaw.width = can.width; scRaw.height = can.height; scRawX.drawImage(can, 0, 0); await scAILoad();
  const q = scQuad(scRaw, fr), r = await scRun(q, fr); return {name: r.card && r.card.name, id: r.card && r.card.id, sim: r.sim, gap: r.gap, ed: r.ed, clear: scClear(r)};
}
sc.fn = {scRead, scCol, scMatch, scLookNow, scFind, scRaw};""")

open(out, "w", encoding="utf-8").write(h)
print("ok", len(h))
