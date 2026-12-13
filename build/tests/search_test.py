#!/usr/bin/env python3
"""Forgiving search test: names typed without dashes or apostrophes, half typed, or in another order must still find the
card in Collection, Open Packs and the Wish List's Add a Card, and My Decks' Add a Card must take a half-typed name.
Run: python3 build/tests/search_test.py   (needs playwright + Chromium; no internet)"""
import asyncio, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PH = os.path.join(HERE, "ph.png")
if not os.path.exists(PH):
    from PIL import Image; Image.new("RGB", (744, 1039), (60, 70, 110)).save(PH)
# (typed, a card name that must be among the results)
CASES = [("azir sovereign", "Azir - Sovereign"), ("azir sov", "Azir - Sovereign"), ("sovereign azir", "Azir - Sovereign"),
         ("AZIR-SOVEREIGN", "Azir - Sovereign"), ("kaisa", "Kai'Sa - Daughter of the Void"), ("kai sa daughter", "Kai'Sa - Daughter of the Void"),
         ("miss fort bounty", "Miss Fortune - Bounty Hunter"), ("jinx loose", "Jinx - Loose Cannon"), ("portal rescue", "Portal Rescue")]

async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8775"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    bad = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1400, "height": 900}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
            async def h(r):
                u = r.request.url
                if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
                if "rgpub" in u or "tcgplayer-cdn" in u: return await r.fulfill(path=PH)
                if "fonts.g" in u: return await r.abort()
                await r.continue_()
            await pg.route("**/*", h)
            await pg.goto("http://127.0.0.1:8775/index.html"); await pg.wait_for_timeout(800)
            names = lambda sel: pg.evaluate(f"[...document.querySelectorAll('{sel}')].map(e => e.textContent.trim())")
            for typed, want in CASES:
                await pg.fill("#q", typed); await pg.wait_for_timeout(350)
                got = await names("#list .card .name, #list .card .tname"); ok = want in got
                print(f"Collection   {'OK  ' if ok else 'MISS'} {typed!r:22} -> {await pg.text_content('#count')}{'' if ok else ' ' + str(got[:3])}")
                if not ok: bad.append(("collection", typed))
            # set code + collector number, typed the many ways people write it
            import json as _j, re as _r
            _C = _j.loads(_r.search(r"RB_CARDS\s*=\s*(\[.*\])", open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read(), _r.S).group(1).rstrip(";"))
            nm = lambda i: next(c["name"] for c in _C if c["id"] == i)
            rad15 = next(c["name"] for c in _C if c["set"] == "RAD" and c["num"] == 15 and not c.get("variant"))
            CODES = [("OGN 001", nm("ogn-001-298")), ("ogn001", nm("ogn-001-298")), ("OGN-1", nm("ogn-001-298")),
                     ("ven 039/166", nm("ven-039-166")), ("VEN R02", nm("ven-r02")), ("RAD 015", rad15), ("rad 15", rad15)]
            for typed, want in CODES:
                await pg.fill("#q", typed); await pg.wait_for_timeout(350)
                got = await names("#list .card .name, #list .card .tname"); ok = want in got and len(got) <= 4
                print(f"Code search  {'OK  ' if ok else 'MISS'} {typed!r:22} -> {await pg.text_content('#count')} {got[:3]}")
                if not ok: bad.append(("code", typed))
            await pg.fill("#q", "RAD"); await pg.wait_for_timeout(350)
            subs = await pg.evaluate("[...document.querySelectorAll('#list .card')].slice(0, 40).map(e => e.textContent)")
            n = int(_r.sub(r"\D", "", await pg.text_content("#count")) or 0)
            ok = n >= 246 and not any(_r.search(r"RAD\s*7\d{5}", s) for s in subs) and all(_r.search(r"RAD\s*[A-Z]{0,2}\d", s) for s in subs[:30])
            print(f"Code search  {'OK  ' if ok else 'WRONG'} 'RAD' shows Radiance with printed numbers -> {await pg.text_content('#count')}")
            if not ok: bad.append(("code", "RAD"))
            await pg.click("#t-packs")
            if await pg.query_selector("#qa-q"):
                await pg.fill("#qa-q", "OGN 001"); await pg.wait_for_timeout(350)
                sug = await pg.evaluate("document.querySelector('#qa-sug') ? document.querySelector('#qa-sug').textContent : document.body.textContent")
                ok = nm("ogn-001-298") in sug; print(f"Open Packs   {'OK  ' if ok else 'MISS'} 'OGN 001'")
                if not ok: bad.append(("packs code", "OGN 001"))
                await pg.fill("#qa-q", "")
            await pg.click("#t-collection")
            await pg.fill("#q", "deathknell"); await pg.wait_for_timeout(350); print("Collection   rules text 'deathknell' ->", await pg.text_content("#count"))
            await pg.fill("#q", "")
            # Ability text: only what cards do, as a phrase; commas = several; symbols as words. Counts checked against Python.
            import json, re, unicodedata
            T = json.loads(re.search(r"RB_TEXT\s*=\s*(\{.*\})", open(os.path.join(ROOT, "text.js"), encoding="utf-8").read(), re.S).group(1).rstrip(";"))["n"]
            CARDS = json.loads(re.search(r"RB_CARDS\s*=\s*(\[.*\])", open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read(), re.S).group(1).rstrip(";"))
            fz = lambda x: re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’`]", "", "".join(ch for ch in unicodedata.normalize("NFD", str(x).lower()) if not unicodedata.combining(ch)))).strip()
            tn = lambda n: re.sub(r"[^a-z0-9]+", " ", n.lower()).strip()
            def ab(c):
                r = T.get(tn(c["name"])) or T.get(tn(c["name"].split(" // ")[0]))
                t = (r[3] or "") if r else ""
                t = re.sub(r":rb_energy_(\d+):", r" \1 energy ", t); t = t.replace(":rb_might:", " might ").replace(":rb_exhaust:", " exhaust ").replace(":rb_rune_rainbow:", " any rune ")
                t = re.sub(r":rb_rune_([a-z]+):", r" \1 rune ", t); t = re.sub(r":rb_[a-z0-9_]+:", " ", t)
                return " " + fz(t) + " "
            for typed in ["draw 2", "deathknell, draw", "2 energy", "exhaust", "calm rune", "deathkn", "recall"]:
                want = sum(all(" " + fz(p) in ab(c) for p in re.split(r"[,;]+", typed) if fz(p)) for c in CARDS)
                await pg.fill("#ab", typed); await pg.wait_for_timeout(400)
                got = int(re.sub(r"\D", "", await pg.text_content("#count")) or 0); ok = got == want and got > 0
                print(f"Ability text {'OK  ' if ok else 'WRONG'} {typed!r:22} -> {got} cards (expected {want})")
                if not ok: bad.append(("ability", typed))
            found = await names("#list .card .name, #list .card .tname"); print("  'recall' finds e.g.", found[:3])
            await pg.click("#freset"); await pg.wait_for_timeout(300)
            ok = await pg.input_value("#ab") == "" and f"{len(CARDS):,}" in (await pg.text_content("#count"))
            print(f"Ability text {'OK  ' if ok else 'WRONG'} Reset filters clears it -> {await pg.text_content('#count')}")
            if not ok: bad.append(("ability", "reset"))
            await pg.click("#t-packs")
            for typed, want in CASES:
                await pg.fill("#qa-q", typed); await pg.wait_for_timeout(200)
                got = await names("#qa-sug .name"); ok = want in got
                print(f"Open Packs   {'OK  ' if ok else 'MISS'} {typed!r:22} -> {len(got)} suggestions")
                if not ok: bad.append(("packs", typed))
            await pg.fill("#qa-q", "")
            await pg.click("#t-wish"); await pg.wait_for_timeout(300)
            for typed, want in CASES[:5]:
                await pg.fill("#wl-q", typed); await pg.wait_for_timeout(200)
                got = await names("#wl-sug .name, #wl-sug li"); ok = any(want in g for g in got)
                print(f"Wish List    {'OK  ' if ok else 'MISS'} {typed!r:22} -> {len(got)} suggestions")
                if not ok: bad.append(("wish", typed))
            # My Decks: make a deck, then add a card by a half-typed name
            await pg.evaluate("""() => { localStorage.setItem('rb-decks', JSON.stringify([{id: 'dtest', name: 'Search Test', sub: 'Your deck', text: '1 Jinx - Loose Cannon'}])); localStorage.setItem('rb-deck', JSON.stringify('dtest')); }""")
            await pg.reload(); await pg.wait_for_timeout(800)
            await pg.click("#t-decks"); await pg.wait_for_timeout(400)
            if await pg.locator("#dk-addn").count():
                await pg.fill("#dk-addn", "azir sov"); await pg.click("#dk-addgo"); await pg.wait_for_timeout(400)
                body = await pg.inner_text("#deck-body"); ok = "Azir - Sovereign" in body
                print(f"My Decks     {'OK  ' if ok else 'MISS'} 'azir sov' -> {(await pg.text_content('#dk-addmsg') or '').strip()}")
                if not ok: bad.append(("decks", "azir sov"))
                label = await pg.evaluate("document.querySelector('#dk-names option[value=\"Azir - Sovereign\"]')?.label")
                print("My Decks     suggestion label:", label)
            else:
                print("My Decks     (no Add a Card box found)"); bad.append(("decks", "box"))
            print("errors:", errs or "none"); await b.close()
    finally:
        srv.terminate()
    print("FAILED:", bad) if bad else print("OK: every search found its card")
    return 1 if bad or errs else 0
sys.exit(asyncio.run(main()))
