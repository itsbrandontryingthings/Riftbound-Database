#!/usr/bin/env python3
"""Scanner: cards that look alike (same colours, same layout) must still be told apart. Each card below is turned into
several phone-like photos (busy table, tilt, blur, JPEG, darker / warmer / brighter light) and read with Take a Photo;
the name found must be right. Brandon reported Evelynn - In Control coming up as Bedeviling Stranger or Edge of Night.
Needs internet. Run: python3 build/tests/scan_confusers_test.py [page, default index.html] [photos per card, default 6]"""
import asyncio, io, json, os, random, re, subprocess, sys, tempfile, time, urllib.request
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PAGE = sys.argv[1] if len(sys.argv) > 1 else "index.html"
PER = int(sys.argv[2]) if len(sys.argv) > 2 else 6
RC = "https://cmsassets.rgpub.io/sanity/images/dsfx7636/game_data_live/"
LIGHTS = ["foil", "foil glare", "normal", "foil", "foil glare", "dark"]
IDS = ["tcg-722871", "tcg-722872", "tcg-722873", "tcg-722851", "sfd-139-221", "tcg-722297", "tcg-722844", "unl-141-219"]

def cards():
    s = open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read()
    return json.loads(re.search(r"RB_CARDS\s*=\s*(\[.*\])", s, re.S).group(1).rstrip(";"))

def foil(c, rnd, strong):
    """a foil card under a lamp: a rainbow sheen across it and a bright glare patch"""
    W, H = c.size; ang = rnd.uniform(0, 3.14); import math
    rb = Image.new("RGB", (W, H)); px = rb.load()
    for y in range(0, H, 2):
        for x in range(0, W, 2):
            t = (x * math.cos(ang) + y * math.sin(ang)) / 90.0
            col = tuple(int(128 + 127 * math.sin(t + k * 2.1)) for k in range(3))
            for dy in (0, 1):
                for dx in (0, 1):
                    if x + dx < W and y + dy < H: px[x + dx, y + dy] = col
    out = Image.blend(c, Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), rb, Image.new("L", (W, H), 0)), 0.32 if strong else 0.22)
    if strong:
        m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m); gx, gy = rnd.randint(W // 5, 4 * W // 5), rnd.randint(H // 6, H // 2)
        d.ellipse([gx - W // 3, gy - H // 7, gx + W // 3, gy + H // 7], fill=200); m = m.filter(ImageFilter.GaussianBlur(W // 10))
        out = Image.composite(Image.new("RGB", (W, H), (250, 250, 245)), out, m)
    return out

def photo(card, rnd, light):
    bg = Image.new("RGB", (1200, 1600), (rnd.randint(30, 200),) * 3); d = ImageDraw.Draw(bg)
    for _ in range(40):
        x, y = rnd.randint(0, 1200), rnd.randint(0, 1600)
        d.rectangle([x, y, x + rnd.randint(20, 300), y + rnd.randint(20, 300)], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    w = rnd.randint(820, 1000); c = card.convert("RGB")
    if light.startswith("foil"): c = foil(c, rnd, strong=light == "foil glare")
    c = c.resize((w, int(w * card.height / card.width))).rotate(rnd.uniform(-6, 6), expand=True, fillcolor=(0, 0, 0))
    bg.paste(c, ((1200 - c.width) // 2 + rnd.randint(-40, 40), (1600 - c.height) // 2 + rnd.randint(-40, 40)))
    if light == "dark": bg = ImageEnhance.Brightness(bg).enhance(0.55)
    elif light == "bright": bg = ImageEnhance.Brightness(bg).enhance(1.35)
    elif light == "warm": r, g, b = bg.split(); bg = Image.merge("RGB", (r.point(lambda v: min(255, int(v * 1.12))), g, b.point(lambda v: int(v * 0.8))))
    bg = bg.filter(ImageFilter.GaussianBlur(rnd.uniform(0.8, 2.0)))
    b = io.BytesIO(); bg.save(b, "JPEG", quality=rnd.randint(50, 78)); return b.getvalue()

async def main():
    rnd = random.Random(21); byid = {c["id"]: c for c in cards()}; tmp = tempfile.mkdtemp(); jobs = []
    for cid in IDS:
        c = byid[cid]
        url = f"{RC}{c['img']}?accountingTag=RB&fm=png&w=744" if c.get("img") else f"https://tcgplayer-cdn.tcgplayer.com/product/{c['tcg']}_in_1000x1000.jpg"
        im = Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=30).read()))
        for i in range(PER):
            p = os.path.join(tmp, f"{cid}-{i}.jpg"); open(p, "wb").write(photo(im, rnd, LIGHTS[i % len(LIGHTS)])); jobs.append((c, p))
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8793"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    ok = 0; errs = []; per = {}
    try:
        async with async_playwright() as pw:
            b = await pw.chromium.launch(); pg = await b.new_page(viewport={"width": 390, "height": 844})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            async def h(r):
                u = r.request.url
                if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
                if "fonts.g" in u: return await r.abort()
                await r.continue_()
            await pg.route("**/*", h)
            await pg.goto(f"http://127.0.0.1:8793/{PAGE}"); await pg.wait_for_timeout(800)
            await pg.click("#t-packs"); await pg.click("#sc-open"); await pg.wait_for_timeout(500)
            for c, p in jobs:
                await pg.evaluate("() => { document.getElementById('sc-res').hidden = true; rbScan.ai = null; }")
                await pg.set_input_files("#sc-file", p)
                try: await pg.wait_for_function("() => !document.getElementById('sc-res').hidden || /Couldn't/.test(document.getElementById('sc-msg').textContent)", timeout=90000)
                except Exception: pass
                got = await pg.evaluate("() => document.getElementById('sc-res').hidden ? '' : document.getElementById('sc-name').textContent")
                ai = await pg.evaluate("() => rbScan.ai && [rbScan.ai.sim, rbScan.ai.gap, rbScan.ai.otherName || '', rbScan.txtWhy || '']")
                good = got == c["name"]; ok += good; per.setdefault(c["name"] + (" (" + c["variant"] + ")" if c.get("variant") else ""), []).append(good)
                print(f"{'OK  ' if good else 'MISS'} {c['name'][:28]:<28} {(c.get('variant') or '')[:14]:<14} -> {got or '(nothing)'}" + (f"  {ai[0]:.2f} lead {ai[1]:.2f} over {ai[2]}  [{ai[3]}]" if ai else ""))
                if got and await pg.is_visible("#sc-skip"): await pg.click("#sc-skip")
            await b.close()
    finally:
        srv.terminate()
    print("\n" + "\n".join(f"{sum(v)}/{len(v)}  {k}" for k, v in per.items()))
    print(f"\nright {ok}/{len(jobs)}; errors: {errs or 'none'}")
    return 0 if ok >= len(jobs) * 0.9 and not errs else 1

if __name__ == "__main__": sys.exit(asyncio.run(main()))
