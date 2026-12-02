#!/usr/bin/env python3
"""My Decks: a card in two decks shows how many more to buy to build both (3 Discipline owned, Shen 3 + Azir 3
= buy 3 more, on both decks), buying more clears it, and a card in one deck only gets no line. Desktop and phone.
Run: python3 build/tests/deck_share_test.py   (needs playwright + Chromium; no internet)"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PH = os.path.join(HERE, "ph.png")
if not os.path.exists(PH):
    from PIL import Image; Image.new("RGB", (744, 1039), (60, 70, 110)).save(PH)
DECKS = [{"id": "dshen", "name": "Shen Deck", "sub": "Your deck", "text": "Main deck:\n3 Discipline\n2 Get Excited!"},
         {"id": "dazir", "name": "Azir Deck", "sub": "Your deck", "text": "Main deck:\n3 Discipline"}]
SHOTS = os.environ.get("SHOTS")

async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8779"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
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
                await pg.add_init_script(f"if (!sessionStorage.getItem('t')){{ sessionStorage.setItem('t', 1); localStorage.setItem('rb-decks', JSON.stringify({json.dumps(DECKS)})); localStorage.setItem('rb-deck', JSON.stringify('dshen')); localStorage.setItem('rb-counts', JSON.stringify({{'ogn-058-298': 3}})); }}")
                await pg.goto("http://127.0.0.1:8779/index.html"); await pg.wait_for_timeout(900)
                await pg.click("#t-decks"); await pg.wait_for_timeout(300)
                for deck in ["dshen", "dazir"]:
                    await pg.click(f"#deck-tabs [data-d='{deck}']"); await pg.wait_for_timeout(200)
                    rows = await pg.eval_on_selector_all("#deck-body .dk-card, #deck-body .dk-tile", "els => els.map(e => e.innerText)")
                    disc = next((t for t in rows if "Discipline" in t), "")
                    other = "Azir Deck (3)" if deck == "dshen" else "Shen Deck (3)"
                    check(f"Also in {other}" in disc and "buy 3 more" in disc, f"{size} {deck}: Discipline says buy 3 more ({disc!r})")
                    check(all("Also in" not in t for t in rows if "Get Excited" in t), f"{size} {deck}: one-deck card has no line")
                    check("3 more copies" in await pg.text_content("#deck-summary"), f"{size} {deck}: header note")
                    if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, f"share-{size}-{deck}.png"), full_page=True)
                # own 6: enough for both
                await pg.evaluate("localStorage.setItem('rb-counts', JSON.stringify({'ogn-058-298': 3, 'opp-058-298': 3}))"); await pg.reload(); await pg.wait_for_timeout(900)
                await pg.click("#t-decks"); await pg.click("#deck-tabs [data-d='dshen']"); await pg.wait_for_timeout(200)
                t = await pg.text_content("#deck-body")
                check("enough for all of them (6 for 6)" in t, f"{size}: 6 owned is enough")
                check(not errs, f"{size}: no JS errors {errs}")
            await b.close()
    finally:
        srv.terminate()
    print("ALL GOOD" if not bad else f"{len(bad)} FAILED"); sys.exit(1 if bad else 0)

asyncio.run(main())
