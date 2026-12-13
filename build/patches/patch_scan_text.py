#!/usr/bin/env python3
"""Scanner: the card's text must agree with the picture (website only, after patch_scan_debug).
Foil glare and look-alike art (dark purple Evelynn - In Control vs Bedeviling Stranger / Edge of Night) can fool the
picture match. Unless the picture is very sure (score >= SC_TRUST and SC_TRUST_GAP ahead of the next different card),
the text reader (Tesseract, the same one battlefields use) reads the card and the answer must agree with one of the
picture's shortlist (`top`: every different card within SC_SHORT of the best):
  1. a collector line ("RAD · 109/167") pointing at a shortlisted card = that exact printing;
  2. a shortlisted name read on the card (80% of its letters), tallest text first;
  3. a shortlisted rune (scRune);
  4. (live camera / not strict) the text alone, when scMatch is sure of a card the picture didn't shortlist.
Text unreadable: the picture alone is taken if it's SC_GAP_SURE ahead; otherwise the scanner keeps looking, reading the
text again every 1.5 s, and after 3 tries takes the picture's answer. One text result is kept per scene (`sc.txtMemo`,
cleared when the camera sees movement), so a card left in view isn't read again and again.
Usage: patch_scan_text.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# the picture's shortlist
rep("""  sc.ai = {key: a.keys[bi], sim: best, gap: best - other, other, otherName: oi >= 0 ? a.nameOf[oi] : "", name: nm};""",
    """  const tb = {}; for (let i = 0; i < K; i++) if (sims[i] >= best - SC_SHORT){ const k = a.nameOf[i]; if (!(tb[k] >= sims[i])) tb[k] = sims[i]; }
  const top = Object.entries(tb).sort((x, y) => y[1] - x[1]).slice(0, 12).map(([k, s]) => ({k, sim: s}));
  sc.ai = {key: a.keys[bi], sim: best, gap: best - other, other, otherName: oi >= 0 ? a.nameOf[oi] : "", name: nm, top};""")
rep("""  return {sim: best, gap: best - other, card: pool.length ? scPrint(pool) : null};""",
    """  return {sim: best, gap: best - other, card: pool.length ? scPrint(pool) : null, top};""")

# a new scene forgets the text result
rep("  if (move > SC_MOVE) sc.buf = [];", "  if (move > SC_MOVE){ sc.buf = []; sc.txtMemo = null; sc.txtTries = 0; }")

# live loop: the text has to agree
rep("""  if (one.sim >= SC_SURE && one.gap >= SC_GAP_SURE) return {c: one.card, sure: true};
  if (sc.buf.length >= 2){
    const d = v.length, avg = new Float32Array(d);
    for (const b of sc.buf) for (let j = 0; j < d; j++) avg[j] += b.v[j];
    let n = 0; for (let j = 0; j < d; j++) n += avg[j] * avg[j]; n = Math.sqrt(n) || 1;
    for (let j = 0; j < d; j++) avg[j] /= n;
    const r = scBest(avg);
    if (r.sim >= SC_OK && r.gap >= SC_GAP && r.card) return {c: r.card, sure: true};
    if (r.sim < SC_MIN && sc.buf.length >= 3) return {c: null, sure: false};
  }""", """  let pic = null, cand = one;                                // pic = the picture's answer, if it has one
  if (one.sim >= SC_SURE && one.gap >= SC_GAP_SURE) pic = one;
  else if (sc.buf.length >= 2){
    const d = v.length, avg = new Float32Array(d);
    for (const b of sc.buf) for (let j = 0; j < d; j++) avg[j] += b.v[j];
    let n = 0; for (let j = 0; j < d; j++) n += avg[j] * avg[j]; n = Math.sqrt(n) || 1;
    for (let j = 0; j < d; j++) avg[j] /= n;
    const r = scBest(avg); cand = r;
    if (r.sim >= SC_OK && r.gap >= SC_GAP && r.card) pic = r;
    else if (r.sim < SC_MIN && sc.buf.length >= 3) return {c: null, sure: false};
  }
  if (pic && pic.sim >= SC_TRUST && pic.gap >= SC_TRUST_GAP){ sc.txtWhy = "picture very sure"; return {c: pic.card, sure: true}; }
  if (pic || sc.buf.length >= 2){                           // check the name and collector number
    const t = await scText(cand.top, false);
    if (sc.paused || !$("sc-dlg").open) return null;
    if (t) return {c: t.c, sure: true};
    if (pic && (pic.gap >= SC_GAP_SURE || (sc.txtTries || 0) >= 3)){ sc.txtWhy += ", picture alone"; return {c: pic.card, sure: true}; }
  }""")

# Take a Photo / Scan Now: the same check
rep("""      if (sc.ai.sim >= SC_SURE || sc.ai.sim < 0.4) return c;""",
    """      if (!sc.wide && !(c && c.type === "Battlefield") && sc.ai.sim >= 0.3 && !(sc.ai.sim >= SC_TRUST && sc.ai.gap >= SC_TRUST_GAP)){
        sc.txtMemo = null; const t = await scText(sc.ai.top, !c);   // no card by picture: only a shortlisted one may come from the text
        if (t) return t.c;
      }
      if (sc.ai.sim >= SC_SURE || sc.ai.sim < 0.4) return c;""")

rep("async function scAIMatch(src){", r'''// ---- the card's text must agree with the picture (patch_scan_text)
const SC_TRUST = 0.62, SC_TRUST_GAP = 0.15, SC_SHORT = 0.15;
function scAgree(d, top, strict){
  const words = [];
  for (const x of d.words || []){
    if (x.confidence < 25) continue;
    for (const w of norm(x.text).replace(/[^a-z0-9' ]/g, " ").split(" ")){ const k = scKey(w); if (k.length >= 2) words.push({w: k, h: x.bbox.y1 - x.bbox.y0}); }
  }
  const names = new Set(top.map(t => t.k)), R = scRead(words);
  for (const cl of scCol(d.text || "")){ const c = cl.cards.find(c => names.has(norm(c.name))); if (c) return {c, why: "number " + scLabel(c)}; }
  const hit = R.list.find(x => names.has(x.k));
  if (hit) return {c: scPrint(groups[hit.k]), why: "name"};
  const rn = scRune(d); if (rn && rn.c && names.has(norm(rn.c.name))) return {c: rn.c, why: "rune"};
  if (!strict){ const m = scMatch(d); if (m && m.sure && m.c){ return {c: m.c, why: "text only"}; } }
  return null;
}
// reads the card's text (up to SC_LOOKS looks) and returns {c, why} when it agrees with the picture's shortlist, else null
async function scText(top, strict){
  if (!top || !top.length) return null;
  const memo = sc.txtMemo, now = Date.now();
  if (memo && (memo.r ? top.some(t => t.k === norm(memo.r.c.name)) : memo.k === top[0].k && now - memo.t < 1500)){ sc.txtWhy = memo.why; return memo.r; }
  let w; try { w = await scLoad(); } catch(e){ sc.txtWhy = "text reader didn't load"; return null; }
  sc.reading = (sc.reading || 0) + 1; sc.txtTries = (sc.txtTries || 0) + 1;
  let all = {text: "", words: []}, r = null;
  try {
    for (const [i, [tm, flip]] of SC_LOOKS.entries()){
      if (i && sc.paused && !sc.photo) break;
      if (sc.tm !== tm){ await w.setParameters({thresholding_method: tm}); sc.tm = tm; }
      const d = (await w.recognize(flip ? scFlipped() : scCan)).data; sc.reads = (sc.reads || 0) + 1;
      all = {text: all.text + "\n" + d.text, words: [...all.words, ...(d.words || [])]};
      r = scAgree(all, top, strict); if (r) break;
    }
  } finally { sc.reading--; scRecycle(!$("sc-dlg").open); }
  sc.txtWhy = r ? "text: " + r.why + " → " + r.c.name : "text unreadable";
  sc.txtMemo = {k: top[0].k, r, t: Date.now(), why: sc.txtWhy};
  return r;
}
async function scAIMatch(src){''')

# the report says what the text check did
rep("""  if (r) txt += r.c ? (r.sure""", """  if (sc.txtWhy) txt += ` · ${esc(sc.txtWhy)}`;
  if (r) txt += r.c ? (r.sure""")
rep("""    sc.ai = null; sc.gateWhy = ""; const r = await scSteady(); scDbg(r);""",
    """    sc.ai = null; sc.gateWhy = ""; sc.txtWhy = ""; const r = await scSteady(); scDbg(r);""")
rep("sc.photo = true; clearTimeout(sc.t);", "sc.photo = true; sc.txtWhy = \"\"; clearTimeout(sc.t);")

# get the text reader ready while the camera starts, so the first check isn't slow
rep("""  scAILoad().catch(() => { sc.noAI = true; return scLoad(); }).then(() => {""",
    """  scAILoad().then(() => { scLoad().catch(() => {}); }, () => { sc.noAI = true; return scLoad(); }).then(() => {""")

open(out, "w", encoding="utf-8").write(h)
print("ok", len(h))
