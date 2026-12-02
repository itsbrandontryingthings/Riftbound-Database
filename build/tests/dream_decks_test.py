#!/usr/bin/env python3
"""Dream Decks tab: real and dream decks show only on their own tab, a dream deck doesn't count against a real deck's
shared cards or go on the Marketplace shopping list, a deck saved on Dream Decks is a dream deck, and
"I Built It" / "Move to Dream Decks" move a deck between the tabs. Desktop and phone.
Run: python3 build/tests/dream_decks_test.py   (needs playwright + Chromium; no internet)"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PH = os.path.join(HERE, "ph.png")
if not os.path.exists(PH):
    from PIL import Image; Image.new("RGB", (744, 1039), (60, 70, 110)).save(PH)
DECKS = [{"id": "dshen", "name": "Shen Deck", "sub": "Your deck", "text": "Main deck:\n3 Discipline\n2 Get Excited!"},
         {"id": "dazir", "name": "Azir Dream", "sub": "Your deck", "text": "Main deck:\n3 Discipline\n1 Gust", "dream": True}]
SHOTS = os.environ.get("SHOTS")
TABS = "Array.from(document.querySelectorAll('#deck-tabs button b')).map(b => b.textContent)"

async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8780"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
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
                await pg.add_init_script(f"if (!sessionStorage.getItem('t')){{ sessionStorage.setItem('t', 1); localStorage.setItem('rb-decks', JSON.stringify({json.dumps(DECKS)})); localStorage.setItem('rb-counts', JSON.stringify({{'ogn-058-298': 3}})); }}")
                await pg.goto("http://127.0.0.1:8780/index.html"); await pg.wait_for_timeout(900)
                await pg.click("#t-decks"); await pg.wait_for_timeout(300)
                check(await pg.evaluate(TABS) == ["Shen Deck"], f"{size}: My Decks shows only the real deck")
                body = await pg.text_content("#view-decks")
                check("Also in" not in body and "buy 3 more" not in body, f"{size}: the dream deck doesn't count against the real deck")
                await pg.click("#t-dream"); await pg.wait_for_timeout(300)
                check(await pg.evaluate(TABS) == ["Azir Dream"], f"{size}: Dream Decks shows only the dream deck")
                body = await pg.text_content("#view-dream")
                check("Also in Shen Deck (3)" in body and "buy 3 more" in body, f"{size}: dream deck shows what the real deck uses")
                check(await pg.is_visible("#view-dream #deck-body") and not await pg.is_visible("#view-decks"), f"{size}: workspace is in the Dream Decks tab")
                if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, f"dream-{size}.png"), full_page=True)
                await pg.click("#t-shop"); await pg.wait_for_timeout(400)
                shop = await pg.text_content("#view-shop")
                check("Gust" not in shop, f"{size}: dream deck cards aren't on the shopping list")
                # a new deck saved on Dream Decks is a dream deck
                await pg.click("#t-dream"); await pg.wait_for_timeout(200)
                check((await pg.text_content("#dk-title")) == "Add a Dream Deck", f"{size}: Add a Dream Deck")
                await pg.click("#dk-title"); await pg.fill("#dk-name", "Kai'Sa Dream"); await pg.fill("#dk-list", "2 Gust"); await pg.click("#dk-save"); await pg.wait_for_timeout(300)
                check(await pg.evaluate(TABS) == ["Azir Dream", "Kai'Sa Dream"], f"{size}: new deck is on Dream Decks {await pg.evaluate(TABS)}")
                # I built it
                await pg.click("#dk-move"); await pg.wait_for_timeout(300)
                check(await pg.get_attribute('#t-decks', 'aria-selected') == 'true' and await pg.evaluate(TABS) == ["Shen Deck", "Kai'Sa Dream"], f"{size}: I Built It moves it to My Decks {await pg.evaluate(TABS)}")
                check(await pg.evaluate("(JSON.parse(localStorage.getItem('rb-decks')).find(d => d.name === \"Kai'Sa Dream\") || {}).dream") is None, f"{size}: saved without the dream flag")
                # and back
                await pg.click("#dk-move"); await pg.wait_for_timeout(300)
                check(await pg.get_attribute('#t-dream', 'aria-selected') == 'true' and "Kai'Sa Dream" in await pg.evaluate(TABS), f"{size}: Move to Dream Decks")
                # edit keeps it a dream deck
                await pg.click("#dk-edit"); await pg.fill("#dk-list", "3 Gust"); await pg.click("#dk-save"); await pg.wait_for_timeout(300)
                check("Kai'Sa Dream" in await pg.evaluate(TABS), f"{size}: editing keeps it a dream deck")
                await pg.reload(); await pg.wait_for_timeout(900)
                check(await pg.get_attribute('#t-dream', 'aria-selected') == 'true' and await pg.is_visible("#view-dream #deck-body"), f"{size}: refresh stays on Dream Decks")
                check(not errs, f"{size}: no JS errors {errs}")
            await b.close()
    finally:
        srv.terminate()
    print("ALL GOOD" if not bad else f"{len(bad)} FAILED"); sys.exit(1 if bad else 0)

asyncio.run(main())
