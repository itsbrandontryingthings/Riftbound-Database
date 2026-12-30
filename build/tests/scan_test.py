#!/usr/bin/env python3
"""Card scanner test: real card pictures (from Riot's image server) are turned into phone-like photos (card on a busy
table, tilted, blurred, JPEG), fed to Open Packs → Scan Cards → Take a Photo Instead, and the card it finds is checked
(right name; right printing). Then one is added and must show in This Pack. Needs internet (card images + Tesseract.js).
Run: python3 build/tests/scan_test.py [how many cards, default 16]"""
import asyncio, io, os, random, re, json, subprocess, sys, tempfile, time, urllib.request
from PIL import Image, ImageFilter, ImageDraw
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
N = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 16
NB = 8                                            # battlefields, read with the sideways frame
NR = 8                                            # runes ("VEN • R02", no set size)
NE = 6                                            # photos of a table with no card on it
NM = 10                                           # cards that mention runes in their rules text
RC = "https://cmsassets.rgpub.io/sanity/images/dsfx7636/game_data_live/"

UPRIGHT = """{ const m = navigator.mediaDevices, g = m.getUserMedia.bind(m);
  m.getUserMedia = c => { const v = {...c.video}; [v.width, v.height] = [v.height, v.width]; return g({...c, video: v}); }; }"""      # like a phone held upright; the fake camera would crop the picture instead

def cards():
    s = open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read()
    return json.loads(re.search(r"RB_CARDS\s*=\s*(\[.*\])", s, re.S).group(1).rstrip(";"))

def photo(card_img, rnd):
    """the card on a cluttered background, a bit rotated, smaller, blurred and compressed like a phone photo"""
    bg = Image.new("RGB", (1200, 1600), (rnd.randint(30, 200),) * 3); d = ImageDraw.Draw(bg)
    for _ in range(40):
        x, y = rnd.randint(0, 1200), rnd.randint(0, 1600)
        d.rectangle([x, y, x + rnd.randint(20, 300), y + rnd.randint(20, 300)], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    wide = card_img.width > card_img.height       # battlefields are sideways: across the width of a phone held upright
    w = rnd.randint(980, 1150) if wide else rnd.randint(780, 1000); c = card_img.convert("RGB").resize((w, int(w * card_img.height / card_img.width)))
    c = c.rotate(rnd.uniform(-6, 6), expand=True, fillcolor=(0, 0, 0))
    bg.paste(c, ((1200 - c.width) // 2 + rnd.randint(-40, 40), (1600 - c.height) // 2 + rnd.randint(-40, 40)))
    bg = bg.filter(ImageFilter.GaussianBlur(rnd.uniform(0.6, 1.4)))
    b = io.BytesIO(); bg.save(b, "JPEG", quality=rnd.randint(55, 80)); return b.getvalue()

async def main():
    rnd = random.Random(7); ALL = cards(); C = [c for c in ALL if c.get("img") and not c.get("token")]
    pick = rnd.sample([c for c in C if c["type"] not in ("Battlefield", "Rune")], N) + rnd.sample([c for c in C if c["type"] == "Battlefield"], NB)
    pick += random.Random(3).sample([c for c in C if c["type"] == "Rune"], NR)
    # cards whose rules text mentions runes ("channel 1 rune"): must never come up as a rune card
    t = open(os.path.join(ROOT, "text.js"), encoding="utf-8").read(); TX = json.loads(re.search(r"RB_TEXT\s*=\s*(\{.*\})", t, re.S).group(1).rstrip(";"))["n"]
    nk = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    ment = [c for c in C if c["type"] != "Rune" and re.search(r"\brunes?\b", (TX.get(nk(c["name"])) or [""] * 4)[3] or "", re.I)]
    ment = random.Random(5).sample(ment, NM); MENT = {c["id"] for c in ment}; pick += ment
    tmp = tempfile.mkdtemp(); files = []
    for c in pick:
        raw = urllib.request.urlopen(f"{RC}{c['img']}?accountingTag=RB&fm=png&w=744", timeout=30).read()
        p = os.path.join(tmp, c["id"].replace("*", "s") + ".jpg"); open(p, "wb").write(photo(Image.open(io.BytesIO(raw)), rnd)); files.append((c, p))
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8766"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    name_ok = print_ok = bf_ok = ru_ok = ru_pr = phantom = 0; sims = []
    try:
        async with async_playwright() as pw:
            b = await pw.chromium.launch(); pg = await b.new_page(viewport={"width": 390, "height": 844}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            async def h(r):
                u = r.request.url
                if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
                if "fonts.g" in u: return await r.abort()
                await r.continue_()
            await pg.route("**/*", h)
            await pg.goto("http://127.0.0.1:8766/index.html"); await pg.wait_for_timeout(800)
            await pg.click("#t-packs"); await pg.click("#sc-open"); await pg.wait_for_timeout(500)
            for c, p in files:
                await pg.evaluate("() => { document.getElementById('sc-res').hidden = true; window.__t0 = performance.now(); }")
                await pg.set_input_files("#sc-file", p)
                try: await pg.wait_for_function("() => !document.getElementById('sc-res').hidden || /Couldn't/.test(document.getElementById('sc-msg').textContent)", timeout=90000)
                except Exception: pass
                ms = await pg.evaluate("() => Math.round(performance.now() - window.__t0)")
                got = await pg.evaluate("() => document.getElementById('sc-res').hidden ? '' : document.querySelector('.sc-p[aria-pressed=true]')?.dataset.id || document.getElementById('sc-name').textContent")
                gc = next((x for x in ALL if x["id"] == got), None); nm = gc and gc["name"] == c["name"]; pr = got == c["id"]
                if c["id"] in MENT: phantom += bool(gc and gc["type"] == "Rune")
                elif c["type"] == "Battlefield": bf_ok += bool(nm)
                elif c["type"] == "Rune": ru_ok += bool(nm); ru_pr += bool(pr)
                else: name_ok += bool(nm); print_ok += bool(pr)
                ai = await pg.evaluate("() => rbScan.ai ? [rbScan.ai.sim, rbScan.ai.gap] : null"); sims.append((bool(nm), ai[0] if ai else None))
                print(f"{'OK ' if pr else 'name' if nm else 'MISS'}  {c['id']:<16} {c['name'][:34]:<34} -> {got or '(nothing)'}  {ms} ms" + (f"  match {ai[0]:.2f} gap {ai[1]:.2f}" if ai else ""))
                if gc and await pg.is_visible("#sc-skip"): await pg.click("#sc-skip")
            # photos with no card in them must find nothing
            empty_ok = 0
            for i in range(NE):
                bg = Image.new("RGB", (1200, 1600), (rnd.randint(30, 200),) * 3); d = ImageDraw.Draw(bg)
                for _ in range(60):
                    x, y = rnd.randint(0, 1200), rnd.randint(0, 1600)
                    d.rectangle([x, y, x + rnd.randint(20, 400), y + rnd.randint(20, 400)], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
                ep = os.path.join(tmp, f"empty{i}.jpg"); bg.save(ep, "JPEG", quality=70)
                await pg.evaluate("() => { document.getElementById('sc-res').hidden = true; rbScan.ai = null; }")
                await pg.set_input_files("#sc-file", ep)
                await pg.wait_for_function("() => !document.getElementById('sc-res').hidden || /Couldn't/.test(document.getElementById('sc-msg').textContent)", timeout=90000)
                hid = await pg.evaluate("() => document.getElementById('sc-res').hidden"); empty_ok += hid
                ai = await pg.evaluate("() => rbScan.ai && rbScan.ai.sim"); sims.append((None, ai))
                print(f"empty photo {i}: {'nothing found (right)' if hid else 'FOUND A CARD (wrong)'}  best match {ai if ai is None else round(ai, 2)}")
                if not hid: await pg.click("#sc-skip")
            ok_s = sorted(s for n, s in sims if n and s is not None); no_s = sorted(s for n, s in sims if n is None and s is not None)
            if ok_s: print(f"match strength: right cards {ok_s[0]:.2f} to {ok_s[-1]:.2f}; empty photos up to {max(no_s) if no_s else 0:.2f}")
            # add the last match and check it's in This Pack
            await pg.set_input_files("#sc-file", files[0][1])
            await pg.wait_for_function("() => !document.getElementById('sc-res').hidden", timeout=60000)
            await pg.click("#sc-add"); await pg.click("#sc-add"); await pg.click("#sc-add"); await pg.wait_for_timeout(300)
            print("added note:", await pg.inner_text("#sc-done"))
            three = await pg.evaluate("() => JSON.parse(localStorage.getItem('rb-pack')).length")
            await pg.click("#sc-undo"); await pg.wait_for_timeout(200)
            two = await pg.evaluate("() => JSON.parse(localStorage.getItem('rb-pack')).length")
            spam_ok = three == 3 and two == 2; print(f"Add tapped 3 times -> {three} in pack, after Undo {two}:", "OK" if spam_ok else "WRONG")
            await pg.screenshot(path=os.path.join(tmp, "scanner_phone.png"))
            await pg.click("#sc-close"); print("This Pack:", await pg.inner_text("#qa-count"))
            await b.close()
            # live camera: Chromium's fake camera plays a phone-like photo; a card, then a battlefield with ▭ Battlefield on
            async def live(c, path, wide, auto=False):
                mj = os.path.join(tmp, "camera.mjpeg"); im = Image.open(path).resize((720, 960))
                # with Auto-add, the picture keeps going blurry for a moment (like a phone refocusing), the card never leaves
                frames = [im] * 10 if not auto else ([im] * 45 + [im.filter(ImageFilter.GaussianBlur(14))] * 150) * 2
                with open(mj, "wb") as f:
                    for fr in frames: b2 = io.BytesIO(); fr.save(b2, "JPEG", quality=85); f.write(b2.getvalue())
                b = await pw.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-video-capture={mj}"])
                ctx = await b.new_context(viewport={"width": 390, "height": 844}, permissions=["camera"]); await ctx.add_init_script(UPRIGHT); pg = await ctx.new_page()
                pg.on("pageerror", lambda e: errs.append(str(e))); await pg.route("**/*", h)
                await pg.goto("http://127.0.0.1:8766/index.html"); await pg.wait_for_timeout(800)
                await pg.click("#t-packs"); await pg.click("#sc-open")
                if wide: await pg.click("#sc-wide")
                if auto: await pg.check("#sc-auto")
                try:
                    await pg.wait_for_function("() => !document.getElementById('sc-res').hidden", timeout=60000)
                    cam = await pg.text_content("#sc-name")
                    if auto:                           # added once, and not again while the card stays in view
                        await pg.wait_for_timeout(500); n1 = await pg.evaluate("() => JSON.parse(localStorage.getItem('rb-pack') || '[]').length")
                        await pg.wait_for_timeout(20000); n2 = await pg.evaluate("() => JSON.parse(localStorage.getItem('rb-pack') || '[]').length")
                        print(f"auto-add: {n1} added, {n2} after 20 more seconds in view (going blurry now and then)")
                        if not (n1 == 1 and n2 == 1): cam = f"auto-add added {n2}"
                except Exception: cam = "(nothing found)"
                await pg.screenshot(path=os.path.join(tmp, f"scanner_camera{'_wide' if wide else ''}.png"))
                ok = cam == c["name"]; print(f"live camera{' (battlefield)' if wide else ''}: expected {c['name']}, found {cam} -> {'OK' if ok else 'WRONG'}")
                await pg.click("#sc-close"); await pg.wait_for_timeout(300)
                off = await pg.evaluate("() => !document.getElementById('sc-video').srcObject"); print("camera off after Done:", off)
                await b.close(); return ok and off
            cam_ok = await live(*files[1], False, auto=True) and spam_ok
            bfs = [f for f in files if f[0]["type"] == "Battlefield"]; cam_ok = await live(*bfs[0], True) and cam_ok
            print(f"\nright card {name_ok}/{N}, right printing {print_ok}/{N}, battlefields {bf_ok}/{NB}, runes {ru_ok}/{NR} (right printing {ru_pr}/{NR}), phantom runes {phantom}/{NM}, empty photos right {empty_ok}/{NE}; errors: {errs or 'none'}; photos + screenshots in {tmp}")
            return 1 if errs or name_ok < N * 0.75 or bf_ok < NB * 0.75 or ru_ok < NR * 0.75 or phantom or empty_ok < NE or not cam_ok else 0
    finally:
        srv.terminate()
if __name__ == "__main__": sys.exit(asyncio.run(main()))
