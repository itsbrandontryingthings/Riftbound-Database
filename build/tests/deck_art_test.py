#!/usr/bin/env python3
"""My Decks 🎨 Versions: the list shows every printing, − / + change that printing in the collection, "Use in This
Deck" is saved for that deck only (picture + "I have" adds as it), survives editing the list as text, and works in
Dream Decks. Desktop and phone. Run: python3 build/tests/deck_art_test.py   (needs playwright + Chromium; no internet)"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PH = os.path.join(HERE, "ph.png")
if not os.path.exists(PH):
    from PIL import Image; Image.new("RGB", (744, 1039), (60, 70, 110)).save(PH)
REG, ALT = "ogn-030-298", "ogn-030a-298"
DECKS = [{"id": "d1", "name": "Jinx Deck", "sub": "Your deck", "text": "Main deck:\n3 Jinx, Demolitionist"},
         {"id": "d2", "name": "Other Deck", "sub": "Your deck", "text": "Main deck:\n2 Jinx, Demolitionist"},
         {"id": "d3", "name": "Jinx Dream", "sub": "Your deck", "text": "Main deck:\n1 Jinx, Demolitionist", "dream": True}]
SHOTS = os.environ.get("SHOTS")
G = "(k => JSON.parse(localStorage.getItem(k) || 'null'))"

async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8781"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    bad = []
    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what)
        if not ok: bad.append(what)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch()
            for width, height, size in [(1400, 900, "desktop"), (390, 844, "phone")]:
                pg = await b.new_page(viewport={"width": width, "height": height}); errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                async def h(r):
                    u = r.request.url
                    if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
                    if "rgpub" in u or "tcgplayer-cdn" in u: return await r.fulfill(path=PH)
                    if "fonts.g" in u: return await r.abort()
                    await r.continue_()
                await pg.route("**/*", h)
                await pg.add_init_script(f"if (!sessionStorage.getItem('t')){{ sessionStorage.setItem('t', 1); localStorage.setItem('rb-decks', JSON.stringify({json.dumps(DECKS)})); localStorage.setItem('rb-deck', JSON.stringify('d1')); localStorage.setItem('rb-counts', JSON.stringify({{'{REG}': 1}})); }}")
                await pg.goto("http://127.0.0.1:8781/index.html"); await pg.wait_for_timeout(900)
                name = await pg.evaluate(f"RB_CARDS.find(c => c.id === '{REG}').name")
                check(name == "Jinx - Demolitionist", f"{size}: test card is {name}")
                await pg.click("#t-decks"); await pg.wait_for_timeout(300)
                await pg.click("#deck-body .dk-artb"); await pg.wait_for_timeout(200)
                arts = await pg.eval_on_selector_all("#deck-body .dk-art", "els => els.map(e => e.innerText)")
                check(len(arts) == 3 and "Regular" in arts[0] and "Alternate Art" in arts[1] and "Overnumbered" in arts[2], f"{size}: lists regular, alt art, overnumbered {arts}")
                await pg.click(f"#deck-body [data-act='artStep'][data-id='{ALT}'][data-d='1']"); await pg.wait_for_timeout(200)
                counts = await pg.evaluate(f"{G}('rb-counts')")
                check(counts.get(ALT) == 1 and counts.get(REG) == 1, f"{size}: + adds the alt art to the collection {counts}")
                check("1 alt art" in await pg.text_content("#deck-body .dk-artb"), f"{size}: button says 1 alt art")
                await pg.click(f"#deck-body [data-act='artUse'][data-id='{ALT}']"); await pg.wait_for_timeout(200)
                decks = await pg.evaluate(f"{G}('rb-decks')")
                check(decks[0].get("art") == {"jinx demolitionist": ALT} or list((decks[0].get("art") or {}).values()) == [ALT], f"{size}: deck 1 uses the alt art {decks[0].get('art')}")
                check(not decks[1].get("art"), f"{size}: deck 2 unchanged")
                check("✓ In This Deck" in await pg.text_content(".dk-art.on"), f"{size}: alt art marked In This Deck")
                if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, f"art-{size}.png"), full_page=True)
                # "I have 3" adds the missing copy as the alt art
                await pg.click("#deck-body .dk-have button[data-n='3']"); await pg.wait_for_timeout(200)
                counts = await pg.evaluate(f"{G}('rb-counts')")
                check(counts.get(ALT) == 2 and counts.get(REG) == 1, f"{size}: I have adds as the chosen art {counts}")
                # edit as text keeps it
                await pg.click("#dk-edit"); await pg.fill("#dk-list", "Main deck:\n3 Jinx, Demolitionist\n1 Gust"); await pg.click("#dk-save"); await pg.wait_for_timeout(300)
                decks = await pg.evaluate(f"{G}('rb-decks')")
                check(list((decks[0].get("art") or {}).values()) == [ALT], f"{size}: editing keeps the chosen art")
                # back to regular clears it
                await pg.click(f"#deck-body [data-act='artUse'][data-id='{REG}']"); await pg.wait_for_timeout(200)
                decks = await pg.evaluate(f"{G}('rb-decks')")
                check(not decks[0].get("art"), f"{size}: picking regular again clears it")
                # dream decks too
                await pg.click("#t-dream"); await pg.wait_for_timeout(300)
                await pg.click("#deck-body .dk-artb"); await pg.wait_for_timeout(200)
                await pg.click(f"#deck-body [data-act='artUse'][data-id='{ALT}']"); await pg.wait_for_timeout(200)
                decks = await pg.evaluate(f"{G}('rb-decks')")
                check(list((decks[2].get("art") or {}).values()) == [ALT], f"{size}: dream deck uses the alt art")
                # grid view
                await pg.click("#dkv-grid"); await pg.wait_for_timeout(200)
                check(await pg.is_visible("#deck-body .dk-tile .dk-arts"), f"{size}: versions list shows in grid view")
                over = await pg.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
                check(not over, f"{size}: no sideways scrolling")
                if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, f"art-grid-{size}.png"), full_page=True)
                await pg.click("#dkv-list")
                check(not errs, f"{size}: no JS errors {errs}")
            await b.close()
    finally:
        srv.terminate()
    print("ALL GOOD" if not bad else f"{len(bad)} FAILED"); sys.exit(1 if bad else 0)

asyncio.run(main())
