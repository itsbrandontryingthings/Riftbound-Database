#!/usr/bin/env python3
"""Whose cards in a shared collection (website only, after patch_shared_collection; needs supabase_shared_owners.sql).
A "Whose cards" menu in Collection's top filter row (`#whose`, shown in a shared collection with 2+ people or with
cards nobody is sorted to): Everyone's cards / My cards (N) / Sam's cards (N) / Not sorted yet (N). Picking a person
shows Collection as if their cards were the whole collection (`shcAs` swaps `counts` for `shcView()` while the list,
the summary and the info sheet draw), and switches All to "I have". + / − then change that person's cards
(`shcAdjustAs`; `shc.who` {card: member id or "~"} goes to the server with the change, `p_who`). Members carry
`mid` (an id that isn't their account id) and `counts`; `shcLocal` mirrors the server's split right away (adds go to
the person; take-aways come from them first, then not sorted, then the others). Decks, Marketplace and the Wish List
always use everyone's cards. This visit only; Reset filters clears it.
Usage: patch_shared_owners.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

rep(".shcd .btns{display:flex;gap:8px;flex-wrap:wrap}", ".shcd .btns{display:flex;gap:8px;flex-wrap:wrap}\n#whose{max-width:100%}")
rep('<button id="s-need" aria-pressed="false">Missing</button>\n      </div>',
    '<button id="s-need" aria-pressed="false">Missing</button>\n      </div>\n      <select id="whose" hidden aria-label="Whose cards"></select>')

# var, not let: render() can run before this line on page start
rep("let shc = null;   //", "var shc = null, shcWho = \"\";   // shcWho: whose cards Collection shows (\"\" everyone, a member id, \"~\" not sorted)\n//")

# Collection's list, summary and info sheet show the picked person's cards
rep("function renderList(){\n", "function renderList(){ const w = $(\"whose\"); if (w && w.value !== (shcWho || \"\")) w.value = shcWho || \"\"; return shcAs(renderList0); }\nfunction renderList0(){\n")
rep("function renderSummary(){\n", "function renderSummary(){ return shcAs(renderSummary0); }\nfunction renderSummary0(){\n")
rep("function renderInfo(c){\n", "function renderInfo(c){ return shcAs(() => renderInfo0(c)); }\nfunction renderInfo0(c){\n")
rep('<span>You own <b id="lb-n">', '<span>${shcOwnLbl()} <b id="lb-n">')
rep("function adjust(id, d){\n  const n = Math.max(0, (counts[id]||0) + d);",
    "function adjust(id, d){\n  if (shc && shcWho) return shcAdjustAs(id, d);\n  const n = Math.max(0, (counts[id]||0) + d); shcLocal(id, n - (counts[id]||0));")
rep("function activeFilters(){ return ", "function activeFilters(){ return (shcWho ? 1 : 0) + ")
rep('$("freset").addEventListener("click", () => {\n  Object.assign(st, {', '$("freset").addEventListener("click", () => {\n  shcWho = "";\n  Object.assign(st, {')

# send whose cards each change is to; keep that across refreshes; redraw a person's view when theirs change
rep('  let res; try { res = await sb.rpc("rb_shared_apply", { p_delta: delta }); } catch(e){ res = {error: e}; }',
    '  const who = {}; for (const k of Object.keys(delta)) if (shc.who && shc.who[k]) who[k] = shc.who[k];\n'
    '  let res; try { res = await sb.rpc("rb_shared_apply", Object.keys(who).length ? { p_delta: delta, p_who: who } : { p_delta: delta }); } catch(e){ res = {error: e}; }\n'
    '  if (!res.error && shc) for (const k of Object.keys(who)) if (shc.who[k] === who[k]) delete shc.who[k];')
rep("priv: shc ? shc.priv : {...counts} };", "priv: shc ? shc.priv : {...counts}, who: (shc && shc.who) || {} };")
rep("function shcRedraw(was){ LS.set(\"rb-counts\", counts); if (JSON.stringify(counts) !== was) render(); }",
    "function shcRedraw(was){ LS.set(\"rb-counts\", counts); if (shcWho || JSON.stringify(counts) !== was) render(); }")
rep('const btn = $("shc-open"), line = $("shc-line"); if (!btn) return;', 'const btn = $("shc-open"), line = $("shc-line"); if (!btn) return; shcWhoMenu();')
rep('const who = shc.members.map(m => `<b>${esc(m.name)}</b>${m.me ? " (you)" : ""}`).join(", ");',
    'const who = shc.members.map(m => `<b>${esc(m.name)}</b>${m.me ? " (you)" : ""}${m.counts ? ` · ${shcTotal(m.counts)} card${shcTotal(m.counts) === 1 ? "" : "s"}` : ""}`).join(", ");')

rep("window.rbShared = {", r'''// ---- whose cards (supabase_shared_owners.sql)
function shcView(){
  if (!shc || !shcWho) return counts;
  if (shcWho === "~"){ const o = {}; for (const [k, v] of Object.entries(counts)){ const u = v - shc.members.reduce((a, m) => a + ((m.counts || {})[k] || 0), 0); if (u > 0) o[k] = u; } return o; }
  const m = shc.members.find(m => m.mid === shcWho); return (m && m.counts) || {};
}
function shcAs(fn){
  if (!shcWho || !shc) return fn();
  const real = counts; counts = shcView();
  try { return fn(); } finally { counts = real; }
}
function shcOwnLbl(){
  const m = shc && shcWho && shc.members.find(m => m.mid === shcWho);
  return shcWho === "~" && shc ? "Not sorted yet:" : m && !m.me ? `${esc(m.name)} owns` : "You own";
}
// mirror of the server's split, so the menu and a person's view change at once (the server's answer replaces it)
function shcLocal(id, d, tgt){
  if (!shc || !d || !shc.members.every(m => m.mid)) return;
  const ms = shc.members, me = ms.find(m => m.me); if (!me) return;
  const t = tgt === "~" ? null : (ms.find(m => m.mid === (tgt || me.mid)) || me);
  const get = m => (m.counts && m.counts[id]) || 0, put = (m, v) => { m.counts = {...(m.counts || {})}; if (v > 0) m.counts[id] = v; else delete m.counts[id]; };
  if (d > 0){ if (t) put(t, get(t) + d); return; }
  const tot = counts[id] || 0; let take = Math.min(-d, tot);
  const un = Math.max(0, tot - ms.reduce((a, m) => a + get(m), 0));
  if (t){ const n = Math.min(get(t), take); put(t, get(t) - n); take -= n; }
  take -= Math.min(un, take);
  for (const m of ms.filter(m => m !== t).sort((a, b) => get(b) - get(a))){ if (take <= 0) break; const n = Math.min(get(m), take); put(m, get(m) - n); take -= n; }
}
function shcAdjustAs(id, d){
  if (d < 0 && !(shcView()[id] || 0)) return 0;
  const before = counts[id] || 0, n = Math.max(0, before + d);
  shcLocal(id, n - before, shcWho);
  if (n) counts[id] = n; else delete counts[id];
  shc.who = shc.who || {}; shc.who[id] = shcWho;
  renderSummary(); renderList(); queueSave(); shcWhoMenu();
  if (dkOnTab()) renderDecks();
  if (st.tab === "shop") renderShop();
  if (wish._shop && wish._shop.shared && typeof syncShared === "function") syncShared();
  return shcView()[id] || 0;
}
const shcUnsorted = () => { if (!shc) return 0; let u = 0; for (const [k, v] of Object.entries(counts)) u += Math.max(0, v - shc.members.reduce((a, m) => a + ((m.counts || {})[k] || 0), 0)); return u; };
function shcWhoMenu(){
  const sel = $("whose"); if (!sel) return;
  const ms = shc ? shc.members : [], ok = !!shc && ms.length && ms.every(m => m.mid);
  const un = ok ? shcUnsorted() : 0, show = ok && (ms.length > 1 || un > 0);
  if (!show || (shcWho && shcWho !== "~" && !ms.some(m => m.mid === shcWho)) || (shcWho === "~" && !un)) shcWho = "";
  sel.hidden = !show; if (!show) return;
  const opts = [["", "👥 Everyone's cards"]].concat(ms.map(m => [m.mid, (m.me ? "My cards" : `${m.name}'s cards`) + ` (${shcTotal(m.counts || {})})`]), un ? [["~", `Not sorted yet (${un})`]] : []);
  const html = opts.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("");
  if (sel.dataset.h !== html){ sel.innerHTML = html; sel.dataset.h = html; }
  sel.value = shcWho;
}
$("whose").addEventListener("change", e => {
  shcWho = e.target.value; if (shcWho && st.show === "all") st.show = "have";
  st.limit = PAGE; st.page = 0; syncControls(); render();
});
window.rbShared = { get who(){ return shcWho; },''')

open(out, "w", encoding="utf-8").write(h)
print("ok", len(h))
