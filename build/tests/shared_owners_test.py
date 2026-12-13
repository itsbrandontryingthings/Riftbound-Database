#!/usr/bin/env python3
"""Whose cards in a shared collection (fake Supabase): Alex starts one with 2 A + 1 B, Sam joins adding 3 B + 1 C.
The "Whose cards" menu shows each person's count; My cards / Alex's cards show only their copies (and switch to
"I have"); + / − while looking at Alex's cards change Alex's (and the server is told so); − on Everyone takes from
your own first; copies nobody is sorted to show under "Not sorted yet"; Reset filters goes back to everyone.
Desktop, then a phone check of the menu. Run: python3 build/tests/shared_owners_test.py   (playwright + Chromium)"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PH = os.path.join(HERE, "ph.png")
if not os.path.exists(PH):
    from PIL import Image; Image.new("RGB", (744, 1039), (60, 70, 110)).save(PH)
SHOTS = os.environ.get("SHOTS")
BASE = "http://127.0.0.1:8782/index.html"

async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8782"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    bad = []
    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what)
        if not ok: bad.append(what)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch()
            ctx = await b.new_context(viewport={"width": 1400, "height": 900})
            async def h(r):
                u = r.request.url
                if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
                if "rgpub" in u or "tcgplayer-cdn" in u: return await r.fulfill(path=PH)
                if "fonts.g" in u: return await r.abort()
                await r.continue_()
            await ctx.route("**/*", h)
            pg = await ctx.new_page(); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
            async def db(): return await pg.evaluate("JSON.parse(localStorage.getItem('__db') || '{}')")
            async def auth(email, new):
                await pg.click("#acct-in")
                if new: await pg.click("#auth-switch")
                await pg.fill("#auth-email", email); await pg.fill("#auth-pass", "secret12"); await pg.click("#auth-go"); await pg.wait_for_timeout(1000)
            async def start_as(c):
                await pg.evaluate(f"localStorage.setItem('rb-counts', {json.dumps(json.dumps(c))}); localStorage.setItem('rb-decks', '[]')")
                await pg.reload(); await pg.wait_for_timeout(700)
            async def rows(): return await pg.evaluate("Object.fromEntries([...document.querySelectorAll('#list .card')].map(e => [e.dataset.id, +e.querySelector('output').textContent]))")
            async def opts(): return await pg.evaluate("[...document.querySelectorAll('#whose option')].map(o => o.textContent)")
            async def pick(label):
                await pg.select_option("#whose", label=label); await pg.wait_for_timeout(300)
            async def members(): return {m["name"]: m["counts"] for m in (await pg.evaluate("JSON.parse(JSON.stringify(window.rbShared.state.members))"))}

            await pg.goto(BASE); await pg.wait_for_timeout(800)
            A, B, C = await pg.evaluate("[...document.querySelectorAll('#list .card')].slice(0, 3).map(e => e.dataset.id)")
            await start_as({A: 2, B: 1}); await auth("alex@example.com", True)
            check(await pg.is_hidden("#whose"), "menu hidden before anyone shares")
            await pg.click("#shc-open"); await pg.fill("#shc-name", "Our Bulk Box"); await pg.click("#shc-create"); await pg.wait_for_timeout(500)
            code = (await pg.evaluate("window.rbShared.state.code")); await pg.click("#shc-x")
            check(await pg.is_hidden("#whose"), "still hidden while Alex is alone")
            await pg.click("#acct-out"); await pg.wait_for_timeout(400)

            await start_as({B: 3, C: 1}); await auth("sam@example.com", True)
            await pg.click("#shc-open"); await pg.fill("#shc-code", code); await pg.click("#shc-join"); await pg.wait_for_timeout(500)
            check("alex · 3 cards" in await pg.text_content("#shc-body") and "sam (you) · 4 cards" in await pg.text_content("#shc-body"), "dialog shows each person's cards")
            await pg.click("#shc-x")
            check(await pg.is_visible("#whose"), "menu shows once two people share")
            check(await opts() == ["👥 Everyone's cards", "alex's cards (3)", "My cards (4)"], f"menu options {await opts()}")

            await pick("My cards (4)")
            check(await rows() == {B: 3, C: 1}, f"My cards: only Sam's copies ({await rows()})")
            check(await pg.get_attribute("#s-have", "aria-pressed") == "true", "switched to I have")
            check((await pg.text_content("#c-copies")).startswith("4 total copies"), "summary counts Sam's cards")
            if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, "own-mine.png"))

            await pick("alex's cards (3)")
            check(await rows() == {A: 2, B: 1}, f"Alex's cards ({await rows()})")
            await pg.click(f'#list .card[data-id="{A}"] button[data-a="1"]'); await pg.wait_for_timeout(200)
            check((await rows())[A] == 3, "+ on Alex's view shows 3 at once")
            await pg.click(f'#list .card[data-id="{B}"] button[data-a="-1"]'); await pg.wait_for_timeout(1300)
            check(B not in await rows(), "− took Alex's only B (gone from Alex's view)")
            d = await db(); sm = {m["name"]: m["counts"] for m in d["shm"].values()}
            check(sm == {"alex": {A: 3}, "sam": {B: 3, C: 1}} and d["shc"][0]["counts"] == {A: 3, B: 3, C: 1}, f"server: Alex's cards changed, not Sam's ({sm}, {d['shc'][0]['counts']})")
            check(any(x.get("p_who") for x in await pg.evaluate("window.__shcApply")), "change sent as Alex's")
            check(await members() == {"alex": {A: 3}, "sam": {B: 3, C: 1}}, "page agrees with the server")
            check(await opts() == ["👥 Everyone's cards", "alex's cards (3)", "My cards (4)"], f"menu counts follow ({await opts()})")
            lb = await pg.evaluate(f"(() => {{ document.querySelector('#list .card[data-id=\"{A}\"] img, #list .card[data-id=\"{A}\"] .thumb')?.click(); return 1; }})()")
            await pg.wait_for_timeout(400)
            if await pg.is_visible("#lb"):
                t = await pg.text_content("#lb .iown")
                check("alex owns 3" in t, f"info sheet says alex owns 3 ({t.strip()[:40]})")
                await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)

            await pick("👥 Everyone's cards")
            await pg.click("#s-all"); await pg.wait_for_timeout(200)
            await pg.click(f'#list .card[data-id="{B}"] button[data-a="-1"]'); await pg.wait_for_timeout(1300)
            check((await members())["sam"].get(B) == 2, "− on Everyone takes from your own cards")

            # copies nobody is sorted to (e.g. from before) show as Not sorted yet
            await pg.evaluate(f"(() => {{ const d = JSON.parse(localStorage.getItem('__db')); d.shc[0].counts[{json.dumps(C)}] += 2; localStorage.setItem('__db', JSON.stringify(d)); }})()")
            await pg.evaluate("window.rbShared.refresh()"); await pg.wait_for_timeout(600)
            check("Not sorted yet (2)" in await opts(), f"Not sorted yet option ({await opts()})")
            await pick("Not sorted yet (2)")
            check(await rows() == {C: 2}, f"Not sorted view ({await rows()})")
            await pg.click(f'#list .card[data-id="{C}"] button[data-a="-1"]'); await pg.wait_for_timeout(1300)
            check((await db())["shc"][0]["counts"][C] == 2 and (await members())["sam"].get(C) == 1, "− there takes a not-sorted copy, not Sam's")

            await pg.click("#freset"); await pg.wait_for_timeout(300)
            check(await pg.evaluate("window.rbShared.who") == "" and await pg.input_value("#whose") == "", "Reset filters goes back to everyone")

            await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(300)
            await pick("My cards (3)")
            fits = await pg.evaluate("(() => { const r = document.getElementById('whose').getBoundingClientRect(); return r.right <= innerWidth && r.width > 100; })()")
            check(fits, "menu fits a phone")
            if SHOTS:
                await pg.evaluate("document.getElementById('whose').scrollIntoView({block: 'center'})")
                await pg.screenshot(path=os.path.join(SHOTS, "own-phone.png"))
            check(not errs, f"no JS errors {errs}")
            await b.close()
    finally:
        srv.terminate()
    print("ALL GOOD" if not bad else f"{len(bad)} FAILED"); sys.exit(1 if bad else 0)

asyncio.run(main())
