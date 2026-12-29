"""What a first-time visitor sees (website only, last): grid view with size S, on computers and phones alike.

Page size S (patch_uisize) and CAD + USD (the base page) were already the defaults. Before this, computers started in
list view and cards at size M. Anything a visitor has saved in rb-filters still wins.
Usage: patch_defaults.py in.html out.html"""
import sys

src, out = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()

def rep(old, new, count=1):
    global h
    n = h.count(old)
    assert n == count, f"expected {count} of {old[:80]!r}, found {n}"
    h = h.replace(old, new)

rep('if (st.view !== "grid" && st.view !== "list") st.view = PHONE() ? "grid" : "list";',
    'if (st.view !== "grid" && st.view !== "list") st.view = "grid";\n'
    'if (!["s","m","l"].includes(st.size)) st.size = "s";')
rep('if (!["s","m","l"].includes(st.size)) st.size = "m";', 'if (!["s","m","l"].includes(st.size)) st.size = "s";')
# the defaults this look relies on: fail loudly if another patch changes them
assert 'cur:"both"' in h and 'setUiSize(LS.get("rb-ui-size") || "s");' in h

open(out, "w", encoding="utf-8").write(h)
