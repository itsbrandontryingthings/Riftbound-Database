#!/usr/bin/env python3
"""Shared collections with the fake Supabase: Alex starts one with their cards, Sam joins from an invite link and
adds theirs (counts add up), both change cards at the same moment (neither change is lost), decks stay each
person's own, Alex leaves going back to their own cards, Sam leaves keeping a copy (the last one out deletes it).
Also: the button stays hidden while the SQL hasn't been run, and the dialog fits a phone.
Run: python3 build/tests/shared_collection_test.py   (needs playwright + Chromium; no internet)"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PH = os.path.join(HERE, "ph.png")
if not os.path.exists(PH):
    from PIL import Image; Image.new("RGB", (744, 1039), (60, 70, 110)).save(PH)
SHOTS = os.environ.get("SHOTS")
BASE = "http://127.0.0.1:8781/index.html"
ALEX_DECK = [{"id": "dalex", "name": "Alex Deck", "sub": "Your deck", "text": "Main deck:\n3 Discipline"}]

async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8781"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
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
            async def state(): return await pg.evaluate("window.rbShared.state && JSON.parse(JSON.stringify(window.rbShared.state))")
            async def counts(): return await pg.evaluate("JSON.parse(localStorage.getItem('rb-counts') || '{}')")
            async def auth(email, new):
                await pg.click("#acct-in")
                if new: await pg.click("#auth-switch")
                await pg.fill("#auth-email", email); await pg.fill("#auth-pass", "secret12"); await pg.click("#auth-go"); await pg.wait_for_timeout(1000)
            async def start_as(c, decks):
                await pg.evaluate(f"localStorage.setItem('rb-counts', {json.dumps(json.dumps(c))}); localStorage.setItem('rb-decks', {json.dumps(json.dumps(decks))})")
                await pg.reload(); await pg.wait_for_timeout(700)
            async def plus(cid): await pg.click(f'#list .card[data-id="{cid}"] button[data-a="1"]')

            await pg.goto(BASE); await pg.wait_for_timeout(800)
            A, B, C = await pg.evaluate("[...document.querySelectorAll('#list .card')].slice(0, 3).map(e => e.dataset.id)")

            # SQL not run yet: no button
            await pg.evaluate("localStorage.setItem('__noshc', '1')")
            await start_as({A: 2, B: 1}, ALEX_DECK); await auth("alex@example.com", True)
            check(await pg.is_hidden("#shc-open"), "button hidden while the SQL hasn't been run")
            await pg.evaluate("localStorage.removeItem('__noshc')"); await pg.reload(); await pg.wait_for_timeout(1000)
            check(await pg.is_visible("#shc-open"), "button shows once it's switched on")

            # Alex starts one
            await pg.click("#shc-open"); await pg.wait_for_timeout(300)
            check("Your 3 cards" in await pg.text_content("#shc-body") and await pg.input_value("#shc-me") == "alex", "dialog: your name filled in")
            await pg.click("#shc-create"); await pg.wait_for_timeout(300)
            check("err" in await pg.get_attribute("#shc-msg", "class"), "asks for a name")
            await pg.fill("#shc-name", "Our Bulk Box"); await pg.click("#shc-create"); await pg.wait_for_timeout(500)
            s = await state(); code = s and s["code"]
            check(bool(code) and s["base"] == {A: 2, B: 1}, f"started with Alex's cards ({s and s['base']})")
            check(await pg.text_content("#shc-code-show") == code[:4] + "-" + code[4:], "code shown as XXXX-XXXX")
            if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, "shc-alex-created.png"))
            await pg.click("#shc-x")
            check("is ready" in await pg.text_content("#shc-line") and "Our Bulk Box" in await pg.text_content("#shc-open"), "line + button say it's ready")
            await plus(C); await pg.wait_for_timeout(1200)
            d = await db(); sc = d["shc"][0]["counts"]
            check(sc == {A: 2, B: 1, C: 1}, f"Alex's + goes to the shared collection ({sc})")
            check(d["collections"]["u-alex"]["counts"] == {A: 2, B: 1}, "Alex's own cards kept apart, untouched")
            await pg.click("#acct-out"); await pg.wait_for_timeout(500)
            check(await pg.is_hidden("#shc-open") and await pg.is_hidden("#shc-line"), "signed out: nothing shown")

            # Sam joins from the invite link and adds their cards
            await start_as({B: 3}, []); await auth("sam@example.com", True)
            await pg.goto(BASE + "#join=" + code[:4] + "-" + code[4:]); await pg.wait_for_timeout(2200)
            check(await pg.is_visible("#shc-dlg") and await pg.input_value("#shc-code") == code[:4] + "-" + code[4:], "invite link opens the dialog with the code")
            if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, "shc-sam-join.png"))
            await pg.click("#shc-join"); await pg.wait_for_timeout(500)
            s = await state()
            check(s and s["base"] == {A: 2, B: 4, C: 1}, f"Sam's cards were added ({s and s['base']})")
            check(await counts() == {A: 2, B: 4, C: 1}, "Sam's Collection shows the shared cards")
            check([m["name"] for m in s["members"]] == ["alex", "sam"], "both are members")
            await pg.click("#shc-x")
            check("shared with alex" in (await pg.text_content("#shc-line")), "line: shared with alex")
            check(await pg.evaluate("JSON.parse(localStorage.getItem('rb-decks'))") == [], "Sam doesn't get Alex's deck")
            out = await pg.text_content(f'#list .card[data-id="{B}"] output')
            check(out == "4", f"card row shows 4 ({out})")

            # both change at the same moment: Sam adds A here while Alex added 2 of C elsewhere
            await plus(A)
            await pg.evaluate(f"""(() => {{ const d = JSON.parse(localStorage.getItem('__db')); d.shc[0].counts[{json.dumps(C)}] += 2; localStorage.setItem('__db', JSON.stringify(d)); }})()""")
            await pg.evaluate("window.rbShared.refresh()"); await pg.wait_for_timeout(1500)
            sc = (await db())["shc"][0]["counts"]
            check(sc == {A: 3, B: 4, C: 3}, f"neither change lost on the server ({sc})")
            check(await counts() == {A: 3, B: 4, C: 3}, "and on screen")
            check(await pg.text_content(f'#list .card[data-id="{C}"] output') == "3", "partner's change shows in the list")
            await pg.click("#acct-out"); await pg.wait_for_timeout(500)

            # Alex sees it all, keeps their deck, then leaves going back to their own cards
            await auth("alex@example.com", False); await pg.wait_for_timeout(500)
            check(await counts() == {A: 3, B: 4, C: 3}, "Alex sees Sam's changes")
            check([x["name"] for x in await pg.evaluate("JSON.parse(localStorage.getItem('rb-decks'))")] == ["Alex Deck"], "Alex still has their own deck")
            await pg.click("#shc-open"); await pg.wait_for_timeout(300)
            await pg.click("#shc-leave-back"); await pg.wait_for_timeout(600)
            check(await counts() == {A: 2, B: 1} and await state() is None, "Alex back to their own cards")
            d = await db()
            check(len(d["shc"]) == 1 and list(d["shm"].keys()) == ["u-sam"], "Sam still in it")
            check(d["collections"]["u-alex"]["counts"] == {A: 2, B: 1}, "Alex's account saved")
            await pg.click("#shc-x"); await pg.click("#acct-out"); await pg.wait_for_timeout(400)

            # Sam leaves keeping a copy; last one out deletes it
            await auth("sam@example.com", False); await pg.wait_for_timeout(500)
            check("Our Bulk Box is ready" in await pg.text_content("#shc-line") and "alex" not in await pg.text_content("#shc-line"), "Sam's line after Alex left")
            await pg.click("#shc-open"); await pg.wait_for_timeout(300)
            await pg.click("#shc-leave-copy"); await pg.wait_for_timeout(1500)
            d = await db()
            check(await counts() == {A: 3, B: 4, C: 3} and d["collections"]["u-sam"]["counts"] == {A: 3, B: 4, C: 3}, "Sam kept a copy, saved to their account")
            check(d["shc"] == [] and d["shm"] == {}, "shared collection deleted")
            check(await pg.is_visible("#shc-join"), "dialog back to Join / Start")

            # wrong code, then the phone layout
            await pg.fill("#shc-code", "ZZZZ-ZZZZ"); await pg.click("#shc-join"); await pg.wait_for_timeout(300)
            check("No shared collection has that code" in await pg.text_content("#shc-msg"), "wrong code message")
            await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(300)
            wide = await pg.evaluate("document.getElementById('shc-dlg').scrollWidth <= document.getElementById('shc-dlg').clientWidth + 1")
            check(wide, "dialog fits a phone")
            if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, "shc-phone.png"))
            await pg.click("#shc-x"); await pg.evaluate("window.scrollTo(0, 0)")
            if SHOTS: await pg.screenshot(path=os.path.join(SHOTS, "shc-phone-top.png"))
            check(not errs, f"no JS errors {errs}")
            await b.close()
    finally:
        srv.terminate()
    print("ALL GOOD" if not bad else f"{len(bad)} FAILED"); sys.exit(1 if bad else 0)

asyncio.run(main())
