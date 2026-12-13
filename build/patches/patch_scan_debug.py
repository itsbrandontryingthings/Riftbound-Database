#!/usr/bin/env python3
"""Hidden scanner report (website only, after patch_scan_steady), for finding out what a real phone's camera gives the
scanner. Turned on by opening the site with ?scandebug (kept in localStorage rb-scan-debug; ?scandebug=off turns it
off). The scanner then shows, under the camera, its first 12 looks since it opened (`scDbg`): the exact picture handed
to the card reader (or the frame that was skipped), why it was skipped (warming up / moving / blurry), the best match,
its score and lead over the next different card, and which look's card was shown. Plus the camera's reported size,
the video element's size, the frame's position and the phone's browser, so a wrong crop shows up.
Normal visitors see nothing.
Usage: patch_scan_debug.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

rep('<p class="sc-msg" id="sc-msg" aria-live="polite"></p></div>',
    '<p class="sc-msg" id="sc-msg" aria-live="polite"></p></div>\n        <div class="sc-dbg" id="sc-dbg" hidden></div>')
rep(".sc-snap{width:100%;font-size:17px;padding:12px}", """.sc-snap{width:100%;font-size:17px;padding:12px}
.sc-dbg{font:12px/1.35 ui-monospace,Consolas,monospace;color:var(--muted);display:grid;gap:4px;border:1px dashed var(--warn);border-radius:8px;padding:6px;overflow-wrap:anywhere}
.sc-dbg b{color:var(--warn)} .sc-dbg .r{display:grid;grid-template-columns:44px minmax(0,1fr);gap:6px;align-items:center}
.sc-dbg img{width:44px;border-radius:3px;background:#000} .sc-dbg .shown{color:var(--ok);font-weight:700}""")

# why a picture was skipped
rep("  if (Date.now() - (sc.camAt || 0) < SC_WARM) return false;", "  if (Date.now() - (sc.camAt || 0) < SC_WARM){ sc.gateWhy = \"warming up\"; return false; }")
rep("  if ((move > SC_MOVE || sharp < sc.sharpMax * SC_SHARP) && ++sc.skips < SC_SKIPMAX){",
    "  sc.gateWhy = move > SC_MOVE ? \"moving\" : sharp < sc.sharpMax * SC_SHARP ? \"blurry\" : \"read\";\n"
    "  if ((move > SC_MOVE || sharp < sc.sharpMax * SC_SHARP) && ++sc.skips < SC_SKIPMAX){")
rep("  sc.skips = 0; sc.lastG = g; return true;", "  sc.skips = 0; sc.lastG = g; if (sc.gateWhy !== \"read\") sc.gateWhy = \"read anyway (\" + sc.gateWhy + \")\"; return true;")
rep("    const r = await scSteady();", "    sc.ai = null; sc.gateWhy = \"\"; const r = await scSteady(); scDbg(r);")
rep("function scOpen(){", "function scOpen(){\n  sc.dbg = []; scDbgDraw();")

rep("window.rbScan = sc;", r'''window.rbScan = sc;
// ---- hidden scanner report (?scandebug): the first 12 looks since the scanner opened
try { const q = new URLSearchParams(location.search).get("scandebug"); if (q !== null) localStorage.setItem("rb-scan-debug", q === "off" ? "" : "1"); } catch(e){}
const SC_DBG = (() => { try { return !!localStorage.getItem("rb-scan-debug"); } catch(e){ return false; } })();
const scDbgCan = document.createElement("canvas");
function scDbg(r){
  if (!SC_DBG || !sc.dbg || sc.dbg.length >= 12) return;
  const v = $("sc-video"), W = 88; scDbgCan.width = W; scDbgCan.height = Math.round(scCan.height * W / (scCan.width || 1)) || 1;
  scDbgCan.getContext("2d").drawImage(scCan, 0, 0, scDbgCan.width, scDbgCan.height);
  const n = sc.dbg.length + 1, ai = sc.ai, t = ((Date.now() - (sc.camAt || Date.now())) / 1000).toFixed(1);
  let txt = `#${n} ${t}s ${sc.gateWhy || "read"}`;
  if (ai) txt += ` · best ${esc(ai.name || ai.key)} ${ai.sim.toFixed(2)} (lead ${ai.gap.toFixed(2)} over ${esc(ai.otherName || "?")})`;
  if (r) txt += r.c ? (r.sure ? ` → <span class="shown">${esc(r.c.name)}</span>` : ` → maybe ${esc(r.c.name)} (needs a 2nd look)`) : " → no card";
  else if (ai) txt += " → not sure yet";
  sc.dbg.push({img: scDbgCan.toDataURL("image/jpeg", 0.6), txt, cam: `camera ${v.videoWidth}×${v.videoHeight} · picture read ${scCan.width}×${scCan.height}`});
  scDbgDraw();
}
function scDbgDraw(){
  const el = $("sc-dbg"); if (!el) return; el.hidden = !SC_DBG; if (!SC_DBG) return;
  const v = $("sc-video"), b = $("sc-cam").getBoundingClientRect(), f = $("sc-frame").getBoundingClientRect();
  el.innerHTML = `<div><b>Scanner report</b> (first 12 looks since opening) · screen ${innerWidth}×${innerHeight} · camera box ${Math.round(b.width)}×${Math.round(b.height)} · frame ${Math.round(f.width)}×${Math.round(f.height)} at ${Math.round(f.left - b.left)},${Math.round(f.top - b.top)} · ${esc(navigator.userAgent.replace(/^Mozilla\/5\.0 /, "").slice(0, 140))}</div>`
    + (sc.dbg || []).map(d => `<div class="r"><img src="${d.img}" alt=""><span>${d.txt}<br>${d.cam}</span></div>`).join("");
}''')

open(out, "w", encoding="utf-8").write(h)
print("ok", len(h))
