"""Search by set code and card number (last in both pipelines).

Every card search box (Collection and Wish List filters, Open Packs, and the Wish List / Marketplace / offer Add a Card
boxes) also finds a card by its set code and collector number, the way it's printed on the card: "OGN 001",
"ogn001", "OGN-001", "OGN 1", "VEN 039/166", "VEN R02", "RAD R04b", "PR 110a". Typing just a set code ("RAD") finds
the whole set (plus names containing it), and a half typed number ("OGN 00") finds every card it could still be (OGN 001-009).
A set code followed by a number searches by code only (else "OGN 1" also found every card with a 1 in its id).
TCGplayer-only printings (ids "tcg-<product>") used to show their product id as the code ("RAD 722276"); they now show
the printed number from cards.js `cn` (set by build.py from extras.txt), else the card number ("RAD 015").
Usage: patch_code_search.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1, need=True):
    global h
    n = h.count(old)
    if not need and n == 0: return
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

# the code shown on cards (list, info sheet, everywhere codeOf is used): TCGplayer-only printings get their printed
# number instead of the product id. cardNum is a function declaration so it works wherever it's called from.
EXPR = 'c.id.split("-").slice(1).join("-").replace(/-\\d+$/,"").replace("~metal","").toUpperCase()'
n = h.count(EXPR); assert n >= 2, f"code expression found {n} times"
h = h.replace(EXPR, "cardNum(c)")
rep('''const codeOf = c => c.set + " " + cardNum(c);''',
    '''const codeOf = c => c.set + " " + cardNum(c);
function cardNum(c){
  return c.id.startsWith("tcg-") ? String(c.cn || String(c.num).padStart(3, "0")).toUpperCase()
    : c.id.split("-").slice(1).join("-").replace(/-\\d+$/,"").replace("~metal","").toUpperCase();
}
// search by set code + number: "OGN 001", "ogn001", "OGN-1", "VEN 039/166", "VEN R02", "RAD"
function cardCodes(c){
  if (c._codes) return c._codes;
  const s = c.set.toLowerCase(), pad = String(c.num).padStart(3, "0"), sq = x => fz(x).replace(/ /g, "");
  // [code, may a half typed number match its start]
  const out = [[s + pad, true], [s + c.num, false], [sq(codeOf(c)), true]];
  if (c.cn) out.push([s + sq(c.cn), true]);
  return (c._codes = out);
}
function codeHit(c, q){
  const t = fz(String(q || "").replace(/\\/\\s*\\d+\\s*$/, "")).replace(/ /g, "");  // "039/166" -> "039"
  const s = c.set.toLowerCase();
  if (!t || !t.startsWith(s)) return false;
  if (t === s) return true;
  // a half typed number only widens when it starts with 0 or a letter ("OGN 00", "VEN R0"); "OGN 1" means OGN 001, not 1xx
  const part = /^[a-z0]/.test(t.slice(s.length));
  return cardCodes(c).some(([k, pre]) => k === t || (pre && part && k.startsWith(t)));
}
// a set code followed by a number ("OGN 1", "ven r02", "RAD 015"): search by code only, not names or ids
const CODE_SETS = (META.sets || []).map(s => s.code.toLowerCase()).sort((a, b) => b.length - a.length);
function isCodeQ(q){
  const t = fz(String(q || "").replace(/\\/\\s*\\d+\\s*$/, "")).replace(/ /g, "");
  return CODE_SETS.some(s => t.startsWith(s) && /^[a-z]{0,2}\\d+[a-z]?$/.test(t.slice(s.length)));
}
const findHit = (c, q, hay) => isCodeQ(q) ? codeHit(c, q) : hasWords(hay, q) || codeHit(c, q);''')

# Collection and Wish List filters
n = h.count('hasWords(c.name + " " + c.id + " " + findOf(c), ')
assert n >= 1, "no filter search found"
h = h.replace('if (st.q && !hasWords(c.name + " " + c.id + " " + findOf(c), st.q)) return false;',
              'if (st.q && !findHit(c, st.q, c.name + " " + c.id + " " + findOf(c))) return false;')
rep('if (wlf.q && !hasWords(c.name + " " + c.id + " " + findOf(c), wlf.q)) return false;',
    'if (wlf.q && !findHit(c, wlf.q, c.name + " " + c.id + " " + findOf(c))) return false;', need=False)

# add-a-card suggestion boxes (Open Packs, Wish List, offers, Marketplace)
n = h.count('hasWords(c.name, words.join(" "))')
assert n >= 1, "no add-a-card boxes found"
h = h.replace('hasWords(c.name, words.join(" "))', 'findHit(c, words.join(" "), c.name)')

# placeholders say so
rep('placeholder="Search name, keyword or ability, e.g. Jinx, Deathknell, draw"',
    'placeholder="Search name, keyword, ability or set + number, e.g. Jinx, draw, OGN 001"', need=False)
rep('placeholder="Search name, keyword or ability, e.g. Jinx, draw"',
    'placeholder="Search name, ability or set + number, e.g. Jinx, OGN 001"', need=False)

open(out, "w", encoding="utf-8").write(h)
