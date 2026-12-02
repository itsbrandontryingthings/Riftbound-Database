#!/usr/bin/env python3
"""Dream Decks tab (website only, last): decks you'd like to build one day, beside My Decks.
- A dream deck is a normal saved deck with `dream: true` in customDecks, so it syncs, backs up and shares like any deck.
- One deck workspace for both tabs: on a tab switch its parts move into #view-decks or #view-dream (`dkPlace`);
  `dkDream()` = on the Dream Decks tab, `dkDecks()` = the decks of the tab you're on; each tab remembers its own
  deck (rb-deck / rb-dream-deck). A deck saved on the Dream Decks tab is a dream deck.
- "✓ I Built It: Move to My Decks" / "Move to Dream Decks" (#dk-move) moves a deck between the tabs.
- Dream decks never count against your real decks: they're left out of the cards-shared-between-decks lines
  (patch_deck_share; a dream deck itself still shows which real decks use its cards) and the Marketplace shopping list.
Usage: patch_dream_decks.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# tab + view
rep('''<button role="tab" id="t-decks" aria-selected="false" aria-controls="view-decks">My Decks</button>''',
    '''<button role="tab" id="t-decks" aria-selected="false" aria-controls="view-decks">My Decks</button>
    <button role="tab" id="t-dream" aria-selected="false" aria-controls="view-dream">Dream Decks</button>''')
rep('''  <details class="panel" id="backup">''', '''  <section class="view" id="view-dream" role="tabpanel" aria-labelledby="t-dream" hidden>
    <div class="panel deckintro">
      <h2>Dream Decks</h2>
      <p>Decks you'd like to build one day but don't have yet. They work just like My Decks (see what you own, what's missing and what it would cost to finish) but they stay separate: dream decks don't go on your Marketplace shopping list and don't count against the cards your real decks use.</p>
      <p class="meta">Built one? Tap <b>✓ I Built It: Move to My Decks</b>. Add a dream deck at the bottom of this page.</p>
    </div>
  </section>

  <details class="panel" id="backup">''')
rep('["collection","packs","decks","friends","wish","shop"]', '["collection","packs","decks","dream","friends","wish","shop"]', 3)
rep('st.tab === "decks"', 'dkOnTab()', 4)
rep('''function showTab(t){''', '''function dkOnTab(){ return st.tab === "decks" || st.tab === "dream"; }
function dkDream(){ return st.tab === "dream"; }
function dkDecks(){ return allDecks().filter(d => !!d.dream === dkDream()); }
// the one deck workspace moves into whichever deck tab is open; each tab remembers its own deck
function dkPlace(t){
  const from = $(t === "dream" ? "view-decks" : "view-dream"), to = $("view-" + t);
  [...from.children].filter(e => !e.classList.contains("deckintro")).forEach(e => to.appendChild(e));
  const want = LS.get(t === "dream" ? "rb-dream-deck" : "rb-deck");
  const list = allDecks().filter(d => !!d.dream === (t === "dream"));
  curDeck = list.some(d => d.id === want) ? want : (list.some(d => d.id === curDeck) ? curDeck : (list[0] || {}).id || "");
  armDelete = false;
  if (editingId && !list.some(d => d.id === editingId)) stopEditing();
  if (!editingId) $("dk-title").textContent = t === "dream" ? "Add a Dream Deck" : "Add a Deck";
}
function showTab(t){''')
rep('''  if (t === "decks") renderDecks();\n  if (t === "wish") renderWish();''',
    '''  if (t === "decks" || t === "dream"){ dkPlace(t); renderDecks(); }\n  if (t === "wish") renderWish();''')

# the workspace shows the open tab's decks
rep('''function renderDecks(){
  const decks = allDecks();''', '''function renderDecks(){
  const decks = dkDecks();''')
rep('''$("deck-summary").innerHTML = `<h2>No Decks Yet</h2>''', '''$("deck-summary").innerHTML = dkDream() ? `<h2>No Dream Decks Yet</h2><p class="meta">Paste the list of a deck you'd like to build one day below. You'll see which cards you already own and what it would cost to finish, without it touching your shopping list.</p>` : `<h2>No Decks Yet</h2>''')
rep('''    if (!keep) curDeck = (allDecks()[0]||{}).id || "";''', '''    if (!keep) curDeck = (dkDecks()[0]||{}).id || "";''')
rep('''LS.set("rb-deck", curDeck); renderDecks(); });''', '''LS.set(dkDream() ? "rb-dream-deck" : "rb-deck", curDeck); renderDecks(); });''')
rep('''  LS.set("rb-decks", customDecks); LS.set("rb-deck", curDeck); cloudSave();''',
    '''  LS.set("rb-decks", customDecks); LS.set(dkDream() ? "rb-dream-deck" : "rb-deck", curDeck); cloudSave();''')
rep('''shared: !!old.shared, shareName: old.shareName};''', '''shared: !!old.shared, shareName: old.shareName, ...(old.dream ? {dream: true} : {})};''')
rep('''const d = {id:"d"+Date.now().toString(36), name, sub:"Your deck", text};''',
    '''const d = {id:"d"+Date.now().toString(36), name, sub:"Your deck", text, ...(dkDream() ? {dream: true} : {})};''')

# move between the tabs
rep('''<button class="btn" id="dk-edit">Edit list as text</button>''',
    '''<button class="btn" id="dk-edit">Edit list as text</button>
      <button class="btn${d.dream ? " primary" : ""}" id="dk-move">${d.dream ? "✓ I Built It: Move to My Decks" : "Move to Dream Decks"}</button>''')
rep('''function stopEditing(){''', '''$("deck-summary").addEventListener("click", e => {
  if (e.target.id !== "dk-move") return;
  const d = editableDeck(); if (!d) return;
  if (d.dream) delete d.dream; else d.dream = true;
  if (editingId === d.id) stopEditing();
  LS.set(d.dream ? "rb-dream-deck" : "rb-deck", d.id); saveDecks();
  showTab(d.dream ? "dream" : "decks");
  const n = $("dk-addmsg"); if (n) n.textContent = "";
  $("deck-summary").scrollIntoView({behavior: "smooth", block: "start"});
});
function stopEditing(){''')

# dream decks stay off the shopping list and out of the real decks' shared-card counts
rep('''decks = allDecks().filter(d => !skip.has(d.id)), need = {}, by = {};''', '''decks = allDecks().filter(d => !d.dream && !skip.has(d.id)), need = {}, by = {};''')
rep('''const P = shopP(), all = allDecks(), view = st.sview''', '''const P = shopP(), all = allDecks().filter(d => !d.dream), view = st.sview''')
rep('''  for (const d of allDecks()) for (const s of parseDeck(d.text)){''', '''  for (const d of allDecks().filter(d => !d.dream || d.id === curDeck)) for (const s of parseDeck(d.text)){''')

open(out, "w", encoding="utf-8").write(h)
print("patch_dream_decks: done")
