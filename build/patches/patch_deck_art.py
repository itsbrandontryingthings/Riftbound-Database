#!/usr/bin/env python3
"""Card versions in My Decks / Dream Decks (website only, last).
Every deck card with more than one printing gets a "🎨 Versions" button (`dkArtBtn`) that opens a list of its
printings (`dkArtsHTML`: regular, alt art, overnumbered, promos…) with how many of each you own (− / + change your
collection for that printing, like Collection) and "Use in This Deck": the deck's chosen version, saved per deck in
`d.art` {card key: card id}. The deck then shows that picture and "I have" adds new copies as it (row.show).
"I have", Cost to finish and the tiles still count any printing / the cheapest one. The button says how many of
your copies are special versions ("2 alt art"…). Open lists are this visit only (`dkArtOpen`).
Usage: patch_deck_art.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# the deck's chosen version is the card it shows (and adds copies as)
rep('''    const known = !!groups[r.key], cheap = cheapestOf(r.key), show = cheap || (groups[r.key] || [])[0] || null;''',
    '''    const known = !!groups[r.key], cheap = cheapestOf(r.key), pick = d.art && byId[d.art[r.key]], show = (pick && pick.name && norm(pick.name) === r.key ? pick : null) || cheap || (groups[r.key] || [])[0] || null;''')

rep('function dkRowHTML(r, view, size){', r'''// ---- versions of a card (regular, alt art, overnumbered, promos…) per deck
const dkArtOpen = new Set();
const dkVerName = c => c.variant || (["OPP","PR","JDG"].includes(c.set) ? "Promo" : "Regular");
function dkPrints(key){
  const vOrd = c => !isVariant(c) ? 0 : c.variant === "Alternate Art" ? 1 : c.variant === "Overnumbered" ? 2 : c.variant === "Signature" ? 3 : 4;
  return (groups[key] || []).slice().sort((a, b) => vOrd(a) - vOrd(b) || META.sets.findIndex(s => s.code === a.set) - META.sets.findIndex(s => s.code === b.set) || a.num - b.num);
}
function dkArtBtn(r){
  const ps = dkPrints(r.key); if (ps.length < 2) return "";
  const fancy = {}; ps.forEach(c => { const n = counts[c.id] || 0; if (n && isVariant(c)){ const v = dkVerName(c).toLowerCase().replace("alternate art", "alt art"); fancy[v] = (fancy[v] || 0) + n; } });
  const own = Object.entries(fancy).map(([v, n]) => `${n} ${v}`).join(", "), open = dkArtOpen.has(curDeck + "|" + r.key);
  return `<button class="dk-artb" data-act="arts" data-k="${esc(r.key)}" aria-expanded="${open}" title="Pick which versions you have and which art this deck uses">🎨 Versions (${ps.length})${own ? ` <small>· ${esc(own)}</small>` : ""}</button>`;
}
function dkArtsHTML(r){
  if (!r.known || !dkArtOpen.has(curDeck + "|" + r.key)) return "";
  const ps = dkPrints(r.key); if (ps.length < 2) return "";
  return `<div class="dk-arts" role="group" aria-label="Versions of ${esc(r.name)}">${ps.map(c => {
    const n = counts[c.id] || 0, on = r.show && r.show.id === c.id;
    return `<div class="dk-art${on ? " on" : ""}${n ? " got" : ""}">${thumbHTML(c, 160)}
      <span class="dk-art-i"><b>${esc(dkVerName(c))}</b><small>${esc(codeOf(c))}${c.price != null ? " · " + esc(m1(c.price)) : ""}</small></span>
      <span class="dk-art-c"><span class="dk-lab">I have</span><span class="step" role="group" aria-label="Copies of ${esc(codeOf(c))} ${esc(dkVerName(c))} you have"><button data-act="artStep" data-id="${esc(c.id)}" data-d="-1" aria-label="One fewer" ${n ? "" : "disabled"}>−</button><output>${n}</output><button data-act="artStep" data-id="${esc(c.id)}" data-d="1" aria-label="One more">+</button></span>
      <button class="dk-use" data-act="artUse" data-id="${esc(c.id)}" data-k="${esc(r.key)}" aria-pressed="${on}">${on ? "✓ In This Deck" : "Use in This Deck"}</button></span></div>`;
  }).join("")}</div>`;
}
$("deck-body").addEventListener("click", e => {
  const b = e.target.closest("button[data-act]"); if (!b || !/^art/.test(b.dataset.act)) return;
  e.stopPropagation(); e.preventDefault();
  const act = b.dataset.act;
  if (act === "arts"){ const k = curDeck + "|" + b.dataset.k; if (dkArtOpen.has(k)) dkArtOpen.delete(k); else dkArtOpen.add(k); renderDecks(); return; }
  if (act === "artStep"){ adjust(b.dataset.id, +b.dataset.d); renderDecks(); return; }
  if (act === "artUse"){
    const d = editableDeck(), c = byId[b.dataset.id]; if (!d || !c) return;
    d.art = {...(d.art || {})};
    if (c === cheapestOf(b.dataset.k)) delete d.art[b.dataset.k]; else d.art[b.dataset.k] = c.id;
    if (!Object.keys(d.art).length) delete d.art;
    saveDecks(); renderDecks();
  }
}, true);
function dkRowHTML(r, view, size){''')

rep('''dkHaveCtl(r, view === "grid")}</span></div>` : "";''', '''dkHaveCtl(r, view === "grid")}</span>${dkArtBtn(r)}</div>` : "";''')
rep('''${dkShare(r)}${ctl}''', '''${dkShare(r)}${ctl}${dkArtsHTML(r)}''', 2)
# editing a deck as text keeps its chosen versions
rep('''...(old.dream ? {dream: true} : {})};''', '''...(old.dream ? {dream: true} : {}), ...(old.art ? {art: old.art} : {})};''')

_i = h.rfind("</style>"); h = h[:_i] + """.dk-artb{background:var(--bg);border:1px solid var(--line);border-radius:999px;color:var(--fg);font:inherit;font-size:12.5px;line-height:20px;padding:2px 10px;cursor:pointer;white-space:nowrap}
.dk-artb small{color:var(--ok);font-size:12px}
.dk-artb[aria-expanded="true"]{border-color:var(--accent,var(--muted))}
.dk-arts{display:grid;gap:6px;margin-top:6px;padding-top:6px;border-top:1px dashed var(--line);min-width:0}
.dk-art{display:grid;grid-template-columns:44px minmax(0,1fr);gap:4px 10px;align-items:center;background:var(--row);border:1px solid var(--line);border-radius:8px;padding:6px 8px;min-width:0}
.dk-art .thumb{width:44px;height:auto;grid-row:span 2}
.dk-art.on{border-color:var(--ok)}
.dk-art-i{display:flex;flex-wrap:wrap;gap:0 8px;align-items:baseline;min-width:0}
.dk-art-i small{color:var(--muted)}
.dk-art-c{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;min-width:0}
.dk-use{background:none;border:1px solid var(--line);border-radius:999px;color:var(--fg);font:inherit;font-size:12.5px;line-height:20px;padding:1px 10px;cursor:pointer}
.dk-use[aria-pressed="true"]{color:var(--ok);border-color:color-mix(in srgb,var(--ok) 55%,var(--line))}
.dk-tile .dk-artb{white-space:normal;max-width:100%}
.dk-tile .dk-arts{grid-column:1/-1}
""" + h[_i:]

open(out, "w", encoding="utf-8").write(h)
print("patch_deck_art: done")
