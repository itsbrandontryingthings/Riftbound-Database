#!/usr/bin/env python3
"""Shared collections (website only, last; needs build/sql/supabase_shared_collections.sql).
Two to six accounts share one set of card counts, like a bulk box a couple both use. Only the counts are shared:
decks, Dream Decks, the wish list and the shopping list stay in each person's own row of "collections".

"👥 Shared Collection" in the account bar (`#shc-open`, signed in only; hidden while the SQL hasn't been run,
`shcOff`) opens `#shc-dlg`: Start one (it begins with your cards, you get an 8-character code) or Join with a code
(add your cards to it, or not if they're already counted in it). Inside one: the members, the code + invite link
(`#join=CODE`, opens the dialog with the code filled in, after signing in if needed), Rename, and Leave (keep a copy
of the shared cards, or go back to the cards you had before joining: those stay untouched in your own row, `shc.priv`).

While in one, `counts` is the shared counts. Changes are sent as + / − per card (`rb_shared_apply`, added up on the
server in one step), never the whole list, so two people changing cards at the same time can't undo each other.
`shc.base` = the counts the server last sent; anything in `counts` that differs from it hasn't been sent yet and is
kept when the partner's changes come in (`shcApply`). Checked every 20 s while the page is visible and on coming
back to it (cloudLoad ends with `shcRefresh`). `window.rbShared` is for tests.
Usage: patch_shared_collection.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# ---------- styles
rep("#auth .row{display:flex;gap:8px;justify-content:space-between;align-items:center;flex-wrap:wrap}", """#auth .row{display:flex;gap:8px;justify-content:space-between;align-items:center;flex-wrap:wrap}
.shc-line{font-size:13.5px;color:var(--muted);margin:8px 0 0;max-width:80ch}
.shc-line b{color:var(--fg)}
#shc-dlg{border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--fg);padding:18px;max-width:min(470px,calc(100vw - 32px));width:100%;max-height:calc(100dvh - 32px);overflow:auto}
#shc-dlg::backdrop{background:rgb(5 6 10 / .78)}
.shcd{display:grid;gap:12px}
.shcd h2{font-family:var(--display);font-size:19px;margin:0}
.shcd h3{font-family:var(--display);font-size:15px;margin:0;color:var(--accent)}
.shcd p{margin:0}
.shcd .row{display:flex;gap:8px;justify-content:space-between;align-items:center;flex-wrap:wrap}
.shcd .box{border:1px solid var(--line);border-radius:10px;padding:12px;display:grid;gap:10px;background:var(--bg)}
.shcd label{display:grid;gap:4px;font-size:14px;color:var(--muted)}
.shcd label.opt{display:flex;gap:8px;align-items:flex-start;color:var(--fg)}
.shcd label.opt input{margin-top:3px}
.shcd input[type=text]{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 12px;font:inherit;color:var(--fg);min-width:0}
.shcd .code{font-family:var(--display);font-size:24px;letter-spacing:.14em;color:var(--fg)}
.shcd .who{font-size:14px} .shcd .who b{color:var(--fg)}
.shcd .msg{font-size:13.5px;min-height:1.2em} .shcd .msg.err{color:var(--fury)} .shcd .msg.ok{color:var(--ok)}
.shcd .btns{display:flex;gap:8px;flex-wrap:wrap}""")

# ---------- account bar button, the "shared with" line, and the dialog
rep('<span class="who" id="acct-who"></span>',
    '<span class="who" id="acct-who"></span><button class="btn" id="shc-open" hidden>👥 Shared Collection</button>')
rep('<button class="btn" id="acct-out" hidden>Sign out</button></div>',
    '<button class="btn" id="acct-out" hidden>Sign out</button></div>\n    <p class="shc-line" id="shc-line" hidden></p>')
rep('  </form></dialog>\n\n  <nav class="tabs"',
    '  </form></dialog>\n'
    '  <dialog id="shc-dlg" aria-labelledby="shc-title"><div class="shcd">\n'
    '    <div class="row"><h2 id="shc-title">Shared Collection</h2><button type="button" class="btn" id="shc-x" aria-label="Close">×</button></div>\n'
    '    <div class="shcd" id="shc-body"></div>\n'
    '    <p class="msg" id="shc-msg" aria-live="polite"></p>\n'
    '  </div></dialog>\n\n  <nav class="tabs"')

# ---------- hooks into the account saving
rep("const cloudRow = me => Object.assign({ id: me.id, counts, decks:",
    "let shc = null;   // the shared collection you're in: {id, name, code, members, base: server counts, priv: your own counts from before}\n"
    "const cloudRow = me => Object.assign({ id: me.id, counts: shc ? shc.priv : counts, decks:")
rep("    counts = data.counts || {}; customDecks = Array.isArray(data.decks) ? data.decks : [];",
    "    if (shc) shc.priv = data.counts || {}; else counts = data.counts || {};\n    customDecks = Array.isArray(data.decks) ? data.decks : [];")
rep("    cloudReady = true; cloudSave(); render();\n  }\n}",
    "    cloudReady = true; cloudSave(); render();\n  }\n  shcRefresh();\n}")
rep('function queueSave(){\n  LS.set("rb-counts", counts); cloudSave();',
    'function queueSave(){\n  LS.set("rb-counts", counts); cloudSave(); shcQueue();')
rep("if (sb){ try { await cloudFlush(); await flushShared(); } catch(e){}",
    "if (sb){ try { await shcFlush(); await cloudFlush(); await flushShared(); } catch(e){}")
rep("  counts = {}; customDecks = []; wish = {}; LS.set(\"rb-counts\", counts);",
    "  shc = null; shcShow(); counts = {}; customDecks = []; wish = {}; LS.set(\"rb-counts\", counts);")
rep("if (u && changed){ cloudReady = false; cloudLoad(); sb_onSignedIn(); }",
    "if (u && changed){ shc = null; cloudReady = false; cloudLoad(); sb_onSignedIn(); }")
rep("    if (!u){ cloudReady = false; }", "    if (!u){ cloudReady = false; shc = null; shcShow(); }")
rep('  $("acct-note").hidden = !!cloudUser;\n}', '  $("acct-note").hidden = !!cloudUser;\n  shcShow();\n}')

# ---------- the shared collection itself
rep('openSharedFromURL();\naddEventListener("hashchange", openSharedFromURL);', r'''// ---- shared collections (supabase_shared_collections.sql): card counts shared by 2-6 accounts; decks, wish list and shopping list stay each person's own
let shcOff = false, shcBusy = 0, shcTimer = null, shcAgain = false, shcLeaving = false;
const shcDiff = (a, b) => { const d = {}; for (const k of new Set([...Object.keys(a), ...Object.keys(b)])){ const n = (a[k] || 0) - (b[k] || 0); if (n) d[k] = n; } return d; };
const shcAdd = (a, d) => { const o = {...a}; for (const [k, n] of Object.entries(d)){ const v = Math.max(0, Math.min(999, (o[k] || 0) + n)); if (v) o[k] = v; else delete o[k]; } return o; };
const shcCode = c => String(c || "").replace(/(.{4})(?=.)/g, "$1-");
const shcMissing = e => /Could not find the function|schema cache|PGRST202|42883/i.test((e && (e.message + " " + e.code)) || "");
const shcErr = e => { const m = String((e && e.message) || ""); return /that code/i.test(m) ? "No shared collection has that code. Check it and try again."
  : /full/i.test(m) ? "That shared collection already has 6 people in it." : /already in/i.test(m) ? "You're already in a shared collection. Leave it first."
  : /name must/i.test(m) ? m.charAt(0).toUpperCase() + m.slice(1) + "." : "Couldn't reach the shared collection. Check your connection and try again."; };
const shcTotal = c => Object.values(c).reduce((a, b) => a + b, 0);
function shcRedraw(was){ LS.set("rb-counts", counts); if (JSON.stringify(counts) !== was) render(); }
// take the server's counts, keeping any change made here that hasn't been sent yet
function shcApply(state){
  if (!state){ if (shc){ shc = null; shcShow(); cloudLoad(); } else shcShow(); return; }   // left on another device: back to your own cards
  const pending = shc ? shcDiff(counts, shc.base) : {}, was = JSON.stringify(counts);
  shc = { id: state.id, name: state.name, code: state.code, members: state.members || [], base: state.counts || {}, priv: shc ? shc.priv : {...counts} };
  counts = shcAdd(shc.base, pending); shcRedraw(was); shcShow();
  if (Object.keys(pending).length) shcQueue();
}
async function shcRefresh(){
  if (!sb || !cloudUser || shcOff || shcLeaving || (shcBusy && Date.now() - shcBusy < 15000)) return;
  const me = cloudUser; shcBusy = Date.now();
  let res; try { res = await sb.rpc("rb_shared_get"); } catch(e){ res = {error: e}; }
  shcBusy = 0;
  if (cloudUser !== me || shcLeaving) return;
  if (res.error){ if (shcMissing(res.error)){ shcOff = true; shcShow(); } return; }
  shcApply(res.data || null); shcJoinPending();
}
function shcQueue(){ if (!shc || !cloudUser || shcLeaving) return; clearTimeout(shcTimer); shcTimer = setTimeout(shcPush, 500); }
async function shcPush(){
  shcTimer = null;
  if (!shc || !cloudUser || shcOff) return;
  if (shcBusy && Date.now() - shcBusy < 15000){ shcAgain = true; return; }
  const delta = shcDiff(counts, shc.base); if (!Object.keys(delta).length) return;
  const me = cloudUser, sent = {...counts}; shcBusy = Date.now(); setSync("Saving…");
  let res; try { res = await sb.rpc("rb_shared_apply", { p_delta: delta }); } catch(e){ res = {error: e}; }
  shcBusy = 0;
  if (cloudUser !== me || !shc) return;
  if (res.error || !res.data){ setSync("Couldn't save to your shared collection. Saved in this browser; trying again soon.", "warn"); clearTimeout(shcTimer); shcTimer = setTimeout(shcPush, 10000); return; }
  const later = shcDiff(counts, sent), was = JSON.stringify(counts);   // changed while this was on its way
  shc.base = res.data.counts || {}; shc.name = res.data.name; shc.members = res.data.members || shc.members;
  counts = shcAdd(shc.base, later); shcRedraw(was); shcShow();
  if (Object.keys(later).length || shcAgain){ shcAgain = false; shcQueue(); }
  else setSync("✓ Saved to your shared collection", "ok");
}
async function shcFlush(){ if (shcTimer){ clearTimeout(shcTimer); await shcPush(); } }
setInterval(() => { if (shc && !document.hidden) shcRefresh(); }, 20000);
function shcShow(){
  const btn = $("shc-open"), line = $("shc-line"); if (!btn) return;
  btn.hidden = !cloudUser || shcOff;
  btn.textContent = shc ? "👥 " + shc.name : "👥 Shared Collection";
  line.hidden = !(cloudUser && shc);
  if (shc){
    const others = shc.members.filter(m => !m.me).map(m => m.name);
    line.innerHTML = others.length ? `👥 Your cards are shared with <b>${esc(others.join(", "))}</b> in <b>${esc(shc.name)}</b>. Your decks, wish list and shopping list stay your own.`
      : `👥 <b>${esc(shc.name)}</b> is ready. Give the code <b>${shcCode(shc.code)}</b> to whoever you're sharing with.`;
  }
}
function shcMsg(t, cls){ $("shc-msg").textContent = t || ""; $("shc-msg").className = "msg " + (cls || ""); }
const shcMyName = () => String((shareProfile && shareProfile.name) || (cloudUser && cloudUser.email || "").split("@")[0] || "").slice(0, 40);
function shcDraw(code){
  const b = $("shc-body"); shcMsg("");
  if (!shc){
    const n = shcTotal(counts);
    b.innerHTML = `<p class="note">Share one card collection with a friend or partner, like a bulk box you both use. Each of you keeps your own account, decks, Dream Decks, wish list and shopping list: only the card counts are shared, and a change either of you makes shows up for both.</p>
      <label>Your name (the others see this) <input type="text" id="shc-me" maxlength="40" autocomplete="nickname" value="${esc(shcMyName())}"></label>
      <div class="box"><h3>Join a Shared Collection</h3>
        <label>Code from the other person <input type="text" id="shc-code" maxlength="20" autocomplete="off" autocapitalize="characters" placeholder="e.g. K7MP-Q2XR" value="${esc(shcCode(code || ""))}"></label>
        <label class="opt"><input type="radio" name="shc-add" value="1" checked><span>Add my cards to it. Your ${n} card${n === 1 ? "" : "s"} are added to the ones already in it.</span></label>
        <label class="opt"><input type="radio" name="shc-add" value="0"><span>Don't add my cards: they're already counted in it.</span></label>
        <div class="btns"><button type="button" class="btn primary" id="shc-join">Join</button></div></div>
      <div class="box"><h3>Start a Shared Collection</h3>
        <label>Name it <input type="text" id="shc-name" maxlength="60" placeholder="e.g. Our Bulk Box"></label>
        <p class="note">It starts with the ${n} card${n === 1 ? "" : "s"} in your collection now. You'll get a code to give the other person.</p>
        <div class="btns"><button type="button" class="btn${code ? "" : " primary"}" id="shc-create">Start Shared Collection</button></div></div>`;
    if (code) setTimeout(() => $("shc-join").focus(), 0);
  } else {
    const who = shc.members.map(m => `<b>${esc(m.name)}</b>${m.me ? " (you)" : ""}`).join(", ");
    b.innerHTML = `<p class="who">You're in <b>${esc(shc.name)}</b> with ${who}.</p>
      <p class="note">Card counts are shared, so a card either of you adds or removes changes for both. Your decks, Dream Decks, wish list and shopping list stay your own.</p>
      <div class="box"><h3>Invite Someone</h3>
        <p>Code: <span class="code" id="shc-code-show">${shcCode(shc.code)}</span></p>
        <label>Or send this link <input type="text" id="shc-link" readonly value="${esc(SHARE_BASE + "#join=" + shc.code)}"></label>
        <div class="btns"><button type="button" class="btn primary" id="shc-copy">Copy Invite Link</button></div></div>
      <div class="box"><h3>Rename</h3>
        <div class="btns"><input type="text" id="shc-rename" maxlength="60" value="${esc(shc.name)}" aria-label="Shared collection name" style="flex:1"><button type="button" class="btn" id="shc-rename-go">Save</button></div></div>
      <div class="box"><h3>Leave</h3>
        <p class="note">Your decks stay as they are. Choose which cards your own collection should have after leaving.</p>
        <div class="btns"><button type="button" class="btn" id="shc-leave-copy">Leave and Keep a Copy of These Cards</button><button type="button" class="btn" id="shc-leave-back">Leave and Go Back to My Own Cards (${shcTotal(shc.priv)})</button></div></div>`;
  }
}
async function shcRun(btn, fn, args, ok){
  if (!sb || !cloudUser) return;
  btn.disabled = true; shcMsg("One moment…");
  let res; try { res = await sb.rpc(fn, args); } catch(e){ res = {error: e}; }
  btn.disabled = false;
  if (res.error){ shcMsg(shcMissing(res.error) ? "Shared collections aren't switched on yet. Try again later." : shcErr(res.error), "err"); return; }
  shcApply(res.data); shcDraw(); shcMsg(ok, "ok");
}
async function shcLeave(keep, btn){
  if (!shc || !confirm(keep ? "Leave this shared collection? Your collection will keep a copy of the shared cards." : "Leave this shared collection? Your collection goes back to the cards you had before joining.")) return;
  btn.disabled = true; shcMsg("One moment…"); shcLeaving = true;
  try { await shcFlush(); } catch(e){}
  let res; try { res = await sb.rpc("rb_shared_leave"); } catch(e){ res = {error: e}; }
  shcLeaving = false; btn.disabled = false;
  if (res.error){ shcMsg(shcErr(res.error), "err"); return; }
  const was = JSON.stringify(counts), priv = shc.priv; shc = null;
  counts = {}; if (keep){ for (const [k, v] of Object.entries(res.data || {})) if (v > 0) counts[k] = Math.min(999, Math.floor(v)); } else counts = {...priv};
  shcRedraw(was); cloudSave(); shcShow(); shcDraw(); shcMsg("You left the shared collection.", "ok");
}
$("shc-body").addEventListener("click", e => {
  const t = e.target.closest("button"); if (!t) return;
  const name = () => $("shc-me").value.trim();
  if (t.id === "shc-join"){
    if (!name()){ shcMsg("Type your name first.", "err"); return; }
    const code = $("shc-code").value.replace(/[^A-Za-z0-9]/g, "").toUpperCase();
    if (code.length < 6){ shcMsg("Type the code the other person gave you.", "err"); return; }
    const add = (document.querySelector('input[name="shc-add"]:checked') || {}).value !== "0";
    shcRun(t, "rb_shared_join", { p_code: code, p_member_name: name(), p_counts: add ? counts : {} }, "You joined! Your Collection now shows the shared cards.");
  } else if (t.id === "shc-create"){
    if (!name()){ shcMsg("Type your name first.", "err"); return; }
    const n = $("shc-name").value.trim(); if (!n){ shcMsg("Give it a name, like Our Bulk Box.", "err"); $("shc-name").focus(); return; }
    shcRun(t, "rb_shared_create", { p_name: n, p_member_name: name(), p_counts: counts }, "Done! Give the code or the link to the other person so they can join.");
  } else if (t.id === "shc-copy"){
    const v = $("shc-link").value;
    (navigator.clipboard ? navigator.clipboard.writeText(v) : Promise.reject()).then(() => shcMsg("Invite link copied.", "ok"), () => { $("shc-link").select(); shcMsg("Copy the selected link.", "ok"); });
  } else if (t.id === "shc-rename-go"){
    const n = $("shc-rename").value.trim(); if (!n){ shcMsg("Type a name.", "err"); return; }
    shcRun(t, "rb_shared_rename", { p_name: n }, "Renamed.");
  } else if (t.id === "shc-leave-copy" || t.id === "shc-leave-back") shcLeave(t.id === "shc-leave-copy", t);
});
function shcOpen(code){
  if (!cloudUser) return;
  shcDraw(code); try { $("shc-dlg").showModal(); } catch(e){ $("shc-dlg").setAttribute("open", ""); }
}
$("shc-open").addEventListener("click", () => { shcOpen(); shcRefresh(); });
$("shc-x").addEventListener("click", () => $("shc-dlg").close());
// invite links: #join=CODE (kept for this tab until signed in)
function shcJoinPending(){
  const code = sessionStorage.getItem("rb-shc-join"); if (!code || !cloudUser || shcOff) return;
  sessionStorage.removeItem("rb-shc-join"); shcOpen(shc ? "" : code);
  if (shc) shcMsg(shc.code === code ? "You're already in this shared collection." : "You're already in a shared collection. Leave it first to join another one.", "ok");
}
function shcFromURL(){
  const m = location.hash.match(/^#join=([A-Za-z0-9-]{6,24})$/); if (!m) return;
  sessionStorage.setItem("rb-shc-join", m[1].replace(/-/g, "").toUpperCase());
  try { history.replaceState(null, "", location.pathname + location.search); } catch(e){}
  setTimeout(() => {
    if (cloudUser) return shcRefresh();
    $("acct-in").click(); authMsg("Sign in or create an account first, then you can join the shared collection.", "ok");
  }, 1200);
}
shcFromURL(); addEventListener("hashchange", shcFromURL);
window.rbShared = { get state(){ return shc; }, refresh: shcRefresh, flush: shcFlush };
openSharedFromURL();
addEventListener("hashchange", openSharedFromURL);''')

open(out, "w", encoding="utf-8").write(h)
print("ok", len(h))
