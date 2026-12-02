#!/usr/bin/env python3
"""Cards shared between decks (website only, last).
My Decks: "I have" is your whole collection, so 3 Discipline you own covered the Shen deck AND the Azir deck.
Now every card that's also in another of your decks gets a line under it: which decks use it, how many your decks
need together, and how many more to buy to build them all at once (`dkShare`, `dkUse`: copies of a card per deck,
sideboards counted only with Include sideboard on). The deck header gets a note with the total short across
decks for this deck's cards. "I have", Cost to finish and the other tiles stay this deck on its own.
Usage: patch_deck_share.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# helpers, before the row renderer
rep('function dkRowHTML(r, view, size){', r'''// copies of each card every deck uses (sideboards only with Include sideboard on)
function dkUse(){
  const out = {};
  for (const d of allDecks()) for (const s of parseDeck(d.text)){
    if (!withSide && isSide(s)) continue;
    for (const r of s.rows){ if (!groups[r.key]) continue; const m = out[r.key] || (out[r.key] = {}); m[d.id] = (m[d.id] || 0) + r.q; }
  }
  return out;
}
let dkUseNow = {};
// this card in your other decks: {others: [{name, q}], total, own, short}
function dkShareOf(key){
  const m = dkUseNow[key]; if (!m) return null;
  const others = Object.keys(m).filter(id => id !== curDeck).map(id => ({name: (allDecks().find(d => d.id === id) || {}).name || "Another deck", q: m[id]}));
  if (!others.length) return null;
  const total = Object.values(m).reduce((a, n) => a + n, 0), own = ownedOf(key);
  return {others, total, own, short: Math.max(0, total - own)};
}
function dkShare(r){
  if (!r.known) return "";
  const s = dkShareOf(r.key); if (!s) return "";
  const where = s.others.map(o => `${esc(o.name)} (${o.q})`).join(", ");
  return `<div class="dk-also${s.short ? " short" : ""}"><span>Also in ${where}.</span> ${s.short
    ? `<span>Your decks need ${s.total} together and you have ${s.own}: <b>buy ${s.short} more</b> to build them all.</span>`
    : `<span>✓ You have enough for all of them (${s.own} for ${s.total}).</span>`}</div>`;
}
function dkRowHTML(r, view, size){''')

rep('''<div class="dk-st">${dkStatus(r)}${price}</div>${ctl}</div>`;''',
    '''<div class="dk-st">${dkStatus(r)}${price}</div>${dkShare(r)}${ctl}</div>`;''')
rep('''<div class="dk-st">${dkStatus(r)}${price}</div>${ctl}</div></div>`;''',
    '''<div class="dk-st">${dkStatus(r)}${price}</div>${dkShare(r)}${ctl}</div></div>`;''')

# work out the totals once per draw, and a note in the deck header
rep('''  const checks = dkChecks(S), all = S.counted.flatMap(s => s.rows);''',
    '''  dkUseNow = dkUse();
  const checks = dkChecks(S), all = S.counted.flatMap(s => s.rows);
  const shared = [...new Set(all.filter(r => r.known).map(r => r.key))].map(dkShareOf).filter(Boolean), sharedShort = shared.reduce((a, s) => a + s.short, 0);''')
rep('''"Cost to finish" uses the cheapest printing of each missing card.${S.unknown''',
    '''"Cost to finish" uses the cheapest printing of each missing card.${shared.length ? ` ${shared.length} of this deck's cards ${shared.length === 1 ? "is" : "are"} also in your other decks${sharedShort ? `: to build all your decks at once you'd need <b class="dk-short">${sharedShort} more cop${sharedShort === 1 ? "y" : "ies"}</b> (marked under each card)` : ", and you have enough copies for all of them"}.` : ""}${S.unknown''')

_i = h.rfind("</style>"); h = h[:_i] + """.dk-also{font-size:12.5px;line-height:1.35;color:var(--muted);display:flex;flex-wrap:wrap;gap:0 4px;min-width:0;overflow-wrap:anywhere}
.dk-also.short b,.dk-short{color:var(--warn)}
.dk-also:not(.short) span:last-child{color:var(--ok)}
""" + h[_i:]

open(out, "w", encoding="utf-8").write(h)
print("patch_deck_share: done")
