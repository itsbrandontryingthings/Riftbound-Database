#!/usr/bin/env python3
"""Steadier live scanning (website only, last; after patch_scan, patch_scan_ai and patch_scan_mem).
The first card scanned used to come up wrong: the scanner started looking the moment the camera opened, while the camera
was still focusing and the card was still moving into the frame, and two blurry looks of the same scene gave the same
wrong card, which passed the "read twice in a row" check.
For the live camera with the picture model (Take a Photo, 📸 Scan Now and the text-reading fallback are unchanged):
1. Sharp and still (`scGate`): a small grey copy of each picture (`scGray`) is compared with the one before
   (`SC_MOVE`: moving = skipped) and its sharpness with the sharpest seen lately (`SC_SHARP`: refocusing = skipped).
   Skipped pictures never reach the model, so it isn't kept busy with junk. After `SC_SKIPMAX` skips in a row one is
   looked at anyway (dim light, a plain table), still under the rules below.
2. Warm-up: nothing is read for `SC_WARM` ms after the camera starts.
3. A clear winner only (`scBest`): the best match must beat the best *different card* (reprints of the same art
   don't count) by `SC_GAP`, and score `SC_OK` or more; otherwise "Hold still…" and keep looking.
4. Looks are averaged (`sc.buf`, up to 3 sharp looks of the same scene in 2.5 s): the card is picked from the average,
   which replaces "the same card twice in a row". A look that is very sure on its own (`SC_SURE` + `SC_GAP_SURE`) is
   taken at once. Battlefields (and ▭ Battlefield) still go through scFind, whose text reading tells them apart.
`rbScan.ai` gains `other` (the best different card's score) and `gap` is now against it; `rbScan.gate` = the last gate
numbers {move, sharp, max}, for tests.
Usage: patch_scan_steady.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# one ranking for every look: centred, unit-length numbers -> best card, and how far ahead of the best other card it is
rep('''async function scAIMatch(src){
  const a = await scAILoad(), v = await a.m.vector(src), d = a.dim;
  let n = 0; for (let j = 0; j < d; j++){ v[j] -= a.mean[j]; n += v[j] * v[j]; } n = (Math.sqrt(n) || 1) * 127;
  const sims = new Float32Array(a.keys.length); let best = -2, bi = -1, second = -2;
  for (let i = 0, o = 0; i < a.keys.length; i++, o += d){
    let s = 0; for (let j = 0; j < d; j++) s += a.vecs[o + j] * v[j];
    sims[i] = s /= n;
    if (s > best){ second = best; best = s; bi = i; } else if (s > second) second = s;
  }
  sc.ai = {key: a.keys[bi], sim: best, gap: best - second};
  if (best < SC_MIN) return null;
  const pool = [];
  sims.forEach((s, i) => { if (s >= best - SC_SAME) pool.push(...(a.by[a.keys[i]] || [])); });
  const same = pool.filter(c => norm(c.name) === norm((a.by[a.keys[bi]] || pool)[0].name));
  return same.length ? scPrint(same) : null;
}''', '''async function scVec(src){        // the picture's numbers, centred and made unit length
  const a = await scAILoad(), v = await a.m.vector(src), d = a.dim;
  let n = 0; for (let j = 0; j < d; j++){ v[j] -= a.mean[j]; n += v[j] * v[j]; } n = Math.sqrt(n) || 1;
  for (let j = 0; j < d; j++) v[j] /= n;
  return v;
}
function scBest(v){
  const a = scAI, d = a.dim, K = a.keys.length;
  if (!a.nameOf) a.nameOf = a.keys.map(k => norm(((a.by[k] || [])[0] || {}).name || k));
  const sims = new Float32Array(K); let best = -2, bi = -1;
  for (let i = 0, o = 0; i < K; i++, o += d){
    let s = 0; for (let j = 0; j < d; j++) s += a.vecs[o + j] * v[j];
    sims[i] = s /= 127;
    if (s > best){ best = s; bi = i; }
  }
  const nm = a.nameOf[bi]; let other = -2;
  for (let i = 0; i < K; i++) if (sims[i] > other && a.nameOf[i] !== nm) other = sims[i];
  let oi = -1; for (let i = 0; i < K; i++) if (sims[i] === other && a.nameOf[i] !== nm){ oi = i; break; }
  sc.ai = {key: a.keys[bi], sim: best, gap: best - other, other, otherName: oi >= 0 ? a.nameOf[oi] : "", name: nm};
  const pool = [];
  sims.forEach((s, i) => { if (s >= best - SC_SAME && a.nameOf[i] === nm) pool.push(...(a.by[a.keys[i]] || [])); });
  return {sim: best, gap: best - other, card: pool.length ? scPrint(pool) : null};
}
async function scAIMatch(src){
  const r = scBest(await scVec(src));
  return r.sim < SC_MIN ? null : r.card;
}''')

# the live loop: only sharp, still pictures are looked at, and the card comes from averaged looks
rep('''    scGrab(v);
    const c = await scFind();
    if (sc.paused || !$("sc-dlg").open) return;
    scSaw(c);
  } catch(e){''', '''    scGrab(v);
    const r = await scSteady();
    if (sc.paused || !$("sc-dlg").open) return;
    if (r){ if (r.sure && r.c) sc.run = {k: norm(r.c.name)}; scSaw(r.c); }
  } catch(e){''')
rep('''  const v = $("sc-video"); v.srcObject = sc.stream; try { await v.play(); } catch(e){}''',
    '''  const v = $("sc-video"); v.srcObject = sc.stream; try { await v.play(); } catch(e){}
  sc.camAt = Date.now(); sc.buf = []; sc.gPrev = null; sc.sharpMax = 0; sc.skips = 0;''')
rep('''window.rbScan = sc;''', '''window.rbScan = sc;
// ---- steadier live scanning (patch_scan_steady): see scSteady
const SC_WARM = 1000, SC_MOVE = 7, SC_SHARP = 0.55, SC_SKIPMAX = 8, SC_OK = 0.5, SC_GAP = 0.04, SC_GAP_SURE = 0.08;
const scSm = document.createElement("canvas"), scSmx = scSm.getContext("2d", {willReadFrequently: true});
function scGray(){        // a 96-wide grey copy of the picture in the frame
  const W = 96, H = Math.max(1, Math.round(scCan.height * W / scCan.width));
  if (scSm.width !== W) scSm.width = W;
  if (scSm.height !== H) scSm.height = H;
  scSmx.drawImage(scCan, 0, 0, W, H);
  const px = scSmx.getImageData(0, 0, W, H).data, g = new Float32Array(W * H);
  for (let i = 0; i < g.length; i++) g[i] = px[i * 4] * 0.3 + px[i * 4 + 1] * 0.59 + px[i * 4 + 2] * 0.11;
  g.w = W; g.h = H; return g;
}
const scDiff = (a, b) => { if (!a || !b || a.length !== b.length) return 255; let s = 0; for (let i = 0; i < a.length; i++) s += Math.abs(a[i] - b[i]); return s / a.length; };
function scSharp(g){      // edge strength for the picture's contrast: low = blurry
  const W = g.w, H = g.h; let s = 0, n = 0, m = 0, q = 0;
  for (let i = 0; i < g.length; i++){ m += g[i]; q += g[i] * g[i]; }
  m /= g.length; const sd = Math.sqrt(Math.max(0, q / g.length - m * m));
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++){ const i = y * W + x; s += Math.abs(4 * g[i] - g[i - 1] - g[i + 1] - g[i - W] - g[i + W]); n++; }
  return n ? s / n / (sd + 8) : 0;
}
// true = look at this picture; false = skip it (moving, refocusing, or the camera has only just started)
function scGate(){
  if (Date.now() - (sc.camAt || 0) < SC_WARM) return false;
  const g = scGray(), prev = sc.gPrev; sc.gPrev = g;
  const move = scDiff(g, prev), sharp = scSharp(g);
  sc.sharpMax = Math.max(sharp, (sc.sharpMax || 0) * 0.97);
  sc.gate = {move, sharp, max: sc.sharpMax};
  if (move > SC_MOVE) sc.buf = [];                          // a new scene: start the average again
  if ((move > SC_MOVE || sharp < sc.sharpMax * SC_SHARP) && ++sc.skips < SC_SKIPMAX){
    if (!sc.card && sc.skips >= 3) scMsg("Hold the card still…");
    return false;
  }
  sc.skips = 0; sc.lastG = g; return true;
}
// one live look: null = no answer this time; {c, sure} otherwise (c null = no card there)
async function scSteady(){
  if (sc.noAI) return {c: await scFind(), sure: false};
  try { await scAILoad(); } catch(e){ sc.noAI = true; return {c: await scFind(), sure: false}; }
  if (!scGate()) return null;
  if (sc.wide) return {c: await scFind(), sure: false};      // battlefields: picture + text, read twice in a row
  const v = await scVec(scCan), now = Date.now();
  sc.buf = (sc.buf || []).filter(b => now - b.t < 2500).concat([{v, t: now}]).slice(-3);
  const one = scBest(v);
  if (one.sim < SC_MIN){ sc.buf = []; return {c: null, sure: false}; }
  if (one.card && one.card.type === "Battlefield") return {c: await scFind(), sure: false};
  if (one.sim >= SC_SURE && one.gap >= SC_GAP_SURE) return {c: one.card, sure: true};
  if (sc.buf.length >= 2){
    const d = v.length, avg = new Float32Array(d);
    for (const b of sc.buf) for (let j = 0; j < d; j++) avg[j] += b.v[j];
    let n = 0; for (let j = 0; j < d; j++) n += avg[j] * avg[j]; n = Math.sqrt(n) || 1;
    for (let j = 0; j < d; j++) avg[j] /= n;
    const r = scBest(avg);
    if (r.sim >= SC_OK && r.gap >= SC_GAP && r.card) return {c: r.card, sure: true};
    if (r.sim < SC_MIN && sc.buf.length >= 3) return {c: null, sure: false};
  }
  if (!sc.card) scMsg("Hold still… checking which card this is.");
  return null;
}''')

open(out, "w", encoding="utf-8").write(h)
print("ok", len(h))
